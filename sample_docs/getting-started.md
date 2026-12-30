---
title: Getting Started
version: "2.1"
---

# Getting Started with NovaAPI

NovaAPI is a lightweight, type-safe Python web framework for building HTTP and WebSocket APIs. It combines Pydantic v2 validation, automatic OpenAPI 3.1 generation, and async-first request handling.

## Installation

Install NovaAPI using `uv` or `pip`. For production deployments, include the `standard` extra to install the high-performance ASGI server and event loop extensions.

```bash
# Install core library
pip install novaapi

# Install with production server extras
pip install "novaapi[standard]"
```

NovaAPI requires Python 3.11 or newer. Older Python versions are not supported in the v2.x series.

## Quickstart

Create a file named `app.py` with a single `NovaAPI` instance and a decorated route handler.

```python
from novaapi import NovaAPI

app = NovaAPI(title="Inventory API", version="1.0.0")

# Basic health route
@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
```

Run the development server with auto-reload enabled:

```bash
nova run app:app --reload --port 8000
```

Interactive API documentation is immediately available at `/docs` (Swagger UI) and `/redoc`.

## Project Structure

For medium and large services, place routers under `app/routers/`, schemas under `app/schemas/`, and configuration in `app/config.py`. Mount each router with `app.include_router()`.
