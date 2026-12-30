---
title: Observability and Logging
version: "2.1"
---

# Observability and Logging

Instrument NovaAPI services with structured JSON logs, correlation IDs, Prometheus metrics, and OpenTelemetry tracing so production issues are diagnosable without guessing.

## Structured JSON logging

Emit one JSON object per log line containing `timestamp`, `level`, `request_id`, `path`, `status_code`, and `latency_ms`. Never log API keys, bearer tokens, passwords, or raw authorization headers.

## Request IDs

Read `X-Request-ID` from incoming requests (accepting only safe alphanumeric/dash values up to 64 characters) or generate a new `req_<hex>` ID. Attach the ID to response headers and every log entry emitted while handling the request.

## Health checks

Expose a lightweight `GET /health` endpoint that checks critical dependencies such as database connectivity and model store readiness. Return HTTP `200` when ready and HTTP `503` when degraded so orchestrators stop routing traffic to unhealthy pods.
