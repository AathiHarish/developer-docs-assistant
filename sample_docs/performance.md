---
title: Performance Tuning
version: "2.1"
---

# Performance Tuning

NovaAPI is designed for high concurrency on async I/O workloads. Follow these guidelines to prevent event loop stalls and achieve predictable p99 latencies.

## Async vs sync handlers

Define handlers with `async def` only when every call inside them is genuinely non-blocking (`httpx.AsyncClient`, `asyncpg`, `aiofiles`). If a route calls blocking libraries such as synchronous SQLAlchemy, `requests`, or CPU-bound image processing, declare it as a regular `def` function so NovaAPI automatically dispatches it to the worker threadpool instead of stalling the entire event loop.

In addition, long-running serialization pipelines or large JSON payloads benefit significantly from enabling `ORJSONResponse` as the default response class, which serializes Pydantic models and nested dictionaries up to five times faster than the standard library `json` module while automatically supporting `datetime`, `UUID`, and `dataclass` types without custom encoders.

Always reuse a single `httpx.AsyncClient` created inside the application `lifespan` context manager instead of instantiating a new client per request. Creating a fresh HTTP client inside a route handler bypasses connection pooling, triggers repeated TLS handshakes, and can exhaust ephemeral TCP ports under sustained load.

For database-backed services, measure pool saturation, query count per request, and slow-query latency before increasing worker counts. Adding extra ASGI workers when the database connection pool is already saturated increases context-switching overhead and worsens tail latency rather than improving throughput.
