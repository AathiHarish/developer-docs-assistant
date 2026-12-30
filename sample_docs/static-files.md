---
title: Static Files
version: "2.1"
---

# Static Files

Serve compiled frontend assets, downloads, or images directly during development or small deployments using `StaticFiles`.

## Mounting a directory

Use `app.mount("/static", StaticFiles(directory="public"), name="static")`. In high-traffic production setups, offload static asset delivery to a CDN or Nginx instead of Python workers.

## SPA fallback

Set `html=True` on `StaticFiles` when serving single-page applications so directory routes automatically resolve to `index.html`.
