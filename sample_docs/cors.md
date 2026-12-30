---
title: CORS
version: "2.1"
---

# CORS

Cross-Origin Resource Sharing (CORS) controls which browser origins may call your NovaAPI service from frontend JavaScript applications.

## Configuring CORSMiddleware

Register `CORSMiddleware` with an explicit list of trusted origins. Avoid wildcard `allow_origins=["*"]` when `allow_credentials=True` because browsers reject that combination and permissive policies expose authenticated endpoints.

```python
from novaapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://app.example.com", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)
```

## Preflight caching

Set `max_age=600` to let browsers cache `OPTIONS` preflight responses for ten minutes, reducing extra round-trips on API-heavy single-page applications.
