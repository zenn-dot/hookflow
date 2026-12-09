# HookFlow — Event Delivery & Webhook Platform

A small backend MVP: register webhook endpoints, create events, and HookFlow
delivers each event to the webhook URL as a **signed HTTP POST**, records the
result, and lets you **retry** failed deliveries.

Built with FastAPI, PostgreSQL, SQLAlchemy 2.0, Alembic, Pydantic, Pytest and Docker.

## Features

- **Webhook management** — create, list, get, update (PATCH), delete. Each webhook has a name, target URL, secret and active flag.
- **Event delivery** — `POST /events` stores the event and immediately sends it to the webhook URL (synchronously). Delivery status is `pending`, `success` or `failed`; any 2xx response is a success.
- **Retries** — `POST /deliveries/{id}/retry` re-sends a failed delivery, up to `MAX_DELIVERY_ATTEMPTS` total attempts (default 5). Every attempt is kept.
- **Security** — every request is signed with HMAC SHA-256 using the webhook's secret. Secrets are never returned by `GET` endpoints.
- **Delivery logs** — each attempt stores HTTP status code, response body (truncated), error message, duration and timestamp.
- **Swagger UI** at `/docs`, OpenAPI JSON at `/openapi.json`.

## Project structure

```
app/
  main.py              FastAPI app + router registration
  config.py            settings from environment variables
  database.py          SQLAlchemy engine, session, get_db dependency
  models.py            tables: Webhook, Event, Delivery, DeliveryAttempt
  schemas.py           Pydantic request/response models
  security.py          secret generation + HMAC signing/verification
  services/delivery.py builds the request, sends it, saves the result
  routers/             webhooks.py, events.py, deliveries.py
alembic/               migrations (versions/0001_initial_schema.py)
tests/                 pytest tests (SQLite in memory, network faked)
scripts/receiver.py    tiny local receiver to try deliveries and verify signatures
```

### How the data fits together

```
Webhook 1 ── * Event 1 ── 1 Delivery 1 ── * DeliveryAttempt
```

A delivery is the "job" of getting one event to one webhook. Each try (the first
send and every retry) adds a `DeliveryAttempt` row, which is the delivery history.

## Run with Docker (recommended)

```bash
docker compose up --build
```

This starts PostgreSQL, runs `alembic upgrade head`, then starts the API.
Open http://localhost:8000/docs.

Stop with `Ctrl+C`; `docker compose down -v` also deletes the database volume.

## Run locally (without Docker for the API)

You need Python 3.11+ and a PostgreSQL database.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # edit DATABASE_URL if needed
docker compose up -d db            # or use your own PostgreSQL
alembic upgrade head
uvicorn app.main:app --reload
```

## Run the tests

```bash
pytest
```

Tests use an in-memory SQLite database and a fake HTTP layer, so they need
no PostgreSQL and make no real network calls. (`tests/test_migrations.py` runs the
Alembic migration against a temporary SQLite file.)

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `postgresql+psycopg2://hookflow:hookflow@localhost:5432/hookflow` | Database connection |
| `MAX_DELIVERY_ATTEMPTS` | `5` | Total attempts per delivery (first send counts as 1) |
| `DELIVERY_TIMEOUT_SECONDS` | `5` | Timeout when calling a webhook URL |

## Try it end to end

1. Create a webhook (see the examples below) and **save the `secret` from the response**.
2. Start the local receiver with that secret:
   ```bash
   python scripts/receiver.py whsec_YOUR_SECRET
   ```
   Use `http://localhost:9000/` as the webhook URL (or `http://host.docker.internal:9000/` if the API runs in Docker). Add `?fail=1` to make the receiver answer 500 so you can test retries.
3. Create an event and watch the receiver print `signature valid: True`.

## API overview

| Method | Path | Purpose |
|---|---|---|
| POST | `/webhooks` | Create webhook |
| GET | `/webhooks` | List webhooks (`skip`, `limit`) |
| GET | `/webhooks/{id}` | Get webhook |
| PATCH | `/webhooks/{id}` | Update name / url / is_active |
| DELETE | `/webhooks/{id}` | Delete webhook (and its events/deliveries) |
| POST | `/events` | Create event and deliver it now |
| GET | `/events`, `/events/{id}` | View events (with delivery status) |
| GET | `/deliveries` | List deliveries (filter `status`, `webhook_id`) |
| GET | `/deliveries/{id}` | Delivery details + full attempt history |
| POST | `/deliveries/{id}/retry` | Retry a failed delivery |
| GET | `/health` | Health check |

## Example requests and responses

> These examples show the response shape. IDs, timestamps and secrets will differ on your machine.

### Create a webhook (secret generated for you)

```bash
curl -X POST http://localhost:8000/webhooks \
  -H "Content-Type: application/json" \
  -d '{"name": "Order notifications", "url": "http://host.docker.internal:9000/"}'
```

`201 Created`
```json
{
  "id": 1,
  "name": "Order notifications",
  "url": "http://host.docker.internal:9000/",
  "is_active": true,
  "created_at": "2026-12-09T06:40:12.114523Z",
  "updated_at": "2026-12-09T06:40:12.114523Z",
  "secret": "whsec_k3J0v...redacted...Qw"
}
```

The `secret` is shown **only here**. If you send your own `secret` (16+ chars) it is
never echoed back. All other endpoints leave the secret out:

```bash
curl http://localhost:8000/webhooks/1
```
```json
{
  "id": 1,
  "name": "Order notifications",
  "url": "http://host.docker.internal:9000/",
  "is_active": true,
  "created_at": "2026-12-09T06:40:12.114523Z",
  "updated_at": "2026-12-09T06:40:12.114523Z"
}
```

### Update / delete a webhook

```bash
curl -X PATCH http://localhost:8000/webhooks/1 \
  -H "Content-Type: application/json" -d '{"is_active": false}'

curl -X DELETE http://localhost:8000/webhooks/1     # 204 No Content
```

### Create an event (successful delivery)

```bash
curl -X POST http://localhost:8000/events \
  -H "Content-Type: application/json" \
  -d '{"webhook_id": 1, "event_type": "order.created", "payload": {"order_id": 42, "total": 19.99}}'
```

`201 Created`
```json
{
  "id": 1,
  "webhook_id": 1,
  "event_type": "order.created",
  "payload": {"order_id": 42, "total": 19.99},
  "created_at": "2026-12-09T06:41:03.502211Z",
  "delivery": {
    "id": 1,
    "event_id": 1,
    "status": "success",
    "attempt_count": 1,
    "last_status_code": 200,
    "last_error": null,
    "last_attempt_at": "2026-12-09T06:41:03.540870Z",
    "created_at": "2026-12-09T06:41:03.520114Z"
  }
}
```

### A failed delivery

If the receiver returns a non-2xx status, times out, or can't be reached, the
event is still created (`201`) but the delivery is marked `failed`:

```json
{
  "id": 2,
  "webhook_id": 1,
  "event_type": "order.created",
  "payload": {"order_id": 43},
  "created_at": "2026-12-09T06:42:10.100000Z",
  "delivery": {
    "id": 2,
    "event_id": 2,
    "status": "failed",
    "attempt_count": 1,
    "last_status_code": 500,
    "last_error": "Receiver responded with HTTP 500",
    "last_attempt_at": "2026-12-09T06:42:10.140000Z",
    "created_at": "2026-12-09T06:42:10.120000Z"
  }
}
```

### Retry a failed delivery

```bash
curl -X POST http://localhost:8000/deliveries/2/retry
```

`200 OK` — the response includes the full attempt history:
```json
{
  "id": 2,
  "event_id": 2,
  "status": "success",
  "attempt_count": 2,
  "last_status_code": 200,
  "last_error": null,
  "last_attempt_at": "2026-12-09T06:43:00.000000Z",
  "created_at": "2026-12-09T06:42:10.120000Z",
  "attempts": [
    {
      "attempt_number": 1,
      "success": false,
      "status_code": 500,
      "response_body": "rejected",
      "error": "Receiver responded with HTTP 500",
      "duration_ms": 12,
      "created_at": "2026-12-09T06:42:10.140000Z"
    },
    {
      "attempt_number": 2,
      "success": true,
      "status_code": 200,
      "response_body": "ok",
      "error": null,
      "duration_ms": 9,
      "created_at": "2026-12-09T06:43:00.000000Z"
    }
  ]
}
```

Retry errors return `409 Conflict` with a message, e.g. `{"detail": "Maximum attempts reached (5)"}`,
`"Delivery already succeeded"`, or `"Webhook is inactive"`.

### List deliveries

```bash
curl "http://localhost:8000/deliveries?status=failed&webhook_id=1"
```

## How signing works (for webhook receivers)

Every delivery is a `POST` with a JSON body and these headers:

| Header | Value |
|---|---|
| `X-HookFlow-Event` | event type, e.g. `order.created` |
| `X-HookFlow-Delivery` | delivery id |
| `X-HookFlow-Timestamp` | Unix time (seconds) when the request was signed |
| `X-HookFlow-Signature` | `sha256=` + HMAC-SHA256 hex digest |

The signature is `HMAC_SHA256(secret, "<timestamp>.<raw request body>")`.
A receiver should recompute it from the **raw body bytes** and compare with a
constant-time comparison. Python example (this is `verify_signature` in `app/security.py`):

```python
import hmac, hashlib

def verify(secret: str, timestamp: str, raw_body: bytes, signature: str) -> bool:
    expected = "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
```

Receivers should also reject old timestamps (e.g. older than 5 minutes) to prevent replay attacks.

The body looks like:
```json
{"created_at":"2026-12-09T06:41:03.502211+00:00","data":{"order_id":42},"id":1,"type":"order.created"}
```

## Design decisions and limitations

This is a learning/portfolio MVP, so some things are deliberately simple:

- **Synchronous delivery.** `POST /events` waits for the receiver (up to the timeout). No background workers and **no Redis**; neither is needed for this scope.
- **Manual retries only.** Failed deliveries are retried by calling the retry endpoint; there is no automatic retry or backoff.
- **One webhook per event.** An event targets a single `webhook_id` (no fan-out to all webhooks).
- **No authentication** on the HookFlow API itself.
- **Secrets are stored in plain text** in the database because the raw secret is needed to sign. A real system would encrypt them at rest. There is no secret rotation.
- **No SSRF protection.** The API will call any http(s) URL you register, including internal addresses. Don't expose this deployment publicly as-is.
- **No rate limiting, pagination metadata, or delivery ordering guarantees.**

Ideas for later: background worker with exponential backoff, API keys, secret rotation, fan-out by event type, SSRF allow/deny lists.
