"""Evaluation runner for retrieval quality, refusal accuracy, and citation validity."""

from __future__ import annotations

import json
import math
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from rag_assistant.config import Settings
from rag_assistant.embeddings import Embedder, create_embedder
from rag_assistant.llm import LlmClient, create_llm_client
from rag_assistant.logging_utils import JsonlRequestLogger
from rag_assistant.schemas import AskRequest
from rag_assistant.service import RagService
from rag_assistant.store import VectorStore


@dataclass(frozen=True)
class SetAItem:
    """Answerable question expecting a specific documentation page and optional section."""

    id: str
    question: str
    expected_url: str
    expected_section: str | None = None
    version: str | None = None


@dataclass(frozen=True)
class SetBItem:
    """Out-of-scope question expecting a refusal."""

    id: str
    question: str
    version: str | None = None


@dataclass(frozen=True)
class ThresholdSweepRow:
    """Metrics computed for a candidate MIN_SCORE cutoff."""

    min_score: float
    set_a_pass_rate: float
    set_b_refusal_rate: float
    balanced_score: float


@dataclass(frozen=True)
class EvalReport:
    """Aggregate evaluation metrics persisted to eval/results/."""

    run_id: str
    label: str | None
    timestamp: str
    mode: str
    settings: dict[str, Any]
    set_a_count: int
    set_b_count: int
    hit_rate_at_5: float
    section_hit_rate_at_5: float
    mrr_at_5: float
    refusal_accuracy: float
    citation_validity: float
    latency_p50_ms: float
    latency_p95_ms: float
    recommended_min_score: float
    threshold_sweep: list[ThresholdSweepRow]
    set_a_details: list[dict[str, Any]]
    set_b_details: list[dict[str, Any]]
    report_path: str


def _normalize_page_url(url: str) -> str:
    return url.split("#", 1)[0].rstrip("/").lower()


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = math.ceil((pct / 100.0) * len(ordered)) - 1
    idx = max(0, min(len(ordered) - 1, idx))
    return round(ordered[idx], 2)


def _load_set_a(path: Path) -> list[SetAItem]:
    items: list[SetAItem] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        data = json.loads(raw)
        items.append(
            SetAItem(
                id=str(data["id"]),
                question=str(data["question"]),
                expected_url=str(data["expected_url"]),
                expected_section=str(data["expected_section"])
                if data.get("expected_section")
                else None,
                version=str(data["version"]) if data.get("version") else None,
            )
        )
    return items


def _load_set_b(path: Path) -> list[SetBItem]:
    items: list[SetBItem] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        data = json.loads(raw)
        items.append(
            SetBItem(
                id=str(data["id"]),
                question=str(data["question"]),
                version=str(data["version"]) if data.get("version") else None,
            )
        )
    return items


def _compute_threshold_sweep(
    set_a_scores: list[float],
    set_b_scores: list[float],
) -> tuple[list[ThresholdSweepRow], float]:
    rows: list[ThresholdSweepRow] = []
    best_score = -1.0
    best_threshold = 0.35

    for step in range(5, 95, 5):
        threshold = round(step / 100.0, 2)
        a_pass = (
            sum(1 for s in set_a_scores if s >= threshold) / len(set_a_scores)
            if set_a_scores
            else 0.0
        )
        b_refuse = (
            sum(1 for s in set_b_scores if s < threshold) / len(set_b_scores)
            if set_b_scores
            else 0.0
        )
        balanced = round((a_pass + b_refuse) / 2.0, 4)
        rows.append(
            ThresholdSweepRow(
                min_score=threshold,
                set_a_pass_rate=round(a_pass, 4),
                set_b_refusal_rate=round(b_refuse, 4),
                balanced_score=balanced,
            )
        )
        if balanced > best_score:
            best_score = balanced
            best_threshold = threshold

    return rows, best_threshold


def run_evaluation(
    settings: Settings,
    mode: Literal["retrieval", "full"] = "retrieval",
    set_a_path: Path = Path("eval/datasets/set_a_retrieval.jsonl"),
    set_b_path: Path = Path("eval/datasets/set_b_refusal.jsonl"),
    output_dir: Path = Path("eval/results"),
    label: str | None = None,
    embedder: Embedder | None = None,
    store: VectorStore | None = None,
    llm_client: LlmClient | None = None,
) -> EvalReport:
    """Evaluate retrieval metrics, refusal accuracy, and citation validity."""
    set_a = _load_set_a(set_a_path)
    set_b = _load_set_b(set_b_path)

    active_embedder = embedder or create_embedder(settings)
    active_store = store or VectorStore(
        chroma_dir=settings.chroma_dir,
        collection_name=settings.chroma_collection,
    )
    active_llm = llm_client or (create_llm_client(settings) if mode == "full" else None)

    service: RagService | None = None
    if mode == "full" and active_llm is not None:
        req_logger = JsonlRequestLogger(settings.logs_dir / "eval_ask.jsonl")
        service = RagService(
            settings=settings,
            embedder=active_embedder,
            store=active_store,
            llm_client=active_llm,
            request_logger=req_logger,
        )

    set_a_details: list[dict[str, Any]] = []
    set_b_details: list[dict[str, Any]] = []
    set_a_top_scores: list[float] = []
    set_b_top_scores: list[float] = []
    latencies_ms: list[float] = []

    page_hits = 0
    section_hits = 0
    reciprocal_ranks: list[float] = []
    total_citations = 0
    valid_citations = 0

    for item in set_a:
        t0 = time.perf_counter()
        query_vec = active_embedder.embed_query(item.question)
        chunks = active_store.search(query_vec, top_k=5, version=item.version)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        latencies_ms.append(elapsed_ms)

        top_score = max((c.score for c in chunks), default=0.0)
        set_a_top_scores.append(top_score)

        expected_page = _normalize_page_url(item.expected_url)
        first_rank: int | None = None
        section_matched = False

        for rank, chunk in enumerate(chunks, start=1):
            if _normalize_page_url(chunk.url) == expected_page:
                if first_rank is None:
                    first_rank = rank
                if item.expected_section is None or (
                    item.expected_section.lower() in chunk.section_path.lower()
                ):
                    section_matched = True

        page_hit = first_rank is not None
        if page_hit:
            page_hits += 1
            reciprocal_ranks.append(1.0 / first_rank)  # type: ignore[operator]
        else:
            reciprocal_ranks.append(0.0)
        if section_matched:
            section_hits += 1

        answered: bool | None = None
        if service is not None:
            resp = service.ask(
                AskRequest(question=item.question, version=item.version, top_k=5),
                request_id=f"eval_{item.id}",
            )
            answered = resp.answered
            max_idx = len(resp.sources)
            for src in resp.sources:
                if src.cited:
                    total_citations += 1
                    if 1 <= src.index <= max_idx:
                        valid_citations += 1

        set_a_details.append(
            {
                "id": item.id,
                "question": item.question,
                "expected_url": item.expected_url,
                "expected_section": item.expected_section,
                "version": item.version,
                "top_score": top_score,
                "page_hit_at_5": page_hit,
                "first_rank": first_rank,
                "section_hit_at_5": section_matched,
                "answered": answered,
                "retrieved_urls": [c.url for c in chunks],
                "latency_ms": elapsed_ms,
            }
        )

    refusals = 0
    for item_b in set_b:
        t0 = time.perf_counter()
        query_vec = active_embedder.embed_query(item_b.question)
        chunks = active_store.search(query_vec, top_k=5, version=item_b.version)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        latencies_ms.append(elapsed_ms)

        top_score = max((c.score for c in chunks), default=0.0)
        set_b_top_scores.append(top_score)

        if service is not None:
            resp = service.ask(
                AskRequest(question=item_b.question, version=item_b.version, top_k=5),
                request_id=f"eval_{item_b.id}",
            )
            refused = not resp.answered
        else:
            refused = top_score < settings.min_score

        if refused:
            refusals += 1

        set_b_details.append(
            {
                "id": item_b.id,
                "question": item_b.question,
                "top_score": top_score,
                "refused": refused,
                "latency_ms": elapsed_ms,
            }
        )

    sweep_rows, recommended_min_score = _compute_threshold_sweep(set_a_top_scores, set_b_top_scores)

    hit_rate = page_hits / len(set_a) if set_a else 0.0
    section_hit_rate = section_hits / len(set_a) if set_a else 0.0
    mrr = sum(reciprocal_ranks) / len(reciprocal_ranks) if reciprocal_ranks else 0.0
    refusal_accuracy = refusals / len(set_b) if set_b else 0.0
    citation_validity = (
        valid_citations / total_citations
        if total_citations > 0
        else (1.0 if mode == "full" else 0.0)
    )

    timestamp = datetime.now(UTC).isoformat()
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    safe_label = f"_{label}" if label else ""
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / f"eval_{run_id}{safe_label}.json"

    report = EvalReport(
        run_id=run_id,
        label=label,
        timestamp=timestamp,
        mode=mode,
        settings={
            "chunk_max_chars": settings.chunk_max_chars,
            "chunk_overlap": settings.chunk_overlap,
            "chunk_min_chars": settings.chunk_min_chars,
            "embed_provider": active_embedder.provider,
            "embed_model": active_embedder.model,
            "llm_model": active_llm.model if active_llm else None,
            "top_k": settings.top_k,
            "min_score": settings.min_score,
            "total_chunks": active_store.count(),
        },
        set_a_count=len(set_a),
        set_b_count=len(set_b),
        hit_rate_at_5=round(hit_rate, 4),
        section_hit_rate_at_5=round(section_hit_rate, 4),
        mrr_at_5=round(mrr, 4),
        refusal_accuracy=round(refusal_accuracy, 4),
        citation_validity=round(citation_validity, 4),
        latency_p50_ms=_percentile(latencies_ms, 50),
        latency_p95_ms=_percentile(latencies_ms, 95),
        recommended_min_score=recommended_min_score,
        threshold_sweep=sweep_rows,
        set_a_details=set_a_details,
        set_b_details=set_b_details,
        report_path=str(report_path),
    )

    report_path.write_text(
        json.dumps(asdict(report), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return report
