---
title: Migration Guide v1 to v2
version: "2.1"
---

# Migration Guide: v1.0 to v2.1

This guide summarizes the breaking changes required when upgrading a NovaAPI 1.0 service to NovaAPI 2.1.

## Breaking changes

1. Replace angle-bracket route templates (`/users/<int:id>`) with curly-brace templates (`/users/{id}: int`).
2. Replace `app.register_blueprint()` with `app.include_router()`.
3. Migrate `@app.on_event("startup")` and `@app.on_event("shutdown")` to an `@asynccontextmanager` passed to `NovaAPI(lifespan=...)`.
4. Upgrade Pydantic schemas from v1 `@validator` to Pydantic v2 `@field_validator` and `model_config = ConfigDict(...)`.
5. Upgrade runtime Python to **3.11 or newer**; Python 3.9 and 3.10 are no longer supported.
