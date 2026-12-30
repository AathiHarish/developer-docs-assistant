# Developer Docs Assistant

Production-ready Retrieval-Augmented Generation (RAG) API and **React Chatbot UI** built with **Python**, **FastAPI**, **LangChain**, **Chroma**, and **React + Vite + TypeScript**. It answers questions strictly from indexed Markdown documentation with clickable inline citations, refusal gating, incremental re-indexing, structured JSONL logging, and an evaluation harness.

- Updated specification (v1.2): [docs/Developer Docs Assistant - Spec.md](docs/Developer%20Docs%20Assistant%20-%20Spec.md)
- Full benchmark report: [eval/RESULTS.md](eval/RESULTS.md)

## Chatbot UI

![Developer Docs Assistant React Chatbot UI](docs/images/ui-chatbot.png)

The React UI (`frontend/`) provides an interactive verification workbench backed by `GET /health` and `POST /ask`:

- Live **Index Health** panel (status, chunk count, indexed files, embedder/LLM models, mismatch alerts)
- **Version filter** (`All versions`, `v2.1`, `v1.0`, etc.) and **Top-K** slider (1–10)
- **Clickable inline `[n]` citation pills** that highlight and scroll to the matching source card
- Distinct **Grounded Answer**, **Refused (Unsupported)** (with top-3 suggested pages), and **HTTP error** cards showing latency and `X-Request-ID`
- Quick verify prompts and direct link to FastAPI's `/docs` Swagger UI

## Architecture

![Architecture: indexing runs offline; each ask reads the same Chroma store](docs/images/chart-c3dad404be98ac3e.png)

## Quickstart (under 10 commands)

```powershell
# 1. Install backend dependencies (Python 3.12 via uv)
uv sync --extra dev --python 3.12

# 2. Build the React chatbot UI (optional if already built; FastAPI serves frontend/dist automatically)
npm.cmd --prefix frontend install
npm.cmd --prefix frontend run build

# 3. Configure environment (copy template and set OPENROUTER_API_KEY)
Copy-Item .env.example .env

# 4. Index the bundled 28-page NovaAPI sample corpus (or point DOCS_DIR to your repo)
uv run rag-assistant ingest

# 5. Run the FastAPI server (React UI at http://127.0.0.1:8000/, Swagger UI at /docs)
uv run rag-assistant serve --host 127.0.0.1 --port 8000
```

### Frontend Dev Server (with hot reload)

Run the backend on port `8000`, then in a second terminal:

```powershell
npm.cmd --prefix frontend run dev
```

Vite serves the UI at `http://127.0.0.1:5173` and proxies `/ask` and `/health` to `http://127.0.0.1:8000`.

### Offline / CI Mode (no API key required)

```powershell
$env:DOCS_DIR = "./sample_docs"
$env:EMBED_PROVIDER = "stub"
$env:EMBED_MODEL = "stub-hash-v1"
$env:LLM_PROVIDER = "stub"
$env:MIN_SCORE = "0.18"
uv run rag-assistant ingest --full
uv run rag-assistant serve --host 127.0.0.1 --port 8000
```

Query directly via HTTP:

```powershell
curl.exe -X POST http://127.0.0.1:8000/ask `
  -H "Content-Type: application/json" `
  -d '{"question":"How do I declare path parameters?","version":"2.1","top_k":5}'
```

## Project Harness & Quality Gates

Run linting, formatting, strict `mypy` type checking, `pytest` (with coverage), and an offline end-to-end eval smoke check in one command:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/harness.ps1
```

Or individually via `Makefile`: `make lint`, `make format`, `make typecheck`, `make test`, `make eval`.

CI runs the same pipeline on every push and pull request via [.github/workflows/ci.yml](.github/workflows/ci.yml).

## API Endpoints

- **`GET /`**: Serves the built React chatbot UI (`frontend/dist/index.html`) when present.
- **`GET /health`**: Returns `200` (`ok` / `empty`) or `503` (`degraded`) with `chunk_count`, `indexed_files`, `embed_provider`, `embed_model`, `llm_model`, `index_mismatch`, and `versions`.
- **`POST /ask`**: Accepts `{question, version?, top_k?}`, propagates `X-Request-ID`, returns:
  - `200` answered: `{answered: true, answer, refusal_reason: null, sources: [...], request_id}`
  - `200` refused: `{answered: false, answer: "", refusal_reason, sources: [top 3 unique pages], request_id}`
  - `422` validation error, `429` rate limit exceeded, `503` upstream/index error, `500` unexpected error.

## Key Features

- **Incremental atomic ingestion:** SHA-256 file hashing skips unchanged docs; deleted files are cleaned up; `ingest_state.json` is written atomically via temp file + `os.replace`. Changing any chunking or embedding setting automatically forces a full rebuild.
- **Fence-aware Markdown chunker:** Tracks ```` ``` ```` / `~~~` code fences so `#`/`##` comments inside code never split chunks; preserves heading paths (`Routing > Path parameters`); merges short sections (`< CHUNK_MIN_CHARS`) forward (and last backward); splits oversized sections with overlap.
- **Pluggable embeddings & LLMs:** Supports `openrouter` (`nvidia/nemotron-3.5-embed-8b:free`, `z-ai/glm-5.3:free`), optional `local` sentence-transformers (`uv sync --extra local-embeddings`), and deterministic `stub` backends.
- **Prompt-injection & citation hardening:** XML-delimited `<doc>` blocks, explicit untrusted-data system rule, multi-citation normalization (`[1, 2]` → `[1][2]`), invalid marker stripping, and automatic refusal if zero valid citations remain.
- **Security & observability:** `SecretStr` config, bearer/`sk-or-*` redaction filter, thread-safe `logs/ask.jsonl` with per-step latencies, optional per-IP rate limiting, CORS configuration, and non-root multi-stage Docker image (building both the React UI and Python API).

## Evaluation Results

Baseline offline comparison across three chunk sizes on `sample_docs/` (25 Set A + 5 Set B questions, `stub-hash-v1` / `stub-llm-v1`, `MIN_SCORE=0.15`):

| Label | `CHUNK_MAX_CHARS` | `CHUNK_OVERLAP` | Chunks | Hit@5 | Section Hit@5 | MRR@5 | Refusal Acc | Citation Validity | p50 / p95 (ms) | Recommended `MIN_SCORE` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `chunk600_ov80` | 600 | 80 | 99 | 1.0000 | 1.0000 | 0.9267 | 0.2000 | 1.0000 | 2.84 / 4.92 | 0.30 |
| `chunk1200_ov150` | 1200 | 150 | 91 | 1.0000 | 1.0000 | 0.9333 | 0.6000 | 1.0000 | 2.71 / 3.30 | 0.15 |
| `chunk2000_ov250` | 2000 | 250 | 90 | 1.0000 | 1.0000 | 0.9333 | 0.6000 | 1.0000 | 3.15 / 3.95 | 0.15 |

See [eval/RESULTS.md](eval/RESULTS.md) for details and live OpenRouter evaluation instructions.

## Docker

```powershell
docker compose up --build
```
