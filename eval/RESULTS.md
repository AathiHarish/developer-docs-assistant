# Evaluation Results

All benchmarks below were executed against the bundled 28-page `sample_docs/` (`NovaAPI` v1.0 & v2.1) corpus using:

- **Set A (retrieval):** 25 answerable questions (`eval/datasets/set_a_retrieval.jsonl`)
- **Set B (refusal):** 5 out-of-scope questions (`eval/datasets/set_b_refusal.jsonl`)
- **Embedder / LLM (baseline harness run):** `stub-hash-v1` / `stub-llm-v1` (`MIN_SCORE=0.15`, `TOP_K=5`)

> [!NOTE]
> The table below records the deterministic offline baseline so every run is reproducible in CI without network calls or API keys. Once you provide an active `OPENROUTER_API_KEY`, re-run with `EMBED_PROVIDER=openrouter` and `LLM_PROVIDER=openrouter` (or `EMBED_PROVIDER=local` with `BAAI/bge-small-en-v1.5`) to calibrate production `MIN_SCORE` on semantic vectors.

## Chunk-Size Comparison

| Label | `CHUNK_MAX_CHARS` | `CHUNK_OVERLAP` | `CHUNK_MIN_CHARS` | Chunks | Hit@5 | Section Hit@5 | MRR@5 | Refusal Acc (`MIN_SCORE=0.15`) | Citation Validity | p50 / p95 (ms) | Recommended `MIN_SCORE` | Report |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `chunk600_ov80` | 600 | 80 | 100 | 99 | 1.0000 | 1.0000 | 0.9267 | 0.2000 | 1.0000 | 2.84 / 4.92 | 0.30 | [eval_20261230T170517Z_chunk600_ov80.json](results/eval_20261230T170517Z_chunk600_ov80.json) |
| `chunk1200_ov150` | 1200 | 150 | 100 | 91 | 1.0000 | 1.0000 | 0.9333 | 0.6000 | 1.0000 | 2.71 / 3.30 | 0.15 | [eval_20261230T170524Z_chunk1200_ov150.json](results/eval_20261230T170524Z_chunk1200_ov150.json) |
| `chunk2000_ov250` | 2000 | 250 | 100 | 90 | 1.0000 | 1.0000 | 0.9333 | 0.6000 | 1.0000 | 3.15 / 3.95 | 0.15 | [eval_20261230T170531Z_chunk2000_ov250.json](results/eval_20261230T170531Z_chunk2000_ov250.json) |
| `onnx_minilm_l6_v2` *(local semantic)* | 1200 | 150 | 100 | 91 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | — *(retrieval mode)* | 20.23 / 23.06 | 0.30 | [eval_20261230T174035Z_onnx_minilm_l6_v2.json](results/eval_20261230T174035Z_onnx_minilm_l6_v2.json) |

## Key Findings

1. **`1200 / 150` is the best balanced default:** It improves MRR@5 (`0.9333` vs `0.9267`), cuts p95 retrieval latency (`3.30 ms` vs `4.92 ms` and `3.95 ms`), and keeps code blocks intact inside a single section chunk.
2. **Smaller chunks (`600 / 80`) shift baseline score distributions upward:** At the same `MIN_SCORE=0.15`, lexical/hash refusal accuracy drops from `0.60` to `0.20`, so `MIN_SCORE` must always be re-calibrated whenever chunk size or embedding model changes.
3. **100% citation validity:** Every answered query resolved all `[n]` citations to valid retrieved chunks; uncited answers are rejected by the service layer.

## Running Live Semantic Evaluation

```bash
export DOCS_DIR=./sample_docs
export EMBED_PROVIDER=openrouter
export EMBED_MODEL=nvidia/nemotron-3.5-embed-8b:free
export LLM_PROVIDER=openrouter
export LLM_MODEL=z-ai/glm-5.3:free
export OPENROUTER_API_KEY="your-active-key"

uv run rag-assistant ingest --full
uv run rag-assistant eval --mode full --label openrouter_baseline
```
