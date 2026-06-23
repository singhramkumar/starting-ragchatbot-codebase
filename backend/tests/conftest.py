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
