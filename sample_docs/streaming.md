---
title: Streaming Responses
version: "2.1"
---

# Streaming Responses

Use `StreamingResponse` or Server-Sent Events (SSE) when sending large files, live logs, or incremental token output without buffering the entire payload in memory.

## Streaming bytes and files

Pass a sync or async generator to `StreamingResponse` with an appropriate `media_type`.

```python
from collections.abc import AsyncIterator
from novaapi.responses import StreamingResponse

async def csv_rows() -> AsyncIterator[str]:
    yield "id,name\n"
    for row in range(1, 5):
        yield f"{row},item-{row}\n"

@app.get("/export.csv")
async def export_csv() -> StreamingResponse:
    return StreamingResponse(csv_rows(), media_type="text/csv")
```

## Server-Sent Events

For real-time browser feeds, stream lines formatted as `data: <json>\n\n` with `media_type="text/event-stream"` and set `Cache-Control: no-cache` and `X-Accel-Buffering: no` so reverse proxies flush chunks immediately.
