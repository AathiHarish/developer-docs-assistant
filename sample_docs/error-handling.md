---
title: Error Handling
version: "2.1"
---

# Error Handling

Consistent error payloads make APIs easier to consume and debug. NovaAPI supports HTTP exceptions, custom domain exception handlers, and structured validation error formatting.

## HTTPException

Raise `HTTPException` from any route or dependency to abort request processing immediately with a status code, message detail, and optional headers.

```python
from novaapi import HTTPException

@app.get("/widgets/{widget_id}")
async def read_widget(widget_id: int) -> dict[str, int]:
    if widget_id == 0:
        raise HTTPException(status_code=404, detail="Widget not found")
    return {"id": widget_id}
```

## Custom exception handlers

Register global handlers with `@app.exception_handler(DomainError)` to map application exceptions to standardized JSON responses without duplicating `try/except` blocks across handlers.

```python
from novaapi.responses import JSONResponse

class QuotaExceededError(Exception):
    def __init__(self, limit: int) -> None:
        self.limit = limit

@app.exception_handler(QuotaExceededError)
async def quota_handler(request: Request, exc: QuotaExceededError) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content={"error": "quota_exceeded", "limit": exc.limit},
    )
```

## Validation errors

Override `RequestValidationError` if your clients require a custom envelope around HTTP `422` validation failures. Never return raw Python tracebacks in production responses.
