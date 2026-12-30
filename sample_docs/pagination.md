---
title: Pagination
version: "2.1"
---

# Pagination

Always paginate collection endpoints to bound memory usage, query latency, and response payload sizes.

## Offset pagination

Simple for small datasets and jump-to-page tables. Accept `limit` (capped at `100`) and `offset` query parameters, and return `{items, total, limit, offset}`.

```python
@app.get("/books")
async def list_books(limit: int = 20, offset: int = 0) -> dict[str, object]:
    rows, total = await repo.fetch_books(limit=min(limit, 100), offset=offset)
    return {"items": rows, "total": total, "limit": limit, "offset": offset}
```

## Cursor pagination

For large or frequently updated feeds, use opaque keyset cursors encoding `(created_at, id)`. Cursor pagination eliminates duplicate or skipped records when new rows arrive during scrolling and scales in constant index time regardless of page depth.
