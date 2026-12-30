.PHONY: setup lint format typecheck test eval harness ingest serve

setup:
	uv sync --extra dev

lint:
	uv run ruff check src tests

format:
	uv run ruff format --check src tests

typecheck:
	uv run mypy

test:
	uv run pytest -m "not live" --cov=rag_assistant --cov-report=term-missing

eval:
	uv run rag-assistant eval --mode retrieval

ingest:
	uv run rag-assistant ingest

serve:
	uv run uvicorn rag_assistant.api:app --host 0.0.0.0 --port 8000 --reload

harness: lint format typecheck test
