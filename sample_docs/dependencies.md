---
title: Dependency Injection
version: "2.1"
---

# Dependency Injection

NovaAPI's dependency injection container resolves shared resources such as database sessions, authenticated users, and feature flags per request.

## Defining dependencies

Wrap any callable or async generator with `Depends()`. Dependencies are cached within a single request lifecycle so multiple handlers or sub-dependencies share the same resolved instance.

```python
from typing import Annotated
from novaapi import Depends

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

DbDep = Annotated[Session, Depends(get_db)]

@app.get("/orders")
async def list_orders(db: DbDep) -> list[dict[str, str]]:
    return db.fetch_orders()
```

Generator dependencies automatically run their `finally` cleanup block after the HTTP response finishes sending, preventing leaked connections even when exceptions occur.

## Overriding dependencies in tests

Swap dependencies during automated tests using `app.dependency_overrides`. Always clear overrides after each test to prevent cross-test state leaks.

```python
app.dependency_overrides[get_db] = lambda: FakeSession()
# ... run test client request ...
app.dependency_overrides.clear()
```

## Scoped caching

Pass `Depends(get_config, use_cache=False)` when you need a fresh value on every call inside the same request, such as generating unique correlation tokens or nonces.
