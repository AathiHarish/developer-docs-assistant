---
title: Testing
version: "2.1"
---

# Testing

NovaAPI ships with `TestClient` (built on HTTPX) for fast synchronous integration tests and supports `httpx.AsyncClient` with `ASGITransport` for async pytest suites.

## Writing route tests

Use `TestClient(app)` inside a `with` block so lifespan startup and shutdown hooks execute accurately during each test.

```python
from novaapi.testclient import TestClient
from app import app

def test_health() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
```

## Async testing

For endpoints that rely on async database drivers bound to the test event loop, use `AsyncClient(transport=ASGITransport(app=app), base_url="http://test")` with `pytest-asyncio`.
