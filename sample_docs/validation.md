---
title: Request Validation
version: "2.1"
---

# Request Validation

NovaAPI uses Pydantic v2 models to validate JSON request bodies, headers, cookies, and response payloads with minimal overhead.

## Request bodies

Define a Pydantic `BaseModel` subclass and type-annotate a handler parameter with it. NovaAPI parses the JSON payload, validates constraints, and rejects malformed requests with HTTP `422`.

```python
from pydantic import BaseModel, Field

class CreateItem(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    price: float = Field(gt=0)
    tags: list[str] = Field(default_factory=list)

@app.post("/items", status_code=201)
async def create_item(payload: CreateItem) -> CreateItem:
    return payload
```

## Response models

Specify `response_model=` on a route decorator (or annotate the return type) to serialize output, strip unexpected private fields such as `password_hash`, and document the exact schema in OpenAPI.

```python
class PublicUser(BaseModel):
    id: int
    email: str

@app.get("/me", response_model=PublicUser)
async def read_me() -> dict[str, object]:
    return {"id": 1, "email": "dev@novaapi.dev", "password_hash": "secret"}
```

## Custom validators

Use Pydantic's `@field_validator` or `@model_validator` decorators for cross-field rules such as verifying `end_date >= start_date`. Validation errors automatically map to standard HTTP `422` JSON responses with `loc`, `msg`, and `type` fields.
