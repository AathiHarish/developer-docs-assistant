---
title: Background Tasks
version: "2.1"
---

# Background Tasks

Offload non-critical post-response work such as sending notification emails, recording analytics events, or cleaning up temporary files using `BackgroundTasks`.

## Scheduling tasks

Add a `BackgroundTasks` parameter to your handler and call `add_task(func, *args, **kwargs)`. NovaAPI executes queued tasks after the HTTP response is sent.

```python
from novaapi import BackgroundTasks

def write_audit_log(user_id: int, action: str) -> None:
    audit_store.append({"user_id": user_id, "action": action})

@app.post("/exports")
async def request_export(tasks: BackgroundTasks) -> dict[str, str]:
    tasks.add_task(write_audit_log, 42, "requested_export")
    return {"status": "accepted"}
```

## When to use a task queue

In-process `BackgroundTasks` are lost if the worker process crashes or restarts. For durable jobs, retries, or heavy CPU processing, publish messages to an external queue such as Celery, Dramatiq, or Redis Streams.
