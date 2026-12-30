---
title: Lifespan Events
version: "2.1"
---

# Lifespan Events

Use an async context manager passed to `NovaAPI(lifespan=...)` to initialize and cleanly close shared resources such as HTTP clients, connection pools, and caches.

## Startup and shutdown

Code before `yield` runs once before the server accepts traffic. Code after `yield` runs once during graceful shutdown.

```python
from contextlib import asynccontextmanager
from novaapi import NovaAPI

@asynccontextmanager
async def lifespan(app: NovaAPI):
    app.state.pool = await create_db_pool()
    yield
    await app.state.pool.close()

app = NovaAPI(lifespan=lifespan)
```

Deprecated `@app.on_event("startup")` and `@app.on_event("shutdown")` decorators were removed in NovaAPI 2.0. Always migrate legacy services to `lifespan`.

## Sharing state

Attach initialized clients to `app.state` and expose them to route handlers via dependencies reading `request.app.state`. This simplifies testing because `TestClient` executes lifespan events when used as a context manager.
