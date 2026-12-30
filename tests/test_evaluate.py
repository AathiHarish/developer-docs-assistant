import json
from pathlib import Path

from rag_assistant.config import Settings
from rag_assistant.embeddings import StubHashEmbedder
from rag_assistant.evaluate import run_evaluation
from rag_assistant.ingest import run_ingestion
from rag_assistant.llm import StubLlmClient
from rag_assistant.store import VectorStore


def test_evaluation_pipeline_produces_report(
    test_settings: Settings,
    tmp_path: Path,
) -> None:
    embedder = StubHashEmbedder(model=test_settings.embed_model)
    store = VectorStore(
        chroma_dir=test_settings.chroma_dir,
        collection_name=test_settings.chroma_collection,
    )
    run_ingestion(settings=test_settings, embedder=embedder, store=store)

    set_a = tmp_path / "set_a.jsonl"
    set_a.write_text(
        json.dumps(
            {
                "id": "A1",
                "question": "How do I declare dynamic path parameters in curly braces?",
                "expected_url": "https://docs.novaapi.dev/routing",
                "expected_section": "Path parameters",
                "version": "2.1",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    set_b = tmp_path / "set_b.jsonl"
    set_b.write_text(
        json.dumps({"id": "B1", "question": "What is the weather in Tokyo tomorrow?"}) + "\n",
        encoding="utf-8",
    )

    report = run_evaluation(
        settings=test_settings,
        mode="full",
        set_a_path=set_a,
        set_b_path=set_b,
        output_dir=tmp_path / "results",
        label="test",
        embedder=embedder,
        store=store,
        llm_client=StubLlmClient(),
    )
    assert report.hit_rate_at_5 == 1.0
    assert report.section_hit_rate_at_5 == 1.0
    assert report.mrr_at_5 == 1.0
    assert report.citation_validity == 1.0
    assert Path(report.report_path).exists()
