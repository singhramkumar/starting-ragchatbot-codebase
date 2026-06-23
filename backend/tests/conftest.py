"""Shared pytest fixtures for the RAG backend test suite.

The production app in ``backend/app.py`` mounts ``../frontend`` as static files
and instantiates a real ``RAGSystem`` at import time (which expects an
``ANTHROPIC_API_KEY`` and a populated ChromaDB). Importing it under pytest
breaks in environments where neither exists, so the fixtures here build a
minimal twin app that wires the same Pydantic schemas and routes to a stub
RAG system. Tests exercise route contracts without touching disk or the
network.
"""

from __future__ import annotations

from typing import List, Optional, Tuple
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient
from pydantic import BaseModel

from models import Course, CourseChunk, Lesson


# ---------------------------------------------------------------------------
# Sample-data fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_lessons() -> List[Lesson]:
    return [
        Lesson(lesson_number=1, title="Intro to RAG", lesson_link="https://example.test/l1"),
        Lesson(lesson_number=2, title="Vector Stores", lesson_link="https://example.test/l2"),
    ]


@pytest.fixture
def sample_course(sample_lessons: List[Lesson]) -> Course:
    return Course(
        title="Building RAG Systems",
        course_link="https://example.test/course",
        instructor="Test Instructor",
        lessons=sample_lessons,
    )


@pytest.fixture
def sample_chunks(sample_course: Course) -> List[CourseChunk]:
    return [
        CourseChunk(
            content="Retrieval augmented generation combines search with generation.",
            course_title=sample_course.title,
            lesson_number=1,
            chunk_index=0,
        ),
        CourseChunk(
            content="Vector stores index embeddings for similarity search.",
            course_title=sample_course.title,
            lesson_number=2,
            chunk_index=1,
        ),
    ]


@pytest.fixture
def sample_sources() -> List[dict]:
    return [
        {"text": "Building RAG Systems - Lesson 1", "link": "https://example.test/l1"},
        {"text": "Building RAG Systems - Lesson 2", "link": "https://example.test/l2"},
    ]


# ---------------------------------------------------------------------------
# Stub RAG system
# ---------------------------------------------------------------------------


@pytest.fixture
def stub_rag_system(sample_sources):
    """A MagicMock standing in for ``RAGSystem``.

    Exposes the surface area used by the API layer: ``query``,
    ``get_course_analytics``, and a ``session_manager`` with
    ``create_session`` / ``clear_session``.
    """
    rag = MagicMock(name="RAGSystem")
    rag.query.return_value = ("A stub answer about RAG.", sample_sources)
    rag.get_course_analytics.return_value = {
        "total_courses": 1,
        "course_titles": ["Building RAG Systems"],
    }
    rag.session_manager = MagicMock(name="SessionManager")
    rag.session_manager.create_session.return_value = "session_test_1"
    rag.session_manager.clear_session.return_value = None
    return rag


# ---------------------------------------------------------------------------
# Test FastAPI app (mirrors backend/app.py without static-file mounting)
# ---------------------------------------------------------------------------


class _QueryRequest(BaseModel):
    query: str
    session_id: Optional[str] = None


class _Source(BaseModel):
    text: str
    link: Optional[str] = None


class _QueryResponse(BaseModel):
    answer: str
    sources: List[_Source]
    session_id: str


class _CourseStats(BaseModel):
    total_courses: int
    course_titles: List[str]


class _ClearSessionRequest(BaseModel):
    session_id: str


def _build_test_app(rag_system) -> FastAPI:
    """Build a FastAPI app that wires the production routes to ``rag_system``.

    The production app mounts the ``frontend/`` directory at ``/`` for the SPA.
    The test app substitutes a tiny inline handler so route coverage stays
    intact without depending on filesystem state.
    """
    app = FastAPI(title="Course Materials RAG System (test)")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.post("/api/query", response_model=_QueryResponse)
    async def query_documents(request: _QueryRequest):
        try:
            session_id = request.session_id or rag_system.session_manager.create_session()
            answer, sources = rag_system.query(request.query, session_id)
            return _QueryResponse(answer=answer, sources=sources, session_id=session_id)
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001 — mirror production behavior
            raise HTTPException(status_code=500, detail=str(exc))

    @app.get("/api/courses", response_model=_CourseStats)
    async def get_course_stats():
        try:
            analytics = rag_system.get_course_analytics()
            return _CourseStats(
                total_courses=analytics["total_courses"],
                course_titles=analytics["course_titles"],
            )
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=500, detail=str(exc))

    @app.post("/api/session/clear")
    async def clear_session(request: _ClearSessionRequest):
        try:
            rag_system.session_manager.clear_session(request.session_id)
            return {"status": "ok"}
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=500, detail=str(exc))

    @app.get("/")
    async def root():
        # Production serves the SPA's index.html here via StaticFiles. The
        # test app returns a lightweight placeholder so the route is reachable.
        return {"status": "ok", "service": "rag-chatbot"}

    return app


@pytest.fixture
def test_app(stub_rag_system) -> FastAPI:
    return _build_test_app(stub_rag_system)


@pytest.fixture
def client(test_app: FastAPI) -> TestClient:
    return TestClient(test_app)


# ===========================================================================
# Component-level unit fixtures (VectorStore / CourseSearchTool / AIGenerator)
#
# These support the unit suites (test_course_search_tool, test_ai_generator,
# test_rag_system, test_config). ``pythonpath = ["backend"]`` in pyproject lets
# the bare imports below resolve regardless of the pytest invocation directory.
# ===========================================================================
import types  # noqa: E402

from vector_store import SearchResults, VectorStore  # noqa: E402


# ---------------------------------------------------------------------------
# SearchResults factories
# ---------------------------------------------------------------------------
def make_search_results(
    documents=None,
    metadata=None,
    distances=None,
    error=None,
):
    """Build a SearchResults object for the three cases tests care about:
    success (docs + metadata), empty (no docs), and error.
    """
    if error is not None:
        return SearchResults.empty(error)
    documents = documents if documents is not None else []
    metadata = metadata if metadata is not None else []
    distances = distances if distances is not None else [0.1] * len(documents)
    return SearchResults(documents=documents, metadata=metadata, distances=distances)


@pytest.fixture
def search_results_factory():
    return make_search_results


@pytest.fixture
def sample_success_results():
    """A typical successful two-chunk search result."""
    return make_search_results(
        documents=["Chunk about retrieval.", "Chunk about embeddings."],
        metadata=[
            {"course_title": "RAG Course", "lesson_number": 1, "chunk_index": 0},
            {"course_title": "RAG Course", "lesson_number": 2, "chunk_index": 1},
        ],
    )


# ---------------------------------------------------------------------------
# Vector store mock
# ---------------------------------------------------------------------------
@pytest.fixture
def fake_vector_store():
    """A MagicMock standing in for VectorStore with sensible defaults.

    Tests override `.search.return_value` per-case. Link/metadata helpers
    return stable values so source formatting is deterministic.
    """
    store = MagicMock(spec=VectorStore)
    store.search.return_value = make_search_results()
    store.get_lesson_link.return_value = "http://example.com/lesson"
    store.get_course_link.return_value = "http://example.com/course"
    store._resolve_course_name.return_value = "RAG Course"
    store.get_all_courses_metadata.return_value = [
        {
            "title": "RAG Course",
            "course_link": "http://example.com/course",
            "instructor": "Ada",
            "lessons": [
                {"lesson_number": 1, "lesson_title": "Intro", "lesson_link": "http://example.com/l1"},
                {"lesson_number": 2, "lesson_title": "Embeddings", "lesson_link": "http://example.com/l2"},
            ],
        }
    ]
    return store


# ---------------------------------------------------------------------------
# Anthropic response shaping helpers
# ---------------------------------------------------------------------------
def _text_block(text):
    block = types.SimpleNamespace()
    block.type = "text"
    block.text = text
    return block


def _tool_use_block(name, tool_input, block_id="toolu_123"):
    block = types.SimpleNamespace()
    block.type = "tool_use"
    block.name = name
    block.input = tool_input
    block.id = block_id
    return block


def make_text_response(text="Here is the answer."):
    """A normal (non-tool) Claude response."""
    resp = types.SimpleNamespace()
    resp.stop_reason = "end_turn"
    resp.content = [_text_block(text)]
    return resp


def make_tool_use_response(tool_name="search_course_content", tool_input=None, block_id="toolu_123"):
    """A Claude response asking to call a tool."""
    tool_input = tool_input if tool_input is not None else {"query": "retrieval"}
    resp = types.SimpleNamespace()
    resp.stop_reason = "tool_use"
    resp.content = [_tool_use_block(tool_name, tool_input, block_id)]
    return resp


def make_empty_response():
    """A degenerate response with no text block (tests the fallback path)."""
    resp = types.SimpleNamespace()
    resp.stop_reason = "end_turn"
    resp.content = []
    return resp


@pytest.fixture
def anthropic_responses():
    """Expose the response builders as a small namespace for tests."""
    return types.SimpleNamespace(
        text=make_text_response,
        tool_use=make_tool_use_response,
        empty=make_empty_response,
    )
