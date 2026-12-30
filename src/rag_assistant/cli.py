"""Command-line interface for ingestion, serving, and evaluation."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import typer
import uvicorn
from pydantic import ValidationError

from rag_assistant.config import Settings, load_settings
from rag_assistant.evaluate import run_evaluation
from rag_assistant.ingest import run_ingestion
from rag_assistant.logging_utils import configure_logging

app = typer.Typer(
    name="rag-assistant",
    help="Developer Docs Assistant RAG CLI (ingest, serve, eval).",
    no_args_is_help=True,
)


def _load_cli_settings() -> Settings:
    try:
        return load_settings()
    except ValidationError as exc:
        typer.secho(f"Configuration error:\n{exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from exc


@app.command()
def ingest(
    full: bool = typer.Option(
        False,
        "--full",
        help="Ignore stored hashes and rebuild the vector store from scratch.",
    ),
) -> None:
    """Index Markdown documentation from DOCS_DIR into Chroma."""
    settings = _load_cli_settings()
    secrets = (
        [settings.openrouter_api_key.get_secret_value()]
        if settings.openrouter_api_key is not None
        else []
    )
    configure_logging(settings.log_level, secrets=secrets)

    try:
        report = run_ingestion(settings=settings, full=full)
    except ValueError as exc:
        typer.secho(f"Configuration error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=2) from exc

    typer.echo(
        f"full_rebuild={report.full_rebuild} "
        f"discovered={report.discovered_files} "
        f"indexed={report.indexed_files} "
        f"skipped={report.skipped_files} "
        f"removed={report.removed_files} "
        f"chunks_written={report.chunks_written} "
        f"total_chunks={report.total_chunks}"
    )
    if report.rebuild_reason:
        typer.echo(f"rebuild_reason={report.rebuild_reason}")
    if report.failed_files:
        typer.secho(
            f"Failed files ({len(report.failed_files)}): {', '.join(report.failed_files)}",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host address."),
    port: int = typer.Option(8000, "--port", help="Bind port."),
    reload: bool = typer.Option(False, "--reload", help="Enable auto-reload for dev."),
) -> None:
    """Start the FastAPI server."""
    uvicorn.run("rag_assistant.api:app", host=host, port=port, reload=reload)


@app.command(name="eval")
def evaluate_cmd(
    mode: Literal["retrieval", "full"] = typer.Option(
        "retrieval",
        "--mode",
        help="retrieval (fast, no LLM calls) or full (end-to-end /ask).",
    ),
    set_a: Path = typer.Option(
        Path("eval/datasets/set_a_retrieval.jsonl"),
        "--set-a",
        help="Path to Set A retrieval JSONL dataset.",
    ),
    set_b: Path = typer.Option(
        Path("eval/datasets/set_b_refusal.jsonl"),
        "--set-b",
        help="Path to Set B refusal JSONL dataset.",
    ),
    output_dir: Path = typer.Option(
        Path("eval/results"),
        "--output-dir",
        help="Directory where JSON evaluation reports are written.",
    ),
    label: str | None = typer.Option(
        None,
        "--label",
        help="Optional human-readable label for this evaluation run.",
    ),
) -> None:
    """Run retrieval or end-to-end evaluation against Set A and Set B datasets."""
    settings = _load_cli_settings()
    secrets = (
        [settings.openrouter_api_key.get_secret_value()]
        if settings.openrouter_api_key is not None
        else []
    )
    configure_logging(settings.log_level, secrets=secrets)

    report = run_evaluation(
        settings=settings,
        mode=mode,
        set_a_path=set_a,
        set_b_path=set_b,
        output_dir=output_dir,
        label=label,
    )
    typer.echo(
        f"run_id={report.run_id} mode={report.mode} "
        f"hit@5={report.hit_rate_at_5:.3f} "
        f"section_hit@5={report.section_hit_rate_at_5:.3f} "
        f"mrr@5={report.mrr_at_5:.3f} "
        f"refusal_acc={report.refusal_accuracy:.3f} "
        f"citation_validity={report.citation_validity:.3f} "
        f"recommended_min_score={report.recommended_min_score:.2f}"
    )
    typer.echo(f"report_path={report.report_path}")
