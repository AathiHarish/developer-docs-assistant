---
title: Deployment
version: "2.1"
---

# Deployment

Deploy NovaAPI in production behind a reverse proxy (such as Nginx, Caddy, or a cloud load balancer) running multiple ASGI worker processes.

## Docker container

Use a multi-stage Dockerfile and run the process as a non-root user. Pin dependencies and copy only runtime artifacts into the final image.

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY --chown=app:app src ./src
USER app
CMD ["nova", "serve", "app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
```

## Worker sizing

For CPU-light async I/O APIs, start with `2 * CPU_CORES` or `1` worker per container when orchestrated by Kubernetes horizontal pod autoscaling. Configure graceful shutdown timeout (`--timeout-graceful-shutdown 30`) so in-flight requests complete before container termination.

## Reverse proxy headers

Enable `--proxy-headers` and restrict `--forwarded-allow-ips` to your load balancer subnet so `request.client.host` reflects real client IPs securely.
