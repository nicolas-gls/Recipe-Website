# Partial-failure evidence

Captured: 2026-11-28

This evidence was collected from the local Docker Compose stack. It contains no
credentials or cloud account identifiers.

## Procedure

The stack was started with Docker Compose, then Catalog was stopped while SQL
Server, Shopping, and the UI remained running:

```bash
docker compose stop catalog
```

Shopping's own health endpoint was checked, followed by a real shopping-list
calculation request that requires Shopping to call Catalog over HTTP. The
persisted-list API identifies the browser/session scope with a client UUID:

```bash
CLIENT_ID='11111111-1111-1111-1111-111111111111'
curl http://localhost:8002/health
curl -X POST http://localhost:8002/shopping-list/calculate \
  -H "X-Client-ID: $CLIENT_ID"
```

## Recorded response

Shopping health before Catalog was stopped:

```text
HTTP 200
{"status":"ok","db":"ok","version":"local-compose"}
```

Catalog was then stopped. Shopping health continued to work:

```text
HTTP 200
{"status":"ok","db":"ok","version":"local-compose"}
```

The cross-service shopping-list calculation request returned the designed
controlled error:

```text
HTTP 503
{"detail":"Catalog service is currently unavailable."}
```

Catalog was restarted with `docker compose start catalog`, and Shopping health
returned HTTP 200 again. This demonstrates that Shopping reports the health of
its own database independently while the cross-seam user flow fails clearly and
does not hang or expose a stack trace.
