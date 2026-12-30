from fastapi.testclient import TestClient

from rag_assistant.api import create_app
from rag_assistant.config import Settings
from rag_assistant.llm import StubLlmClient
from rag_assistant.service import RagService


def test_health_and_ask_endpoints(
    indexed_service: tuple[RagService, StubLlmClient],
    test_settings: Settings,
) -> None:
    service, _ = indexed_service
    app = create_app(settings=test_settings, service=service)

    with TestClient(app) as client:
        health_resp = client.get("/health")
        assert health_resp.status_code == 200
        health = health_resp.json()
        assert health["status"] == "ok"
        assert health["chunk_count"] > 0
        assert health["index_mismatch"] is False
        assert "1.0" in health["versions"]
        assert "2.1" in health["versions"]

        ask_resp = client.post(
            "/ask",
            json={"question": "How were path parameters written in v1.0?", "version": "1.0"},
            headers={"X-Request-ID": "client-trace-42"},
        )
        assert ask_resp.status_code == 200
        assert ask_resp.headers["X-Request-ID"] == "client-trace-42"
        body = ask_resp.json()
        assert body["answered"] is True
        assert body["request_id"] == "client-trace-42"
        assert all(s["version"] == "1.0" for s in body["sources"])


def test_validation_error_returns_422_with_request_id(
    indexed_service: tuple[RagService, StubLlmClient],
    test_settings: Settings,
) -> None:
    service, _ = indexed_service
    app = create_app(settings=test_settings, service=service)

    with TestClient(app) as client:
        resp = client.post("/ask", json={"question": "hi", "top_k": 99})
        assert resp.status_code == 422
        assert "X-Request-ID" in resp.headers
        assert "request_id" in resp.json()


def test_rate_limiter_returns_429(
    indexed_service: tuple[RagService, StubLlmClient],
    test_settings: Settings,
) -> None:
    service, _ = indexed_service
    limited_settings = test_settings.model_copy(update={"rate_limit_per_min": 1})
    app = create_app(settings=limited_settings, service=service)

    with TestClient(app) as client:
        first = client.post("/ask", json={"question": "How do path parameters work?"})
        assert first.status_code == 200
        second = client.post("/ask", json={"question": "How do path parameters work?"})
        assert second.status_code == 429
        assert "Retry-After" in second.headers


def test_serves_built_frontend_when_present(
    indexed_service: tuple[RagService, StubLlmClient],
    test_settings: Settings,
) -> None:
    from pathlib import Path

    dist_index = Path(__file__).resolve().parents[1] / "frontend" / "dist" / "index.html"
    if not dist_index.exists():
        return
    service, _ = indexed_service
    app = create_app(settings=test_settings, service=service)
    with TestClient(app) as client:
        resp = client.get("/")
        assert resp.status_code == 200
        assert "text/html" in resp.headers.get("content-type", "")
        assert "Developer Docs Assistant" in resp.text
