---
title: Caching
version: "2.1"
---

# Caching

Reduce response latency and database load by combining HTTP cache headers with server-side memoization or Redis caches.

## HTTP cache headers

Set `Cache-Control: public, max-age=60` and `ETag` headers on safe `GET` endpoints returning non-personal data so browsers and CDNs can serve cached responses or revalidate cheaply with `If-None-Match` (`304 Not Modified`).

## Redis response cache

Use `@cache(ttl_seconds=300)` backed by Redis for expensive read-only aggregations. Include query parameters and tenant/version identifiers in the cache key to avoid serving stale or cross-tenant data.

## Invalidating entries

Prefer explicit key invalidation on write mutations (`POST`, `PUT`, `DELETE`) paired with conservative TTLs so cached views converge quickly if a worker crashes before invalidating.
