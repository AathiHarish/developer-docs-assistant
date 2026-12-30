---
title: Lifespan Events (Legacy v1.0)
version: "1.0"
---

# Lifespan Events in NovaAPI v1.0

This legacy document describes startup and shutdown hooks in NovaAPI **1.0**.

## Startup and shutdown decorators

In NovaAPI 1.0, register lifecycle hooks using `@app.on_event("startup")` and `@app.on_event("shutdown")`. Multiple functions may be registered for each phase and run sequentially. Both decorators were removed in NovaAPI 2.0 in favor of the `lifespan` async context manager.
