---
title: Rate Limiting
version: "2.1"
---

# Rate Limiting

Protect expensive endpoints and downstream APIs from traffic spikes or abuse by applying request rate limits per IP address or API key.

## Sliding window limiter

NovaAPI provides an in-memory limiter via `RateLimiter(requests_per_minute=60)` for single-process deployments. Exceeded requests receive HTTP `429 Too Many Requests` with a `Retry-After` header indicating seconds until the next slot opens.

```python
from novaapi.middleware.ratelimit import RateLimiter

app.add_middleware(RateLimiter, requests_per_minute=120, exclude_paths=["/health"])
```

## Distributed deployments

When running multiple worker processes or replicas behind a load balancer, switch to a Redis-backed limiter so quotas are shared globally across instances instead of multiplying by worker count.
