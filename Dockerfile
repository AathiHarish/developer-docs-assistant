FROM node:22-slim AS ui-builder

WORKDIR /ui
COPY frontend/package.json ./
RUN npm install
COPY frontend ./
RUN npm run build

FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

RUN pip install --no-cache-dir uv

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src

RUN uv venv /opt/venv && \
    uv pip install --python /opt/venv/bin/python .

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    CHROMA_DIR=/data/chroma \
    LOGS_DIR=/data/logs \
    DOCS_DIR=/app/sample_docs

RUN groupadd --system app && useradd --system --gid app --home-dir /app app && \
    mkdir -p /data/chroma /data/logs && \
    chown -R app:app /data

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --from=ui-builder --chown=app:app /ui/dist ./frontend/dist
COPY --chown=app:app sample_docs ./sample_docs
COPY --chown=app:app src ./src

USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["uvicorn", "rag_assistant.api:app", "--host", "0.0.0.0", "--port", "8000"]
