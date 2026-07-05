# Smoll URL — Arquitectura

## Visión general

API acortadora de URLs con arquitectura híbrida: un **módulo de dominio autónomo** (`url/`) autocontenido como bloque portable, montado sobre **infraestructura compartida** (DB, Redis, middlewares, mappers).

El objetivo experimental es validar si esta estructura facilita la migración futura del módulo de dominio a otros lenguajes (Rust, Go, etc.) manteniendo la infraestructura compartida en Python.

## Diagrama de capas

```
Cliente HTTP
    │
    ▼
┌────────────────────────────────────────────────────────────┐
│                    FastAPI App (src/main.py)                │
│                                                            │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐ │
│  │   Middlewares │  │   Mappers    │  │  Rate Limiter    │ │
│  │  • Error H.  │  │  • Response  │  │  (Redis / IP)    │ │
│  │  • Validation │  │    Standard  │  │  Token Bucket    │ │
│  │  • Logger     │  │              │  │                  │ │
│  └──────┬───────┘  └──────────────┘  └────────┬─────────┘ │
│         │                                      │           │
│         ▼                                      ▼           │
│  ┌──────────────────────────────────────────────────────┐  │
│  │             Módulo url/ (bloque autónomo)             │  │
│  │                                                       │  │
│  │  ┌──────────────┐   ┌──────────────┐                 │  │
│  │  │  Controller   │──▶│   Service    │                 │  │
│  │  │  (url_ctrl)   │   │  (url_svc)   │                 │  │
│  │  └──────────────┘   └──────┬───────┘                 │  │
│  │                            │                          │  │
│  │                            ▼                          │  │
│  │  ┌──────────────┐   ┌──────────────┐                 │  │
│  │  │  Repository   │◀──│  Domain/ORM  │                 │  │
│  │  │  (url_repo)   │   │  (Url model) │                 │  │
│  │  └──────┬───────┘   └──────────────┘                 │  │
│  │         │                                             │  │
│  └─────────┼─────────────────────────────────────────────┘  │
│            │                                                │
└────────────┼────────────────────────────────────────────────┘
             │
             ▼
    ┌────────────────┐      ┌────────────────┐
    │   PostgreSQL    │      │     Redis      │
    │  (urls table)   │      │  • Rate limit  │
    │                 │      │  • Cache       │
    └────────────────┘      └────────────────┘
```

## Decisiones arquitectónicas

### Aislamiento del módulo `url/`

El módulo `url/` contiene **todas sus capas internas**:

```
src/url/
├── url_controller.py    # FastAPI router (handlers HTTP)
├── usecases/
│   ├── url_service.py   # Lógica de negocio
│   └── url_dtos.py      # Pydantic schemas (request/response)
├── domain/
│   ├── url.py           # ORM model (SQLAlchemy)
│   └── utils.py         # Utilidades (nanoid, validación URLs)
└── repository/
    └── url_repository.py  # Data access (SQLAlchemy queries)
```

La única dependencia hacia fuera del módulo es la **inyección de dependencias** a través del contenedor (`container.py`) en el arranque. El módulo no importa nada de `src/services`, `src/repositories` ni `src/entities` externos.

### Infraestructura compartida

Lo que NO está dentro del módulo `url/`:

| Componente | Ubicación | Responsabilidad |
|---|---|---|
| DI Container | `src/conf/container.py` | Composition root, wiring de dependencias |
| DB Engine | `src/conf/db.py` | SQLAlchemy async engine, session factory, Base |
| Rate Limiter | `src/helpers/rate_limit.py` | Token bucket por IP sobre Redis |
| Error Handler | `src/middlewares/error_handler_middleware.py` | Manejo centralizado de excepciones |
| Validation MDW | `src/middlewares/validation_middleware.py` | Validación estandarizada de DTOs |
| Logger MDW | `src/middlewares/logger_middleware.py` | Logging de requests/responses |
| Response Mappers | `src/mappers/response_mappers.py` | Formato estándar de respuestas |
| Router Registry | `src/conf/routes.py` | Registro de routers en la app |

### Flujo de datos: creación de short URL

```
POST /api/v1/shorten { "long_url": "...", "ttl_hours": 24 }

 1. Error Handler MDW         → atrapa excepciones
 2. Logger MDW                → log de request
 3. Rate Limiter MDW          → verifica bucket por IP
 4. Validation MDW            → valida DTO (URL formato, ttl en rango)
 5. url_controller.py         → recibe DTO, llama a url_service
 6. url_service.py            → genera nanoid(7), calcula expires_at
 7. url_repository.py         → INSERT en PostgreSQL
 8. Redis cache               → cachea short_code → long_url con TTL
 9. Response                  → 201 Created { short_code, long_url, expires_at }
```

### Flujo de datos: redirección

```
GET /Ab3Xkz7

 1. Logger MDW                → log de request
 2. Rate Limiter MDW          → verifica bucket por IP (tasa más alta o exento)
 3. url_controller.py         → extrae short_code de path
 4. Redis cache?              → lookup: short_code → long_url (cache hit = rápido)
 5. url_repository.py         → si cache miss: SELECT en PostgreSQL
 6. url_repository.py         → UPDATE click_count += 1
 7. Redis cache               → actualiza cache si aplica
 8. Response                  → 302 Redirect → long_url
```

## Stack técnico

| Componente | Tecnología |
|---|---|
| Runtime | Python 3.13+ |
| Framework Web | FastAPI (async) |
| ORM | SQLAlchemy 2.x (async) |
| DB | PostgreSQL 16+ (asyncpg) |
| Cache | Redis 7+ |
| Rate Limiting | Redis + Token Bucket (Lua) |
| Short codes | nanoid (7 chars, 62⁷ combinaciones) |

## Modelo de datos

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

## Endpoints

| Método | Ruta | Descripción | Request | Response |
|---|---|---|---|---|
| POST | `/api/v1/shorten` | Crear short URL | `{ long_url, ttl_hours? }` | `201: { short_code, long_url, expires_at, ... }` |
| GET | `/{short_code}` | Redirigir a URL larga | — | `301: Location → long_url` |
| GET | `/api/v1/shorten/{short_code}` | Stats del short URL | — | `200: { short_code, long_url, click_count, created_at, expires_at }` |

## Expiraciones

La expiración se maneja con **eliminación pasiva** (lazy deletion):

1. Al consultar un short code, si `now() > expires_at`, se responde `404 Not Found` y se elimina (opcional)
2. Opcionalmente, un job periódico (cron/scheduler) limpia URLs expiradas de la DB

También se cachea en Redis con TTL igual a `expires_at - now()` para que la entrada expire de caché al mismo tiempo.
