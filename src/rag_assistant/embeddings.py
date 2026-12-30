"""Pluggable embedding backends: OpenRouter, local sentence-transformers, and deterministic stub."""

from __future__ import annotations

import hashlib
import math
import re
import time
from typing import Any, Protocol

import httpx

from rag_assistant.config import Settings

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_TRANSIENT_STATUSES = {429, 500, 502, 503, 504}


class EmbedderError(RuntimeError):
    """Raised when an embedding backend fails."""


class Embedder(Protocol):
    """Protocol implemented by all embedding backends."""

    provider: str
    model: str

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        """Embed a batch of document texts."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Embed a single user query."""
        ...


class StubHashEmbedder:
    """Deterministic bag-of-words + bigram hashing embedder for offline tests and CI."""

    provider = "stub"

    def __init__(self, model: str = "stub-hash-v1", dim: int = 384) -> None:
        self.model = model
        self._dim = dim

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self._dim
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            return vec

        features: list[tuple[str, float]] = [(tok, 1.0) for tok in tokens]
        for i in range(len(tokens) - 1):
            features.append((f"{tokens[i]}_{tokens[i + 1]}", 0.5))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self._dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign * weight

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0.0:
            vec = [v / norm for v in vec]
        return vec

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        del batch_size
        return [self._embed_one(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)


class OpenRouterEmbedder:
    """OpenAI-compatible embeddings client targeting OpenRouter."""

    provider = "openrouter"

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://openrouter.ai/api/v1",
        timeout: float = 30.0,
        max_retries: int = 3,
        client: httpx.Client | None = None,
    ) -> None:
        self.model = model
        self._api_key = api_key
        self._endpoint = f"{base_url.rstrip('/')}/embeddings"
        self._timeout = timeout
        self._max_retries = max_retries
        self._client = client or httpx.Client(timeout=timeout)
        self._owns_client = client is None

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _embed_batch(self, batch: list[str]) -> list[list[float]]:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {"model": self.model, "input": batch}

        last_error: str | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.post(
                    self._endpoint,
                    headers=headers,
                    json=payload,
                    timeout=self._timeout,
                )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt < self._max_retries:
                    time.sleep(min(2.0**attempt, 8.0))
                    continue
                raise EmbedderError(f"Embedding request failed: {last_error}") from exc

            if response.status_code == 200:
                data: dict[str, Any] = response.json()
                items = sorted(data.get("data", []), key=lambda item: item.get("index", 0))
                if len(items) != len(batch):
                    raise EmbedderError(
                        f"Embedding count mismatch: expected {len(batch)}, got {len(items)}"
                    )
                return [[float(x) for x in item["embedding"]] for item in items]

            if response.status_code in _TRANSIENT_STATUSES and attempt < self._max_retries:
                time.sleep(min(2.0**attempt, 8.0))
                continue

            raise EmbedderError(
                f"Embedding API returned HTTP {response.status_code} for model {self.model}"
            )

        raise EmbedderError(f"Embedding request exhausted retries: {last_error}")

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), batch_size):
            vectors.extend(self._embed_batch(texts[start : start + batch_size]))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self._embed_batch([text])[0]


class LocalSentenceTransformerEmbedder:
    """Optional local sentence-transformers fallback embedder."""

    provider = "local"

    def __init__(self, model: str = "BAAI/bge-small-en-v1.5") -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise EmbedderError(
                "sentence-transformers is not installed. "
                "Install with: uv sync --extra local-embeddings"
            ) from exc
        self.model = model
        self._encoder = SentenceTransformer(model)

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        if not texts:
            return []
        encoded = self._encoder.encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [[float(x) for x in row] for row in encoded]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text], batch_size=1)[0]


class OnnxLocalEmbedder:
    """Lightweight local semantic embedder using Chroma's built-in ONNX MiniLM-L6-v2."""

    provider = "onnx"

    def __init__(self, model: str = "all-MiniLM-L6-v2") -> None:
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

        self.model = model
        self._ef = ONNXMiniLM_L6_V2()

    def embed_documents(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            encoded = self._ef(batch)
            vectors.extend([[float(x) for x in row] for row in encoded])
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text], batch_size=1)[0]


def create_embedder(settings: Settings) -> Embedder:
    """Instantiate the configured embedding backend."""
    if settings.embed_provider == "stub":
        return StubHashEmbedder(model=settings.embed_model)
    if settings.embed_provider == "onnx":
        return OnnxLocalEmbedder(model=settings.embed_model)
    if settings.embed_provider == "local":
        return LocalSentenceTransformerEmbedder(model=settings.embed_model)
    api_key = settings.require_openrouter_key()
    return OpenRouterEmbedder(
        api_key=api_key,
        model=settings.embed_model,
        base_url=settings.openrouter_base_url,
        timeout=settings.request_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )
