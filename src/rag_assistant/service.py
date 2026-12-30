"""Core RAG query orchestration service."""

from __future__ import annotations

import logging
import time
import uuid

from rag_assistant.citations import (
    build_sources,
    build_suggestion_sources,
    validate_and_normalize_citations,
)
from rag_assistant.config import Settings
from rag_assistant.embeddings import Embedder, EmbedderError
from rag_assistant.llm import LlmClient, LlmError
from rag_assistant.logging_utils import JsonlRequestLogger
from rag_assistant.schemas import AskRequest, AskResponse, HealthResponse
from rag_assistant.store import VectorStore

logger = logging.getLogger(__name__)


class ServiceUnavailableError(RuntimeError):
    """Raised when the index is incompatible or an upstream model is unavailable."""


class RagService:
    """Coordinates retrieval, threshold gating, generation, citations, and logging."""

    def __init__(
        self,
        settings: Settings,
        embedder: Embedder,
        store: VectorStore,
        llm_client: LlmClient,
        request_logger: JsonlRequestLogger,
    ) -> None:
        self._settings = settings
        self._embedder = embedder
        self._store = store
        self._llm = llm_client
        self._request_logger = request_logger

    def close(self) -> None:
        """Close underlying HTTP clients if present."""
        for obj in (self._embedder, self._llm):
            close_fn = getattr(obj, "close", None)
            if callable(close_fn):
                close_fn()

    def health(self) -> HealthResponse:
        """Inspect store readiness, index compatibility, and active configuration."""
        try:
            chunk_count = self._store.count()
            compatible, mismatch_reason = self._store.check_compatibility(
                expected_provider=self._embedder.provider,
                expected_model=self._embedder.model,
            )
            _, _, _, versions = self._store.get_index_info()
            indexed_files = 0
            if self._settings.state_file.exists():
                import json

                try:
                    data = json.loads(self._settings.state_file.read_text(encoding="utf-8"))
                    indexed_files = len(data.get("files", {}))
                except (OSError, ValueError):
                    indexed_files = 0

            if not compatible:
                status = "degraded"
            elif chunk_count == 0:
                status = "empty"
            else:
                status = "ok"

            return HealthResponse(
                status=status,
                store_ready=compatible,
                chunk_count=chunk_count,
                indexed_files=indexed_files,
                embed_provider=self._embedder.provider,
                embed_model=self._embedder.model,
                llm_model=self._llm.model,
                index_mismatch=not compatible,
                mismatch_reason=mismatch_reason,
                versions=versions,
            )
        except Exception as exc:
            logger.exception("Health check failed")
            return HealthResponse(
                status="degraded",
                store_ready=False,
                chunk_count=0,
                indexed_files=0,
                embed_provider=self._embedder.provider,
                embed_model=self._embedder.model,
                llm_model=self._llm.model,
                index_mismatch=True,
                mismatch_reason=f"Store health check error: {type(exc).__name__}",
                versions=[],
            )

    def _is_refusal_text(self, text: str) -> bool:
        normalized = text.strip().rstrip(".")
        refusal = self._settings.refusal_text.strip().rstrip(".")
        return not normalized or normalized.lower() == refusal.lower()

    def ask(self, request: AskRequest, request_id: str | None = None) -> AskResponse:
        """Execute a complete grounded RAG query and write one JSONL log record."""
        req_id = request_id or f"req_{uuid.uuid4().hex[:12]}"
        top_k = request.top_k if request.top_k is not None else self._settings.top_k

        total_start = time.perf_counter()
        embed_ms = 0.0
        retrieve_ms = 0.0
        generate_ms = 0.0
        llm_called = False
        threshold_passed = False
        retrieved_log: list[dict[str, str | float]] = []
        cited_indices: list[int] = []
        invalid_stripped: list[int] = []
        answered = False
        answer_text = ""
        refusal_reason: str | None = None
        status_label = "ok"
        error_type: str | None = None

        try:
            compatible, mismatch_reason = self._store.check_compatibility(
                expected_provider=self._embedder.provider,
                expected_model=self._embedder.model,
            )
            if not compatible:
                status_label = "index_mismatch"
                error_type = "ServiceUnavailableError"
                raise ServiceUnavailableError(mismatch_reason or "Index embedding mismatch")

            t0 = time.perf_counter()
            query_embedding = self._embedder.embed_query(request.question)
            embed_ms = round((time.perf_counter() - t0) * 1000, 2)

            t1 = time.perf_counter()
            chunks = self._store.search(
                query_embedding=query_embedding,
                top_k=top_k,
                version=request.version,
            )
            retrieve_ms = round((time.perf_counter() - t1) * 1000, 2)

            retrieved_log = [
                {"chunk_id": c.chunk_id, "file_path": c.file_path, "score": c.score} for c in chunks
            ]

            best_score = max((c.score for c in chunks), default=0.0)
            threshold_passed = bool(chunks) and best_score >= self._settings.min_score

            if not threshold_passed:
                refusal_reason = self._settings.refusal_text
                status_label = "refused_threshold"
                return AskResponse(
                    answered=False,
                    answer="",
                    refusal_reason=refusal_reason,
                    sources=build_suggestion_sources(chunks, limit=3),
                    request_id=req_id,
                )

            llm_called = True
            t2 = time.perf_counter()
            raw_answer = self._llm.generate(
                question=request.question,
                chunks=chunks,
                refusal_text=self._settings.refusal_text,
            )
            generate_ms = round((time.perf_counter() - t2) * 1000, 2)

            if self._is_refusal_text(raw_answer):
                refusal_reason = self._settings.refusal_text
                status_label = "refused_llm"
                return AskResponse(
                    answered=False,
                    answer="",
                    refusal_reason=refusal_reason,
                    sources=build_suggestion_sources(chunks, limit=3),
                    request_id=req_id,
                )

            citation_result = validate_and_normalize_citations(raw_answer, max_index=len(chunks))
            cited_indices = citation_result.cited_indices
            invalid_stripped = citation_result.invalid_citations_stripped

            # Enforce grounding: never return an uncited answer.
            if not cited_indices or not citation_result.answer:
                refusal_reason = self._settings.refusal_text
                status_label = "refused_uncited"
                return AskResponse(
                    answered=False,
                    answer="",
                    refusal_reason=refusal_reason,
                    sources=build_suggestion_sources(chunks, limit=3),
                    request_id=req_id,
                )

            answered = True
            answer_text = citation_result.answer
            return AskResponse(
                answered=True,
                answer=answer_text,
                refusal_reason=None,
                sources=build_sources(chunks, cited_indices=set(cited_indices)),
                request_id=req_id,
            )

        except (EmbedderError, LlmError) as exc:
            status_label = "upstream_error"
            error_type = type(exc).__name__
            raise ServiceUnavailableError(str(exc)) from exc
        except ServiceUnavailableError:
            raise
        except Exception as exc:
            status_label = "internal_error"
            error_type = type(exc).__name__
            raise exc
        finally:
            total_ms = round((time.perf_counter() - total_start) * 1000, 2)
            self._request_logger.write(
                {
                    "request_id": req_id,
                    "question": request.question,
                    "version": request.version,
                    "top_k": top_k,
                    "retrieved": retrieved_log,
                    "threshold_passed": threshold_passed,
                    "min_score": self._settings.min_score,
                    "llm_called": llm_called,
                    "llm_model": self._llm.model,
                    "embed_provider": self._embedder.provider,
                    "embed_model": self._embedder.model,
                    "answered": answered,
                    "answer": answer_text,
                    "refusal_reason": refusal_reason,
                    "cited_indices": cited_indices,
                    "invalid_citations_stripped": invalid_stripped,
                    "status": status_label,
                    "error_type": error_type,
                    "latency_ms": {
                        "embed": embed_ms,
                        "retrieve": retrieve_ms,
                        "generate": generate_ms,
                        "total": total_ms,
                    },
                }
            )
