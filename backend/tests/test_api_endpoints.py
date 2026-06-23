"""End-to-end tests for the FastAPI routes exposed by the RAG backend.

These tests run against a twin app built in ``conftest.py`` that mirrors
``backend/app.py`` but skips the static-file mount and uses a stubbed
``RAGSystem``. That keeps the suite hermetic — no ChromaDB, no Anthropic
API, no frontend bundle required.
"""

from __future__ import annotations

import pytest


pytestmark = pytest.mark.api


# ---------------------------------------------------------------------------
# POST /api/query
# ---------------------------------------------------------------------------


class TestQueryEndpoint:
    def test_creates_session_when_none_provided(self, client, stub_rag_system):
        response = client.post("/api/query", json={"query": "What is RAG?"})

        assert response.status_code == 200
        body = response.json()
        assert body["answer"] == "A stub answer about RAG."
        assert body["session_id"] == "session_test_1"
        assert len(body["sources"]) == 2
        assert body["sources"][0]["text"] == "Building RAG Systems - Lesson 1"
        assert body["sources"][0]["link"] == "https://example.test/l1"

        stub_rag_system.session_manager.create_session.assert_called_once()
        stub_rag_system.query.assert_called_once_with("What is RAG?", "session_test_1")

    def test_reuses_provided_session_id(self, client, stub_rag_system):
        response = client.post(
            "/api/query",
            json={"query": "Tell me about lesson 2", "session_id": "existing-session-42"},
        )

        assert response.status_code == 200
        assert response.json()["session_id"] == "existing-session-42"
        stub_rag_system.session_manager.create_session.assert_not_called()
        stub_rag_system.query.assert_called_once_with(
            "Tell me about lesson 2", "existing-session-42"
        )

    def test_sources_without_links_serialize_as_null(self, client, stub_rag_system):
        stub_rag_system.query.return_value = (
            "answer",
            [{"text": "Course only", "link": None}],
        )

        response = client.post("/api/query", json={"query": "anything"})

        assert response.status_code == 200
        assert response.json()["sources"] == [{"text": "Course only", "link": None}]

    def test_missing_query_field_returns_422(self, client):
        response = client.post("/api/query", json={})
        assert response.status_code == 422

    def test_wrong_query_type_returns_422(self, client):
        response = client.post("/api/query", json={"query": 123})
        assert response.status_code == 422

    def test_rag_failure_propagates_as_500(self, client, stub_rag_system):
        stub_rag_system.query.side_effect = RuntimeError("vector store down")

        response = client.post("/api/query", json={"query": "boom"})

        assert response.status_code == 500
        assert response.json()["detail"] == "vector store down"


# ---------------------------------------------------------------------------
# GET /api/courses
# ---------------------------------------------------------------------------


class TestCoursesEndpoint:
    def test_returns_analytics(self, client):
        response = client.get("/api/courses")

        assert response.status_code == 200
        assert response.json() == {
            "total_courses": 1,
            "course_titles": ["Building RAG Systems"],
        }

    def test_empty_catalog(self, client, stub_rag_system):
        stub_rag_system.get_course_analytics.return_value = {
            "total_courses": 0,
            "course_titles": [],
        }

        response = client.get("/api/courses")

        assert response.status_code == 200
        assert response.json() == {"total_courses": 0, "course_titles": []}

    def test_analytics_failure_returns_500(self, client, stub_rag_system):
        stub_rag_system.get_course_analytics.side_effect = RuntimeError("chroma error")

        response = client.get("/api/courses")

        assert response.status_code == 500
        assert response.json()["detail"] == "chroma error"


# ---------------------------------------------------------------------------
# POST /api/session/clear
# ---------------------------------------------------------------------------


class TestClearSessionEndpoint:
    def test_clears_session(self, client, stub_rag_system):
        response = client.post(
            "/api/session/clear", json={"session_id": "session_test_1"}
        )

        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        stub_rag_system.session_manager.clear_session.assert_called_once_with(
            "session_test_1"
        )

    def test_missing_session_id_returns_422(self, client):
        response = client.post("/api/session/clear", json={})
        assert response.status_code == 422

    def test_clear_failure_returns_500(self, client, stub_rag_system):
        stub_rag_system.session_manager.clear_session.side_effect = RuntimeError(
            "session storage offline"
        )

        response = client.post(
            "/api/session/clear", json={"session_id": "anything"}
        )

        assert response.status_code == 500
        assert response.json()["detail"] == "session storage offline"


# ---------------------------------------------------------------------------
# Root path
# ---------------------------------------------------------------------------


class TestRootEndpoint:
    def test_root_is_reachable(self, client):
        response = client.get("/")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "service": "rag-chatbot"}


# ---------------------------------------------------------------------------
# Cross-cutting: CORS
# ---------------------------------------------------------------------------


class TestCors:
    def test_cors_headers_on_query(self, client):
        response = client.post(
            "/api/query",
            json={"query": "hi"},
            headers={"Origin": "http://example.test"},
        )

        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == "*"
