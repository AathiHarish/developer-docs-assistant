---
title: Middleware
version: "2.1"
---

# Middleware

Middleware wraps every incoming HTTP request and outgoing response, enabling cross-cutting logic like timing headers, structured logging, and request IDs.

## Writing custom middleware

Use `@app.middleware("http")` to intercept requests before they reach a route handler. Execution follows an onion model: the last registered middleware runs first on the request and last on the response.

```python
import time
from novaapi import Request

@app.middleware("http")
async def add_process_time(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
    return response
```

## Pure ASGI middleware

For maximum throughput or streaming responses, prefer pure ASGI middleware classes registered via `app.add_middleware(MyASGIMiddleware)`. Pure ASGI middleware avoids buffering request or response bodies in memory.

### Execution order

Register authentication middleware before compression middleware so rejected `401` responses are returned immediately without wasting CPU on gzip compression.
