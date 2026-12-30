---
title: CLI Reference
version: "2.1"
---

# CLI Reference

The `nova` command-line tool manages development servers, production workers, schema exports, and project scaffolding.

## Core commands

- `nova run app:app --reload`: starts a local development server with file watching.
- `nova serve app:app --host 0.0.0.0 --port 8000 --workers 4`: starts a production multi-worker server.
- `nova openapi app:app --output openapi.json`: exports the OpenAPI 3.1 schema without launching HTTP listeners.
- `nova routes app:app`: prints a table of registered methods, paths, handlers, and dependency names.

## Tip

Use `nova check app:app` in CI to verify imports, lifespan configuration, and Pydantic schemas before building container images.
