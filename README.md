# payments-service

Asynchronous payment processing microservice. Accepts a payment request, hands it off to
a background consumer that emulates calling an external payment gateway, and notifies the
caller of the outcome via webhook.

## Layout

Two independently deployable Poetry projects, each with its own `pyproject.toml` /
`poetry.lock` / `Dockerfile` — no shared build context, no cross-imports:

```
app/        the API (FastAPI + Pydantic v2, SQLAlchemy 2.0 async, Alembic)
worker/     the RabbitMQ consumer (FastStream) + outbox relay
```

Both share the same Postgres database — `payments` and `outbox` — but not code. See
"Why two projects share a database but not models" below.

## Run

```bash
docker compose up --build
```

This starts four services: `postgres`, `rabbitmq`, `api` (built from `app/`, runs
`alembic upgrade head` then serves on `http://localhost:8000`, docs at `/docs`), and
`consumer` (built from `worker/`, no exposed port). RabbitMQ's management UI is at
`http://localhost:15672` (user/pass: `payments`/`payments`). `consumer` waits on `api`'s
healthcheck, so migrations are always applied before either process touches the schema.

All endpoints require `X-API-Key: dev-api-key-change-me` (see `API_KEY` in
`app/.env.example`/`docker-compose.yml`).

### Create a payment

```bash
curl -i -X POST http://localhost:8000/api/v1/payments \
  -H "X-API-Key: dev-api-key-change-me" \
  -H "Idempotency-Key: 3f9a2b7e-2b7a-4a1a-9c2e-1a2b3c4d5e6f" \
  -H "Content-Type: application/json" \
  -d '{
    "amount": "1500.00",
    "currency": "RUB",
    "description": "Order #42",
    "metadata": {"order_id": 42},
    "webhook_url": "https://example.com/webhooks/payments"
  }'
```

Returns `202 Accepted` immediately with `status: "pending"` — the gateway call and webhook
happen asynchronously in `consumer`.

### Fetch a payment

```bash
curl http://localhost:8000/api/v1/payments/{payment_id} -H "X-API-Key: dev-api-key-change-me"
```

Poll this (or wait for the webhook) to see `status` settle to `succeeded` or `failed`,
2-5 seconds after creation.

### Idempotency

Replaying the same `POST /api/v1/payments` with the same `Idempotency-Key` returns the
original payment — including across two concurrent requests racing on the same key — instead
of creating a duplicate. See "Outbox pattern" below for why this matters beyond just the API
contract.

## Architecture

### Outbox pattern

`POST /payments` never talks to RabbitMQ directly. It writes the `payments` row and an
`outbox` row (`event_type="payment.created"`, `payload={"payment_id": ...}`) in one DB
transaction (`app/src/services/payments.py`), so a payment can never be committed without
a durable record that an event must eventually reach the broker, and no event is ever
published for a payment that didn't actually get committed. A background loop in
`consumer` (`worker/src/outbox.py`) polls `outbox` for pending rows, publishes each to
the `payments.new` queue, and marks it `published` only after the broker confirms it —
`SELECT ... FOR UPDATE SKIP LOCKED` so a second relay instance (if this were ever scaled
out) would take a different batch instead of double-publishing.

### Consumer, retry and Dead Letter Queue

`worker/src/handlers/payment_new.py` is the single consumer described in the brief: it
reads a `{payment_id}` off `payments.new`, emulates the gateway call
(`worker/src/services/gateway.py`, 2-5s delay, 90%/10% split), writes the resulting
status to `payments`, and delivers a webhook (`worker/src/services/webhook.py`). The 10%
gateway "failure" is a **business outcome** (a declined charge) — it's written to the DB
as `status="failed"` and acked normally, never retried. Only **technical** failures
(webhook timeout/connection error, a DB error) go through retry:

- Each message carries an `x-delivery-attempt` header (starts at 1). On a technical
  failure with attempts remaining, the consumer republishes the same payload to
  `payments.retry` with the header incremented and a per-message `expiration` set to
  `RETRY_BASE_DELAY_SECONDS * 2 ** (attempt - 1)` (2s, then 4s) — then acks the original,
  since it's already been explicitly re-enqueued as a new message.
- `payments.retry` has no consumer; RabbitMQ just holds each message until its TTL
  expires, then dead-letters it back onto the `payments` exchange with routing key
  `payments.new` (via `x-dead-letter-exchange`/`x-dead-letter-routing-key` queue
  arguments) — no separate "replay" process needed.
- On redelivery, the consumer checks the payment's DB status first: if it's no longer
  `pending`, the gateway call is skipped (it must never be charged twice) and only the
  webhook is retried.
- After `MAX_DELIVERY_ATTEMPTS` (default 3) failed attempts, the message is routed to
  `payments.dead` instead of retried again. A real consumer is attached there
  (`handle_payment_dead`) that logs the failure loudly for manual investigation — the
  queue is durable, so nothing is silently dropped.

```
                 ┌──────────────┐
  outbox relay → │ payments.new │ → handle_payment_new (gateway + DB + webhook)
                 └──────────────┘        │ technical failure, attempts left
                        ▲                ▼
                        │        ┌────────────────┐  TTL expires (2^n backoff)
                        └────────┤ payments.retry │
                                 └────────────────┘
                                          │ attempts exhausted
                                          ▼
                                 ┌───────────────┐
                                 │ payments.dead │ → handle_payment_dead (log only)
                                 └───────────────┘
```

### Idempotency

The `payments.idempotency_key` column has a unique index. `create_payment` checks for an
existing row with that key first (handles the common case cheaply), but the real guarantee
is the unique constraint: if two requests race past that check simultaneously, the loser's
`INSERT` raises `IntegrityError`, which is caught and turned into the same idempotent-replay
response rather than a 500.

### Why two projects share a database but not models

`app/` and `worker/` are separate Poetry projects with separate `pyproject.toml`s,
`poetry.lock`s, and Dockerfiles — deliberately, so each image only installs and ships
what it actually runs (`worker`'s image has no FastAPI/Alembic; `api`'s has no
FastStream/httpx). The tradeoff: neither can `import` the other's code, so
`worker/src/models/{payment,outbox}.py` are hand-kept mirrors of
`app/src/models/{payment,outbox}.py` rather than a shared import — both read and write
the same Postgres tables, but `app/` alone owns the schema (its `alembic/` is the only
place migrations run). A column change there means updating both copies; this is the one
place the split has a real ongoing cost, in exchange for the two services never needing
to agree on a shared library version.

## Images

Both `app/Dockerfile` and `worker/Dockerfile` are multi-stage, Poetry-driven builds: a
`builder` stage resolves that project's own `poetry.lock` into an in-project `.venv`
(`poetry install --only main --no-root` — dev dependencies like `ruff` never leave the
builder, and `--no-root` skips installing the project itself as a package, since the
runtime stage runs directly against the `src/` tree rather than an installed
distribution); the final `runtime` stage copies over just that `.venv` plus `src/`
(and, for `app/`, `alembic/`), so neither Poetry nor pip/build tooling ends up in the
image that actually ships.

`app/Dockerfile` additionally installs `app/docker-entrypoint.sh` as its `ENTRYPOINT`:
every container start runs `alembic upgrade head` before `exec`-ing into uvicorn, not
just on first boot.

## Local development without Docker

Each project is set up independently:

```bash
cd app
poetry install
poetry run alembic upgrade head           # against a local Postgres, see below
poetry run uvicorn src.main:app --reload

cd ../worker
poetry install
poetry run python -m src.main              # consumer + outbox relay
```

Requires a local Postgres and RabbitMQ (e.g. `docker compose up postgres rabbitmq`), and
`DATABASE_URL`/`RABBITMQ_URL` pointed at `localhost` instead of the compose service names
(both projects' `src/config.py` defaults already assume `localhost`).

To generate a new migration after changing `app/src/models/`:

```bash
cd app
poetry run alembic revision --autogenerate -m "..."
```
