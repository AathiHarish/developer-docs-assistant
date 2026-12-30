"""Chroma vector store wrapper with cosine similarity normalization and mismatch guards."""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings
from langchain_core.documents import Document


@dataclass(frozen=True)
class RetrievedChunk:
    """A single chunk returned from similarity search."""

    chunk_id: str
    text: str
    doc_title: str
    section_path: str
    url: str
    version: str
    file_path: str
    score: float


def cosine_distance_to_similarity(distance: float) -> float:
    """Convert Chroma cosine distance [0, 2] to clamped similarity [0, 1]."""
    return max(0.0, min(1.0, 1.0 - float(distance)))


class VectorStore:
    """Persistent Chroma collection configured for cosine similarity."""

    def __init__(self, chroma_dir: Path, collection_name: str = "developer_docs") -> None:
        self._chroma_dir = chroma_dir
        self._collection_name = collection_name
        self._chroma_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=str(self._chroma_dir),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collection = self._get_or_create_collection()

    def _get_or_create_collection(self) -> Any:
        return self._client.get_or_create_collection(
            name=self._collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def reset_collection(self) -> None:
        """Delete and recreate the vector collection cleanly."""
        with contextlib.suppress(Exception):
            self._client.delete_collection(name=self._collection_name)
        self._collection = self._get_or_create_collection()

    def count(self) -> int:
        """Return the number of indexed chunks."""
        return int(self._collection.count())

    def upsert_documents(
        self,
        documents: list[Document],
        embeddings: list[list[float]],
        embed_provider: str,
        embed_model: str,
    ) -> None:
        """Insert chunk records and metadata into Chroma."""
        if not documents:
            return
        if len(documents) != len(embeddings):
            raise ValueError(
                f"Document count ({len(documents)}) != embedding count ({len(embeddings)})"
            )
        indexed_at = datetime.now(UTC).isoformat()
        ids: list[str] = []
        texts: list[str] = []
        metadatas: list[dict[str, str | int]] = []

        for doc in documents:
            meta = doc.metadata
            chunk_id = str(meta["chunk_id"])
            ids.append(chunk_id)
            texts.append(doc.page_content)
            metadatas.append(
                {
                    "chunk_id": chunk_id,
                    "doc_title": str(meta["doc_title"]),
                    "section_path": str(meta["section_path"]),
                    "url": str(meta["url"]),
                    "version": str(meta["version"]),
                    "file_path": str(meta["file_path"]),
                    "file_hash": str(meta["file_hash"]),
                    "chunk_index": int(meta["chunk_index"]),
                    "embedding_model": embed_model,
                    "embedding_provider": embed_provider,
                    "indexed_at": indexed_at,
                }
            )

        self._collection.upsert(
            ids=ids,
            documents=texts,
            embeddings=embeddings,
            metadatas=metadatas,
        )

    def delete_file_chunks(self, file_path: str) -> None:
        """Delete all chunks belonging to a relative POSIX file path."""
        self._collection.delete(where={"file_path": file_path})

    def get_index_info(self) -> tuple[str | None, str | None, int | None, list[str]]:
        """Inspect indexed metadata for embedding provider/model, dim, and versions."""
        total = self.count()
        if total == 0:
            return None, None, None, []

        sample = self._collection.get(limit=1, include=["metadatas", "embeddings"])
        metadatas = sample.get("metadatas") or []
        embeddings = sample.get("embeddings")
        provider: str | None = None
        model: str | None = None
        dim: int | None = None

        if metadatas:
            first = metadatas[0] or {}
            raw_provider = first.get("embedding_provider")
            raw_model = first.get("embedding_model")
            provider = str(raw_provider) if raw_provider is not None else None
            model = str(raw_model) if raw_model is not None else None

        if embeddings is not None and len(embeddings) > 0:
            dim = len(embeddings[0])

        all_meta = self._collection.get(include=["metadatas"]).get("metadatas") or []
        versions = sorted(
            {
                str(m["version"])
                for m in all_meta
                if m and m.get("version") is not None and str(m["version"]).strip()
            }
        )
        return provider, model, dim, versions

    def check_compatibility(
        self, expected_provider: str, expected_model: str
    ) -> tuple[bool, str | None]:
        """Return (is_compatible, mismatch_reason) for query-time safety."""
        provider, model, _, _ = self.get_index_info()
        if provider is None and model is None:
            return True, None
        if provider != expected_provider or model != expected_model:
            return (
                False,
                f"Index built with ({provider}/{model}), but service is configured with "
                f"({expected_provider}/{expected_model}). Run ingest --full.",
            )
        return True, None

    def search(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        version: str | None = None,
    ) -> list[RetrievedChunk]:
        """Query top-k nearest chunks by cosine similarity with optional version filter."""
        total = self.count()
        if total == 0:
            return []

        where_filter: dict[str, Any] | None = {"version": version} if version else None
        results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, total),
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        ids_list = results.get("ids") or [[]]
        docs_list = results.get("documents") or [[]]
        metas_list = results.get("metadatas") or [[]]
        dists_list = results.get("distances") or [[]]

        ids = ids_list[0] if ids_list else []
        docs = docs_list[0] if docs_list else []
        metas = metas_list[0] if metas_list else []
        dists = dists_list[0] if dists_list else []

        retrieved: list[RetrievedChunk] = []
        for chunk_id, text, meta, dist in zip(ids, docs, metas, dists, strict=False):
            m = meta or {}
            retrieved.append(
                RetrievedChunk(
                    chunk_id=str(m.get("chunk_id", chunk_id)),
                    text=str(text),
                    doc_title=str(m.get("doc_title", "")),
                    section_path=str(m.get("section_path", "")),
                    url=str(m.get("url", "")),
                    version=str(m.get("version", "")),
                    file_path=str(m.get("file_path", "")),
                    score=round(cosine_distance_to_similarity(float(dist)), 4),
                )
            )
        return retrieved
