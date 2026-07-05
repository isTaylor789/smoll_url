# Smoll URL 🔗

Minimal URL shortener API — three endpoints, one database table, `nanoid(7)` short codes. Built as an **architectural experiment** in hybrid modular design: an autonomous domain module wired into shared infrastructure via dependency injection.

> **Status:** Functional. All three endpoints implemented, rate limiting active, Redis counter with eventual consistency to PostgreSQL. Legacy image-generation code pending cleanup.

## Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/api/v1/shorten` | Create a short URL from a long URL |
| `GET` | `/{short_code}` | Redirect (302) to the original long URL |
| `GET` | `/api/v1/shorten/{short_code}` | Get stats for a short code |

### `POST /api/v1/shorten`

Turn a long URL into a short one.

```
POST /api/v1/shorten
Content-Type: application/json

{
  "long_url": "https://example.com/very/long/path?with=params",
  "ttl_hours": 24
}
```

**Response `201 Created`:**

```json
{
  "success": true,
  "status": 201,
  "message": "Short URL created successfully",
  "data": {
    "short_code": "Ab3Xkz7",
    "long_url": "https://example.com/very/long/path?with=params",
    "created_at": "2025-06-30T12:00:00+00:00",
    "expires_at": "2025-07-01T12:00:00+00:00"
  }
}
```

- `ttl_hours` is optional (default: **720h / 30 days**). Range: `1`–`720`.
- Duplicate `long_url` with an active (non-expired) short URL returns the existing record.
- Short codes are 7-character alphanumeric identifiers generated with `nanoid` (62⁷ ≈ 3.5 trillion combinations).

### `GET /{short_code}`

Resolve a short code to its original URL. This is the hot path — optimised for speed.

```
GET /Ab3Xkz7
```

**Response `302 Found`:** `Location: https://example.com/very/long/path?with=params`

- Uses HTTP 302 (not 301) because short URLs have an expiration and we need accurate click tracking.
- Returns `404 Not Found` if the short code doesn't exist or has expired.
- Increments the click counter atomically in Redis (no DB write on the hot path).

### `GET /api/v1/shorten/{short_code}`

Get live stats for a short code, including the real-time click count from Redis.

```
GET /api/v1/shorten/Ab3Xkz7
```

**Response `200 OK`:**

```json
{
  "success": true,
  "status": 200,
  "message": "Operation successful",
  "data": {
    "short_code": "Ab3Xkz7",
    "long_url": "https://example.com/very/long/path?with=params",
    "click_count": 42,
    "created_at": "2025-06-30T12:00:00+00:00",
    "expires_at": "2025-07-01T12:00:00+00:00"
  }
}
```

- The `click_count` is reconciled between Redis and PostgreSQL on cache miss (see [Click counter consistency](#click-counter-consistency)).
- Returns `404 Not Found` if the short code doesn't exist or has expired.

## Architecture

### Hybrid: autonomous module + shared infrastructure

The `url/` module is a **portable block** containing all its layers — no domain logic leaks into the rest of the project. Shared infrastructure (DB, Redis, middlewares, rate limiter) lives at the root level and is injected via a composition root.

```
src/
├── main.py                        # FastAPI entry, lifespan, exception handlers, CORS
├── conf/
│   ├── container.py               # Composition root — wires everything together
│   ├── db.py                      # SQLAlchemy async engine, session factory, Base
│   └── routes.py                  # Router registration
├── middlewares/
│   ├── error_handler_middleware   # Centralised exception handling
│   ├── rate_limit_middleware      # IP-based rate limiting
│   └── validation_middleware      # Pydantic DTO validation as FastAPI dependency
├── mappers/
│   ├── response_mappers.py        # Standardised success/error response builders
│   └── models/                    # Pydantic response schemas
├── helpers/
│   ├── rate_limit.py              # Token bucket (Lua) + IP rate limiter on Redis
│   └── logger.py                  # Loguru structured logging
├── providers/
│   └── classes/
│       ├── redis_cache.py         # Redis client wrapper (generic)
│       └── url_cache.py           # Short URL cache (url:{short_code} hash)
└── url/                           # ◀── Autonomous domain module
    ├── url_controller.py          # FastAPI routers (API + redirect)
    ├── usecases/
    │   ├── url_service.py         # Business logic
    │   └── url_dtos.py            # Pydantic schemas (request/response)
    ├── domain/
    │   ├── url.py                 # SQLAlchemy ORM model
    │   └── utils.py               # nanoid generation, URL validation, expiration calc
    └── repository/
        └── url_repository.py      # Data access (SQLAlchemy queries)
```

**Why this layout?** The module is designed so it could be extracted and translated to another language (Rust, Go, etc.) in one pass, while the Python shared infrastructure stays in place.

### Request flow

Every request passes through a middleware pipeline before reaching the controller:

```
Request
  │
  ├─ Error Handler MDW   → catches all exceptions, returns standardised JSON
  ├─ Rate Limit MDW      → checks token bucket per IP (Lua script, atomic)
  │                         (exempt: /health, /docs, /openapi)
  └─ Controller          → validates DTO, calls service, returns response
```

### Data flow: redirect (hot path)

```
GET /Ab3Xkz7
  │
  ├─ Redis HGETALL url:Ab3Xkz7          → cache hit? → extract long_url
  │                                        (fast path — no DB)
  └─ Cache miss? → PostgreSQL SELECT     → populate Redis (TTL = remaining lifetime)
                                                    │
                                                    └─ HINCRBY url:Ab3Xkz7 clicks 1
                                                    │      (atomic — Redis, not DB)
                                                    ▼
                                              302 → long_url
```

## Data model

```sql
CREATE TABLE urls (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    short_code   VARCHAR(7) UNIQUE NOT NULL,
    long_url     TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at   TIMESTAMPTZ NOT NULL,
    click_count  INTEGER NOT NULL DEFAULT 0
);
```

**Redis key pattern:** `url:{short_code}` — a HASH with fields `long_url`, `created_at`, `expires_at`, `clicks`.

## Key design decisions

### Click counter consistency

**Redis is the primary source for click counts.** Each redirect runs `HINCRBY url:{short_code} clicks 1` — an atomic Redis operation. No DB write on the hot path.

The counter is flushed to PostgreSQL lazily, in two scenarios:

1. **Stats endpoint with cache miss** — when `GET /api/v1/shorten/{code}` misses Redis, it reads from DB, then checks if Redis has a higher click count. If it does, the DB is updated via `UPDATE click_count = N` (idempotent, absolute value).
2. **URL expiration** — when a code expires, the next read would cache-miss and reconcile, persisting the final count.

**Trade-off:** If Redis goes down before the flush, clicks since the last DB write are lost. The maximum loss window is bounded by the Redis TTL (< 30 days in practice).

This is a deliberate **eventual consistency** trade-off — the redirect path stays fast and doesn't touch PostgreSQL for writes at all.

### Rate limiting (IP-based, token bucket)

Every request (except health/docs) goes through `RateLimitMiddleware`, which calls an **atomic Lua script** on Redis:

- **Bucket:** 100 tokens per IP per 1-hour window (fixed window)
- **Granularity:** per IP, not per endpoint or method
- **On limit exceeded:** responds `429 Too Many Requests` with `Retry-After` header
- **Edge case:** requests to expired/invalid short codes also consume tokens — rate limit is by IP, not by resource state
- **Exempt paths:** `/health`, `/docs`, `/redoc`, `/openapi.json`

The Lua script is a lightweight fixed-window counter stored as a HASH in Redis:

```
rate_limit:{ip} → { tokens, window_start }
```

### Short code generation

- **Algorithm:** `nanoid` with a 62-character alphabet (0-9, A-Z, a-z)
- **Length:** 7 characters → 62⁷ ≈ 3.5 trillion combinations
- **Collision handling:** the `short_code` column has a `UNIQUE` constraint; if a collision occurs, the INSERT fails and the caller retries at the application level (not yet implemented — future improvement)
- **No hashing:** nanoid doesn't hash the long URL, avoiding deterministic collisions and making each short code unique even for repeated long URLs (duplicate detection happens via `find_by_long_url`)

### Expiration (passive / lazy deletion)

Short URLs always have an expiration. There is no background job or scheduled cleanup:

1. On every lookup, if `now() > expires_at`, the service returns `404 Not Found`
2. The Redis cache TTL is set to `expires_at - now`, so expired entries auto-evict from cache
3. Expired DB rows can be cleaned up periodically by a cron job (future improvement — not yet implemented)

### Response format

All responses follow a standardised envelope:

```json
{
  "success": true,
  "status": 200,
  "message": "Operation successful",
  "data": { ... },
  "timestamp": "2025-06-30T12:00:00"
}
```

Error responses:

```json
{
  "success": false,
  "status": 429,
  "error_code": "TOO_MANY_REQUESTS",
  "message": "Rate limit exceeded",
  "details": [
    {
      "property": "ip",
      "constraints": "Too many requests from '192.168.1.1'. Retry in 42s.",
      "value": "192.168.1.1"
    }
  ],
  "timestamp": "2025-06-30T12:00:00"
}
```

### Exception handling

Centralised via `error_handler_middleware.py`. All unhandled exceptions are mapped to standardised JSON responses:

| Exception | HTTP Status | `error_code` |
|---|---|---|
| `HTTPException` | *as raised* | `BAD_REQUEST`, `NOT_FOUND`, `TOO_MANY_REQUESTS`, etc. |
| `RequestValidationError` | 422 | `VALIDATION_ERROR` |
| `ValueError` | 404 | `NOT_FOUND` |
| `SQLAlchemyError` | 500 | `DATABASE_ERROR` |
| Unhandled | 500 | `INTERNAL_ERROR` |

## Stack

| Layer | Technology |
|-------|------------|
| Language | Python 3.13+ |
| Framework | FastAPI (async) |
| ORM | SQLAlchemy 2.x (async) with asyncpg |
| Database | PostgreSQL 16+ |
| Cache | Redis 7+ |
| Rate limiting | Redis + Lua (atomic token bucket) |
| Short codes | `nanoid` (7 chars, 62-char alphabet) |
| Logging | Loguru |
| Validation | Pydantic v2 |
| Testing | pytest + pytest-asyncio + pytest-httpx |

## Getting started

### Prerequisites

- Python 3.13+
- PostgreSQL (running)
- Redis (running)

### Setup

```bash
# Clone and enter
cd smoll_url

# Virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r req.txt

# Environment variables (edit as needed)
cp .env.example .env
```

**.env** example:

```env
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/smoll_url
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=
LOG_LEVEL=INFO
```

### Run

```bash
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

The server auto-creates the `urls` table on startup (via `Base.metadata.create_all`).

### Run tests

```bash
pytest -v
```

## Project principles

1. **Simple by design** — three endpoints, one table, zero authentication. Every line must justify its existence.
2. **Portable blocks** — the `url/` module could be extracted and translated to another language without untangling cross-module dependencies.
3. **Shared infrastructure, not duplicated** — modules consume, never replicate.
4. **Resilience by default** — rate limiting, automatic expiration, no `try/except` in handlers, structured logging.
5. **Quality over quantity** — well-modularised, typed, informative errors, standardised responses.

## What Smoll URL is NOT

- ❌ Not Bitly — no analytics dashboards, no user accounts
- ❌ Not a public API — no API keys, plans, or billing
- ❌ Not a framework — it's a bounded architectural experiment
- ❌ Not a file upload backend — legacy image-generation code exists in the repo but is being removed

## License

MIT

---

*"Simple until adding complexity hurts, not the other way around."*
