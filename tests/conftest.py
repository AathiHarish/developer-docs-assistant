"""Shared pytest fixtures for offline deterministic testing."""

from __future__ import annotations

from pathlib import Path

import pytest

from rag_assistant.config import Settings
from rag_assistant.embeddings import StubHashEmbedder
from rag_assistant.ingest import run_ingestion
from rag_assistant.llm import StubLlmClient
from rag_assistant.logging_utils import JsonlRequestLogger
from rag_assistant.service import RagService
from rag_assistant.store import VectorStore


@pytest.fixture
def sample_docs_dir(tmp_path: Path) -> Path:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "routing.md").write_text(
        """---
title: Routing
version: "2.1"
---

# Routing

Routes connect HTTP methods to handlers.

## Path parameters

Declare dynamic URL segments inside curly braces like `/users/{user_id}` so NovaAPI
parses and validates them automatically as integers or strings.

## Query parameters

Any function argument not listed in the path template is parsed as an optional or
required query parameter with default values and type constraints.
""",
        encoding="utf-8",
    )
    (docs / "v1").mkdir()
    (docs / "v1" / "routing.md").write_text(
        """---
title: Routing Legacy
version: "1.0"
---

# Routing Legacy

## Legacy path parameters

In NovaAPI 1.0, dynamic path segments use angle brackets like `/users/<int:user_id>`
instead of curly braces.
""",
        encoding="utf-8",
    )
    return docs


@pytest.fixture
def test_settings(tmp_path: Path, sample_docs_dir: Path) -> Settings:
    return Settings(
        docs_dir=sample_docs_dir,
        docs_base_url="https://docs.novaapi.dev",
        doc_version="2.1",
        chunk_max_chars=1200,
        chunk_overlap=150,
        chunk_min_chars=50,
        embed_provider="stub",
        embed_model="stub-hash-v1",
        llm_provider="stub",
        llm_model="stub-llm-v1",
        openrouter_api_key=None,
        top_k=5,
        min_score=0.20,
        chroma_dir=tmp_path / "chroma",
        logs_dir=tmp_path / "logs",
    )


@pytest.fixture
def indexed_service(test_settings: Settings) -> tuple[RagService, StubLlmClient]:
    embedder = StubHashEmbedder(model=test_settings.embed_model)
    store = VectorStore(
        chroma_dir=test_settings.chroma_dir,
        collection_name=test_settings.chroma_collection,
    )
    run_ingestion(settings=test_settings, embedder=embedder, store=store)
    llm = StubLlmClient(model=test_settings.llm_model)
    req_logger = JsonlRequestLogger(test_settings.ask_log_file, secrets=["secret-test-key"])
    service = RagService(
        settings=test_settings,
        embedder=embedder,
        store=store,
        llm_client=llm,
        request_logger=req_logger,
    )
    return service, llm
