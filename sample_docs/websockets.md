---
title: WebSockets
version: "2.1"
---

# WebSockets

NovaAPI supports bidirectional WebSocket connections for live chat, collaborative editing, and telemetry dashboards.

## Basic endpoint

Decorate an async function with `@app.websocket("/ws")`, call `await websocket.accept()`, and loop until `WebSocketDisconnect` is raised.

```python
from novaapi import WebSocket, WebSocketDisconnect

@app.websocket("/ws/echo")
async def echo(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            message = await websocket.receive_text()
            await websocket.send_text(f"echo: {message}")
    except WebSocketDisconnect:
        pass
```

## Authenticating WebSockets

Browsers cannot attach custom `Authorization` headers during the WebSocket handshake. Authenticate clients using short-lived signed query tokens or HttpOnly session cookies, and validate the `Origin` header to block cross-site WebSocket hijacking.
