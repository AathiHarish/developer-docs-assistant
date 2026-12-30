---
title: OpenAPI and Docs
version: "2.1"
---

# OpenAPI and Docs

NovaAPI automatically generates an OpenAPI 3.1 schema from your route signatures, type hints, docstrings, and Pydantic models.

## Customizing metadata

Pass `title`, `version`, `summary`, `description`, and `openapi_tags` to the `NovaAPI` constructor to customize the generated specification and interactive UI.

```python
app = NovaAPI(
    title="Billing API",
    version="2.4.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)
```

## Disabling docs in production

Set `docs_url=None`, `redoc_url=None`, and `openapi_url=None` for internal or sensitive production services that should not advertise interactive endpoints publicly.
