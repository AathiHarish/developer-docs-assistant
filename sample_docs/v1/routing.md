---
title: Routing (Legacy v1.0)
version: "1.0"
---

# Routing in NovaAPI v1.0

This legacy document describes routing behavior specific to NovaAPI **1.0**. Upgrade to v2.1 for `Annotated` parameter metadata and improved trailing slash handling.

## Legacy path parameters

In NovaAPI 1.0, dynamic path segments use angle brackets such as `@app.get("/users/<int:user_id>")` instead of curly braces. That syntax was removed in NovaAPI 2.0.

## Legacy router registration

In v1.0, attach sub-routers using `app.register_blueprint(orders_bp, url_prefix="/orders")`. In v2.1 this method was renamed to `app.include_router()`.
