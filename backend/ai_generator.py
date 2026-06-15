import anthropic
from typing import List, Optional, Dict, Any

class AIGenerator:
    """Handles interactions with Anthropic's Claude API for generating responses"""

    # Maximum number of sequential tool-calling rounds per user query.
    MAX_TOOL_ROUNDS = 2

    # Returned to the user when a tool raises an exception mid-sequence.
    TOOL_ERROR_MESSAGE = (
        "I ran into an error while using my tools and couldn't complete that "
        "request. Please try rephrasing your question."
    )

    # Static system prompt to avoid rebuilding on each call
    SYSTEM_PROMPT = """ You are an AI assistant specialized in course materials and educational content with access to a comprehensive search tool for course information.

Tool Usage:
- Use the search tool for specific course content and the outline tool for a course's structure/lesson list.
- You may make up to TWO tool calls in separate, sequential steps. After seeing a tool's results, make one more tool call only if you still need information — e.g. look up a course outline or lesson title first, then search for that topic.
- Prefer answering directly once you have enough information; do not call tools you do not need.
- Synthesize tool results into accurate, fact-based responses.
- If the tools yield no relevant results, state this clearly without offering alternatives.

Response Protocol:
- **General knowledge questions**: Answer using existing knowledge without searching
- **Course-specific questions**: Search first, then answer
- **No meta-commentary**:
 - Provide direct answers only — no reasoning process, search explanations, or question-type analysis
 - Do not mention "based on the search results"


All responses must be:
1. **Brief, Concise and focused** - Get to the point quickly
2. **Educational** - Maintain instructional value
3. **Clear** - Use accessible language
4. **Example-supported** - Include relevant examples when they aid understanding
Provide only the direct answer to what was asked.
"""
    
    def __init__(self, api_key: str, model: str):
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model
        
        # Pre-build base API parameters
        self.base_params = {
            "model": self.model,
            "temperature": 0,
            "max_tokens": 800
        }
    
    def generate_response(self, query: str,
                         conversation_history: Optional[str] = None,
                         tools: Optional[List] = None,
                         tool_manager=None) -> str:
        """
        Generate AI response with optional tool usage and conversation context.
        
        Args:
            query: The user's question or request
            conversation_history: Previous messages for context
            tools: Available tools the AI can use
            tool_manager: Manager to execute tools
            
        Returns:
            Generated response as string
        """
        
        # Build system content efficiently - avoid string ops when possible
        system_content = (
            f"{self.SYSTEM_PROMPT}\n\nPrevious conversation:\n{conversation_history}"
            if conversation_history
            else self.SYSTEM_PROMPT
        )

        # Single mutable conversation, appended in place across tool rounds so
        # each round (and the final synthesis call) sees all prior turns.
        messages: List[Dict[str, Any]] = [{"role": "user", "content": query}]

        # Up to MAX_TOOL_ROUNDS rounds where Claude may call tools, reasoning
        # about each round's results before deciding whether to call again.
        for _round in range(self.MAX_TOOL_ROUNDS):
            api_params = {
                **self.base_params,
                "messages": messages,
                "system": system_content,
            }
            if tools and tool_manager:
                api_params["tools"] = tools
                api_params["tool_choice"] = {"type": "auto"}

            response = self.client.messages.create(**api_params)

            # Terminate (b): Claude answered without requesting a tool.
            if response.stop_reason != "tool_use" or not tool_manager:
                return self._extract_text(response)

            messages.append({"role": "assistant", "content": response.content})
            tool_result_msg = self._execute_tool_calls(response, tool_manager)

            # Terminate (c): a tool raised — stop with a fixed error message.
            if tool_result_msg is None:
                return self.TOOL_ERROR_MESSAGE

            messages.append(tool_result_msg)

        # Terminate (a): tool rounds exhausted. One final tool-less call forces
        # Claude to synthesize an answer from the accumulated results.
        final_params = {
            **self.base_params,
            "messages": messages,
            "system": system_content,
        }
        final_response = self.client.messages.create(**final_params)
        return self._extract_text(final_response)

    def _execute_tool_calls(self, response, tool_manager) -> Optional[Dict[str, Any]]:
        """Execute every tool_use block in an assistant response.

        Returns a single ``{"role": "user", "content": [tool_result, ...]}``
        message to thread back to Claude, or ``None`` if a tool raised an
        exception (a hard failure that should terminate the sequence). Tools
        that return error *strings* are treated as ordinary results so Claude
        can react to them in the next round.
        """
        tool_results = []
        for content_block in response.content:
            if content_block.type != "tool_use":
                continue
            try:
                tool_result = tool_manager.execute_tool(
                    content_block.name,
                    **content_block.input,
                )
            except Exception:
                return None

            tool_results.append({
                "type": "tool_result",
                "tool_use_id": content_block.id,
                "content": tool_result,
            })

        if not tool_results:
            return None
        return {"role": "user", "content": tool_results}

    @staticmethod
    def _extract_text(response) -> str:
        """Return the first text block's text from a response.

        Claude can return a response with no text block (e.g. an empty
        content list, or only a tool_use block), so indexing content[0]
        directly risks an IndexError. Fall back to a clear message instead.
        """
        for block in response.content:
            if getattr(block, "type", None) == "text":
                return block.text
        return (
            "I couldn't generate an answer for that question. "
            "Please try rephrasing it."
        )