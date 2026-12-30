import json

import httpx
import pytest

from rag_assistant.config import Settings
from rag_assistant.llm import LlmError, OpenRouterLlmClient, StubLlmClient
from rag_assistant.logging_utils import JsonlRequestLogger
from rag_assistant.schemas import AskRequest
from rag_assistant.service import RagService, ServiceUnavailableError
from rag_assistant.store import RetrievedChunk


def test_ask_answers_with_citations_and_writes_jsonl_log(
    indexed_service: tuple[RagService, StubLlmClient],
    test_settings: Settings,
) -> None:
    service, llm = indexed_service
    response = service.ask(
        AskRequest(
            question="How do I declare dynamic path parameters in curly braces?",
            version="2.1",
        ),
        request_id="req_test01",
    )
    assert response.answered is True
    assert response.request_id == "req_test01"
    assert "[1]" in response.answer
    assert any(s.cited for s in response.sources)
    assert all(s.version == "2.1" for s in response.sources)
    assert llm.call_count == 1

    log_lines = test_settings.ask_log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(log_lines) == 1
    entry = json.loads(log_lines[0])
    assert entry["request_id"] == "req_test01"
    assert entry["answered"] is True
    assert entry["llm_called"] is True
    assert "latency_ms" in entry
    assert "total" in entry["latency_ms"]


def test_low_score_refuses_without_calling_llm(
    indexed_service: tuple[RagService, StubLlmClient],
    test_settings: Settings,
) -> None:
    service, llm = indexed_service
    # Force a strict threshold so unrelated query refuses cleanly.
    strict_settings = test_settings.model_copy(update={"min_score": 0.99})
    service._settings = strict_settings

    response = service.ask(AskRequest(question="What is the weather in Tokyo?"))
    assert response.answered is False
    assert response.answer == ""
    assert response.refusal_reason == test_settings.refusal_text
    assert llm.call_count == 0
    assert all(not s.cited for s in response.sources)


def test_uncited_llm_output_is_normalized_to_refusal(
    indexed_service: tuple[RagService, StubLlmClient],
    test_settings: Settings,
) -> None:
    service, _ = indexed_service
    service._llm = StubLlmClient(fixed_response="This claim has no citation marker at all.")

    response = service.ask(AskRequest(question="How do I use path parameters?"))
    assert response.answered is False
    assert response.answer == ""
    assert response.refusal_reason == test_settings.refusal_text


def test_openrouter_retries_transient_errors_then_raises() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503, json={"error": "overloaded"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    llm = OpenRouterLlmClient(
        api_key="sk-or-test-key-123456",
        model="z-ai/glm-5.3:free",
        max_retries=3,
        client=client,
        base_backoff_seconds=0.0,
    )
    chunk = RetrievedChunk(
        "c1", "docs text", "Routing", "Routing > Path", "https://ex.dev/r", "2.1", "r.md", 0.9
    )
    with pytest.raises(LlmError, match="3 retries"):
        llm.generate("question", [chunk], "Refused.")
    assert attempts == 4  # initial + 3 retries


def test_openrouter_does_not_retry_401() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(401, json={"error": "unauthorized"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    llm = OpenRouterLlmClient(
        api_key="sk-or-bad-key",
        model="z-ai/glm-5.3:free",
        max_retries=3,
        client=client,
        base_backoff_seconds=0.0,
    )
    chunk = RetrievedChunk(
        "c1", "docs text", "Routing", "Routing > Path", "https://ex.dev/r", "2.1", "r.md", 0.9
    )
    with pytest.raises(LlmError, match="HTTP 401"):
        llm.generate("question", [chunk], "Refused.")
    assert attempts == 1


def test_log_redacts_secrets(test_settings: Settings) -> None:
    req_logger = JsonlRequestLogger(test_settings.ask_log_file, secrets=["my-top-secret"])
    req_logger.write(
        {
            "msg": "Authorization: Bearer abc.def.ghi key=my-top-secret sk-or-1234567890abcdef",
            "question": "How do I protect routes with Bearer JWT tokens?",
        }
    )
    raw = test_settings.ask_log_file.read_text(encoding="utf-8")
    assert "my-top-secret" not in raw
    assert "abc.def.ghi" not in raw
    assert "sk-or-1234567890abcdef" not in raw
    assert "[REDACTED]" in raw
    assert "Bearer JWT tokens" in raw


def test_index_model_mismatch_raises_503(
    indexed_service: tuple[RagService, StubLlmClient],
) -> None:
    service, _ = indexed_service
    service._embedder.model = "different-model"  # type: ignore[misc]
    with pytest.raises(ServiceUnavailableError, match="ingest --full"):
        service.ask(AskRequest(question="How do path parameters work?"))
