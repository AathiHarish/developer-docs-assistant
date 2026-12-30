---
title: Routing
version: "2.1"
---

# Routing

Routes map HTTP methods and URL paths to async or sync Python callables. NovaAPI validates parameters automatically from type annotations.

## Path parameters

Declare dynamic URL segments inside curly braces. NovaAPI parses and validates each parameter according to its Python type annotation before invoking the handler.

```python
from novaapi import NovaAPI

app = NovaAPI()

## Example comment inside code block (must not split chunk)
@app.get("/users/{user_id}")
async def get_user(user_id: int) -> dict[str, int]:
    return {"user_id": user_id}
```

If a client passes a non-integer such as `/users/abc`, NovaAPI automatically returns HTTP `422 Unprocessable Entity` with a structured validation error describing the invalid path parameter.

## Query parameters

Function parameters that do not appear in the path template are automatically interpreted as query parameters. Give them default values to make them optional.

```python
@app.get("/items")
async def list_items(limit: int = 20, offset: int = 0, q: str | None = None) -> dict[str, object]:
    return {"limit": limit, "offset": offset, "query": q}
```

Use `Annotated[int, Query(ge=1, le=100)]` to enforce lower and upper numeric bounds on query parameters.

## Routers and prefixes

Group related endpoints into a `Router` instance and attach a shared URL prefix, tags, and dependencies.

```python
from novaapi import Router

orders_router = Router(prefix="/api/v2/orders", tags=["orders"])

@orders_router.get("/{order_id}")
async def read_order(order_id: str) -> dict[str, str]:
    return {"order_id": order_id}

app.include_router(orders_router)
```

### Trailing slash policy

By default, NovaAPI normalizes trailing slashes with `redirect_slashes=True`, issuing a `307 Temporary Redirect`. Disable it on `NovaAPI(redirect_slashes=False)` for strict webhook endpoints where redirects break POST clients.
