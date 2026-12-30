from pathlib import Path

from rag_assistant.config import Settings
from rag_assistant.embeddings import StubHashEmbedder
from rag_assistant.ingest import run_ingestion
from rag_assistant.store import VectorStore


def test_incremental_ingest_skips_unchanged_and_tracks_changes(
    test_settings: Settings,
) -> None:
    embedder = StubHashEmbedder(model=test_settings.embed_model)
    store = VectorStore(
        chroma_dir=test_settings.chroma_dir,
        collection_name=test_settings.chroma_collection,
    )

    # First run indexes both files.
    first = run_ingestion(settings=test_settings, embedder=embedder, store=store)
    assert first.discovered_files == 2
    assert first.indexed_files == 2
    assert first.skipped_files == 0
    assert first.total_chunks > 0

    # Second run with no changes skips everything.
    second = run_ingestion(settings=test_settings, embedder=embedder, store=store)
    assert second.full_rebuild is False
    assert second.indexed_files == 0
    assert second.skipped_files == 2
    assert second.chunks_written == 0

    # Modify one file -> only that file re-indexed.
    routing = test_settings.docs_dir / "routing.md"
    routing.write_text(routing.read_text(encoding="utf-8") + "\nExtra line.\n", encoding="utf-8")
    third = run_ingestion(settings=test_settings, embedder=embedder, store=store)
    assert third.indexed_files == 1
    assert third.skipped_files == 1

    # Remove legacy file -> deleted from store and state.
    legacy = test_settings.docs_dir / "v1" / "routing.md"
    legacy.unlink()
    fourth = run_ingestion(settings=test_settings, embedder=embedder, store=store)
    assert fourth.removed_files == 1
    assert fourth.discovered_files == 1


def test_changing_chunk_size_triggers_full_rebuild(test_settings: Settings) -> None:
    embedder = StubHashEmbedder(model=test_settings.embed_model)
    store = VectorStore(
        chroma_dir=test_settings.chroma_dir,
        collection_name=test_settings.chroma_collection,
    )
    run_ingestion(settings=test_settings, embedder=embedder, store=store)

    updated = test_settings.model_copy(update={"chunk_max_chars": 800})
    rebuilt = run_ingestion(settings=updated, embedder=embedder, store=store)
    assert rebuilt.full_rebuild is True
    assert rebuilt.rebuild_reason is not None
    assert "chunk_max_chars" in rebuilt.rebuild_reason
    assert rebuilt.indexed_files == 2


def test_invalid_utf8_file_is_logged_and_reported_as_failed(
    test_settings: Settings,
) -> None:
    bad_file: Path = test_settings.docs_dir / "broken.md"
    bad_file.write_bytes(b"\xff\xfe\x00\x00invalid")

    embedder = StubHashEmbedder(model=test_settings.embed_model)
    store = VectorStore(
        chroma_dir=test_settings.chroma_dir,
        collection_name=test_settings.chroma_collection,
    )
    report = run_ingestion(settings=test_settings, embedder=embedder, store=store)
    assert "broken.md" in report.failed_files
    assert report.indexed_files == 2
