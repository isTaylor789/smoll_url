# Sprint 5 — Stats endpoint

## Metadata

- **Estado**: Implementado
- **Objetivo clave**: Implementar el endpoint `GET /api/v1/shorten/{short_code}` que devuelve los datos del short URL incluyendo el click count en vivo desde Redis

---

## Archivos que afectan

- `src/url/url_controller.py` — modificar (agregar handler GET /api/v1/shorten/{short_code})
- `src/url/usecases/url_service.py` — modificar (agregar método `get_stats`)
- `src/url/usecases/url_dtos.py` — modificar (agregar response DTO para stats)
- `src/url/repository/url_repository.py` — modificar (agregar `update_click_count` para flush)
- `src/providers/classes/url_cache.py` — modificar (agregar `get_click_count`)
- `src/conf/container.py` — sin cambios (UrlCache + UrlService ya inyectados del Sprint 4)
- `src/conf/routes.py` — sin cambios (router ya registrado del Sprint 3 parte 2)

---

## Cambios a realizar

### 1. `src/providers/classes/url_cache.py` — Lectura del contador

- [x] Agregar método `async def get_click_count(self, short_code: str) -> int | None`:
  - `HGET url:{short_code} clicks`
  - Retorna `int` si existe, `None` si el hash no tiene campo `clicks` o no existe

### 2. `src/url/repository/url_repository.py` — Flush del contador

- [x] Agregar método `async def update_click_count(self, short_code: str, click_count: int)`:
  - `UPDATE urls SET click_count = :click_count WHERE short_code = :short_code`
  - Solo se llama cuando hay que persistir el contador de Redis a DB
  - No incrementa, asigna el valor absoluto (idempotente)

### 3. `src/url/usecases/url_dtos.py` — DTO de respuesta para stats

- [x] Agregar `ShortUrlStatsResponse(BaseModel)`:
  - `short_code: str`
  - `long_url: str`
  - `click_count: int`
  - `created_at: datetime`
  - `expires_at: datetime`
  - Config `from_attributes = True`

### 4. `src/url/usecases/url_service.py` — Método get_stats

- [x] Agregar método `async def get_stats(self, short_code: str) -> ShortUrlStatsResponse`:
  - **Paso 1**: Llama a `self._url_cache.get(short_code)`
  - **Cache hit**:
    - Extrae `expires_at`
    - Si `is_expired(expires_at)` → HTTPException 404
    - Extrae `click_count` del dict (vive en Redis)
    - Retorna `ShortUrlStatsResponse` con los datos del cache + click_count
  - **Cache miss**:
    - `self._url_repository.find_by_short_code(short_code)`
    - Si `None` → 404
    - Si expirado → 404
    - Si vigente:
      - Calcula TTL restante y popula Redis (`url_cache.set(...)`)
      - **Reconciliación**: `url_cache.get_click_count(short_code)` — si Redis tenía un valor residual (ej: Redis revivió), lo usa. Si no, usa `click_count` de la DB
      - **Flush**: Si el valor reconciliado es mayor que el de DB, llama `url_repository.update_click_count(short_code, reconciled_count)`
      - Retorna `ShortUrlStatsResponse`

### 5. `src/url/url_controller.py` — Handler de stats

- [x] Agregar handler `GET /api/v1/shorten/{short_code}`:
  - `@router.get("/shorten/{short_code}")`
  - `short_code: str = Path(..., pattern=r"^[0-9a-zA-Z]{7}$")`
  - `await url_service.get_stats(short_code)`
  - Retorna `200 OK` con `ShortUrlStatsResponse`

---

## Heurística 2ⁿ − m + b

| Componente | Valor |
|---|---|
| **2ⁿ** | 2² — cache hit/miss, luego vigente/expirado |
| **−m** | 0 — no hay operaciones redundantes que podar |
| **+b** | Reconciliación de clicks (Redis vs DB) + flush eventual |
| **Resultado** | `2² + b` |

## Notas

**Layer assignment:**

| Cambio | Layer |
|---|---|
| `get_click_count()` en UrlCache | Provider |
| `update_click_count()` en repository | Repository |
| `ShortUrlStatsResponse` DTO | DTO (contrato) |
| `get_stats()` en service | Service |
| `GET /api/v1/shorten/{short_code}` handler | Controller |

**Reconciliación de clicks:** Este endpoint es donde se materializa el lazy persistence del contador (ver ADR 0001). En cache miss, se popula Redis con los datos de DB y se verifica si Redis tiene un contador residual. Si es mayor, se flushea a DB.

**Flush idempotente:** `update_click_count` asigna el valor absoluto (`UPDATE ... SET click_count = :val`), no suma. Así si se llama múltiples veces no hay race conditions.

**Dependencia:** Este sprint requiere Sprint 4 (redirect) completo para tener UrlCache, find_by_short_code, e is_expired disponibles.
