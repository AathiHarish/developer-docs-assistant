"""Incremental, atomic Markdown ingestion pipeline."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from rag_assistant.chunker import chunk_markdown_document, parse_markdown_file
from rag_assistant.config import Settings
from rag_assistant.embeddings import Embedder, create_embedder
from rag_assistant.store import VectorStore

logger = logging.getLogger(__name__)

STATE_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class IngestReport:
    """Summary of an ingestion run."""

    full_rebuild: bool
    rebuild_reason: str | None
    discovered_files: int
    indexed_files: int
    skipped_files: int
    removed_files: int
    failed_files: list[str]
    chunks_written: int
    total_chunks: int


def _load_state(state_file: Path) -> dict[str, Any]:
    if not state_file.exists():
        return {"schema_version": STATE_SCHEMA_VERSION, "config_signature": {}, "files": {}}
    try:
        loaded = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.warning("Could not parse %s; forcing full re-index.", state_file)
        return {"schema_version": STATE_SCHEMA_VERSION, "config_signature": {}, "files": {}}
    if not isinstance(loaded, dict):
        return {"schema_version": STATE_SCHEMA_VERSION, "config_signature": {}, "files": {}}
    loaded.setdefault("files", {})
    loaded.setdefault("config_signature", {})
    return loaded


def _save_state_atomic(state_file: Path, state: dict[str, Any]) -> None:
    state_file.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(state, indent=2, sort_keys=True) + "\n"
    fd, tmp_path = tempfile.mkstemp(dir=state_file.parent, prefix=".ingest_state_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(serialized)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, state_file)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def _discover_markdown_files(docs_dir: Path) -> list[Path]:
    return sorted(
        (p for p in docs_dir.rglob("*.md") if p.is_file()),
        key=lambda p: p.relative_to(docs_dir).as_posix(),
    )


def _detect_rebuild_reason(
    state: dict[str, Any],
    settings: Settings,
    store: VectorStore,
    full: bool,
) -> str | None:
    if full:
        return "manual --full flag"

    prev_sig = state.get("config_signature", {})
    if prev_sig:
        for key in (
            "chunk_max_chars",
            "chunk_overlap",
            "chunk_min_chars",
            "embed_provider",
            "embed_model",
        ):
            expected = getattr(settings, key)
            if prev_sig.get(key) != expected:
                return f"setting '{key}' changed ({prev_sig.get(key)!r} -> {expected!r})"

    store_provider, store_model, _, _ = store.get_index_info()
    if (store_provider is not None or store_model is not None) and (
        store_provider != settings.embed_provider or store_model != settings.embed_model
    ):
        return (
            f"store embedding metadata mismatch "
            f"({store_provider}/{store_model} -> {settings.embed_provider}/{settings.embed_model})"
        )

    return None


def run_ingestion(
    settings: Settings,
    full: bool = False,
    embedder: Embedder | None = None,
    store: VectorStore | None = None,
) -> IngestReport:
    """Run incremental (or full) ingestion from DOCS_DIR into Chroma."""
    settings.validate_for_ingest()

    active_embedder = embedder or create_embedder(settings)
    active_store = store or VectorStore(
        chroma_dir=settings.chroma_dir,
        collection_name=settings.chroma_collection,
    )

    state = _load_state(settings.state_file)
    rebuild_reason = _detect_rebuild_reason(state, settings, active_store, full=full)
    full_rebuild = rebuild_reason is not None

    prev_files: dict[str, dict[str, Any]] = {} if full_rebuild else dict(state.get("files", {}))
    discovered = _discover_markdown_files(settings.docs_dir)
    current_paths = {p.relative_to(settings.docs_dir).as_posix() for p in discovered}

    if full_rebuild:
        logger.info("Starting full re-index (%s)", rebuild_reason)
        active_store.reset_collection()

    new_files_state: dict[str, dict[str, Any]] = {}
    indexed_files = 0
    skipped_files = 0
    chunks_written = 0
    failed_files: list[str] = []
    embedding_dim: int | None = (
        state.get("config_signature", {}).get("embedding_dim") if not full_rebuild else None
    )

    for file_path in discovered:
        rel_path = file_path.relative_to(settings.docs_dir).as_posix()
        try:
            parsed = parse_markdown_file(
                file_path=file_path,
                docs_dir=settings.docs_dir,
                docs_base_url=settings.docs_base_url,
                default_version=settings.doc_version,
            )
        except Exception as exc:
            logger.error("Failed to parse %s: %s", rel_path, exc)
            failed_files.append(rel_path)
            if rel_path in prev_files:
                new_files_state[rel_path] = prev_files[rel_path]
            continue

        prev_entry = prev_files.get(rel_path)
        if not full_rebuild and prev_entry and prev_entry.get("file_hash") == parsed.file_hash:
            skipped_files += 1
            new_files_state[rel_path] = prev_entry
            continue

        try:
            chunks = chunk_markdown_document(
                parsed=parsed,
                max_chars=settings.chunk_max_chars,
                overlap=settings.chunk_overlap,
                min_chars=settings.chunk_min_chars,
            )
            vectors = (
                active_embedder.embed_documents(
                    [doc.page_content for doc in chunks],
                    batch_size=settings.embed_batch_size,
                )
                if chunks
                else []
            )
            if vectors:
                current_dim = len(vectors[0])
                if embedding_dim is not None and current_dim != embedding_dim:
                    raise ValueError(
                        f"Embedding dimension mismatch: expected {embedding_dim}, got {current_dim}"
                    )
                embedding_dim = current_dim

            if not full_rebuild:
                active_store.delete_file_chunks(rel_path)
            active_store.upsert_documents(
                documents=chunks,
                embeddings=vectors,
                embed_provider=active_embedder.provider,
                embed_model=active_embedder.model,
            )
        except Exception as exc:
            logger.error("Failed to index %s: %s", rel_path, exc)
            failed_files.append(rel_path)
            if rel_path in prev_files:
                new_files_state[rel_path] = prev_files[rel_path]
            continue

        indexed_files += 1
        chunks_written += len(chunks)
        new_files_state[rel_path] = {
            "file_hash": parsed.file_hash,
            "chunk_count": len(chunks),
            "version": parsed.version,
            "indexed_at": datetime.now(UTC).isoformat(),
        }

    # Remove chunks and state entries for deleted files.
    removed_files = 0
    if not full_rebuild:
        for old_path in sorted(set(prev_files.keys()) - current_paths):
            active_store.delete_file_chunks(old_path)
            removed_files += 1

    if embedding_dim is None:
        _, _, store_dim, _ = active_store.get_index_info()
        embedding_dim = store_dim or 0

    new_state = {
        "schema_version": STATE_SCHEMA_VERSION,
        "config_signature": settings.config_signature(embedding_dim=embedding_dim),
        "files": new_files_state,
    }
    _save_state_atomic(settings.state_file, new_state)

    total_chunks = active_store.count()
    logger.info(
        "Ingestion complete: discovered=%d indexed=%d skipped=%d removed=%d failed=%d chunks=%d",
        len(discovered),
        indexed_files,
        skipped_files,
        removed_files,
        len(failed_files),
        total_chunks,
    )
    return IngestReport(
        full_rebuild=full_rebuild,
        rebuild_reason=rebuild_reason,
        discovered_files=len(discovered),
        indexed_files=indexed_files,
        skipped_files=skipped_files,
        removed_files=removed_files,
        failed_files=failed_files,
        chunks_written=chunks_written,
        total_chunks=total_chunks,
    )
