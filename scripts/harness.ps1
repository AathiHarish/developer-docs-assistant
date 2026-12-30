param(
    [ValidateSet("all", "lint", "format", "typecheck", "test", "eval")]
    [string]$Task = "all"
)

$ErrorActionPreference = "Stop"

function Invoke-Step {
    param([string]$Name, [scriptblock]$Command)
    Write-Host "`n==> $Name" -ForegroundColor Cyan
    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "Step '$Name' failed with exit code $LASTEXITCODE"
    }
}

if ($Task -in @("all", "lint")) {
    Invoke-Step "Ruff Lint" { uv run ruff check src tests }
}

if ($Task -in @("all", "format")) {
    Invoke-Step "Ruff Format Check" { uv run ruff format --check src tests }
}

if ($Task -in @("all", "typecheck")) {
    Invoke-Step "Mypy Type Check" { uv run mypy }
}

if ($Task -in @("all", "test")) {
    Invoke-Step "Pytest (offline unit + integration + API)" {
        uv run pytest -m "not live" --cov=rag_assistant --cov-report=term-missing
    }
}

if ($Task -in @("all", "eval")) {
    if (Test-Path "eval/datasets/set_a_retrieval.jsonl") {
        Invoke-Step "Retrieval Eval Smoke Check (stub embedder)" {
            $env:DOCS_DIR = "./sample_docs"
            $env:EMBED_PROVIDER = "stub"
            $env:EMBED_MODEL = "stub-hash-v1"
            $env:LLM_PROVIDER = "stub"
            $env:CHROMA_DIR = "./.eval_smoke_chroma"
            $env:LOGS_DIR = "./.eval_smoke_logs"
            try {
                uv run rag-assistant ingest --full
                uv run rag-assistant eval --mode full --output-dir ./.eval_smoke_results
            }
            finally {
                Remove-Item -Recurse -Force "./.eval_smoke_chroma", "./.eval_smoke_logs", "./.eval_smoke_results" -ErrorAction SilentlyContinue
            }
        }
    }
}

Write-Host "`nAll requested harness checks passed!" -ForegroundColor Green
