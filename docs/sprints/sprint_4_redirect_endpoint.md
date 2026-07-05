# Sprint 4 — Redirect endpoint

## Metadata

- **Estado**: Implementado
- **Objetivo clave**: Implementar el endpoint `GET /{short_code}` que resuelve el short code, incrementa el click counter en Redis y redirige con 302 Found

---

## Archivos que afectan

- `src/url/usecases/url_service.py` — modificar (agregar método `resolve`)
- `src/url/url_controller.py` — modificar (agregar handler GET /{short_code})
- `src/url/repository/url_repository.py` — modificar (agregar `find_by_short_code`)
- `src/url/domain/utils.py` — modificar (agregar `is_expired`)
- `src/providers/classes/url_cache.py` — nuevo (Redis cache + click counter para urls)
- `src/conf/container.py` — modificar (instanciar UrlCache, inyectar en UrlService)
- `src/conf/db.py` — sin cambios
- `src/helpers/rate_limit.py` — sin cambios

---

## Cambios a realizar

### 1. `src/url/domain/utils.py` — Utilidad de expiración

- [x] Agregar función `is_expired(expires_at: datetime) -> bool`:
  - Compara `expires_at` contra `datetime.now(timezone.utc)`
  - Retorna `True` si la fecha ya pasó
  - Una línea, pura, sin dependencias externas
  - Capa: **Utils** — función específica para el dominio

### 2. `src/url/repository/url_repository.py` — Consulta por short code

- [x] Agregar método `async find_by_short_code(short_code: str) -> Url | None`:
  - `SELECT * FROM urls WHERE short_code = :short_code`
  - Usa `session.execute()` con `text()` o SQLAlchemy select
  - Retorna el objeto `Url` o `None`
  - Sin lógica de negocio, sin tocar Redis, sin incrementar clicks
  - Capa: **Repository** — solo DB

### 3. `src/providers/classes/url_cache.py` — Cache Redis para urls (nuevo)

- [x] Crear clase `UrlCache`:
  - `__init__(self, redis_client: Redis)` — recibe el cliente Redis del contenedor
  - `async def get(self, short_code: str) -> dict | None`:
    - `HGETALL url:{short_code}`
    - Si vacío → retorna `None`
    - Si datos → retorna dict con `{ long_url, created_at, expires_at, clicks? }`
  - `async def set(self, short_code: str, data: dict, ttl: int)`:
    - `HMSET url:{short_code}` con los campos del dict
    - `EXPIRE url:{short_code} {ttl}`
  - `async def increment_clicks(self, short_code: str) -> int`:
    - `HINCRBY url:{short_code} clicks 1`
    - Retorna el nuevo valor del contador
  - `async def delete(self, short_code: str)`:
    - `DEL url:{short_code}`
  - Capa: **Provider** — solo Redis, no llama a repository ni service

### 4. `src/url/usecases/url_service.py` — Método resolve

- [x] Agregar método `async def resolve(self, short_code: str) -> str`:
  - **Paso 1**: Llama a `self._url_cache.get(short_code)`
  - **Cache hit**:
    - Extrae `expires_at` del dict
    - Si `is_expired(expires_at)` → levanta HTTPException 404
    - Si vigente → `self._url_cache.increment_clicks(short_code)` → retorna `long_url`
  - **Cache miss**:
    - Llama a `self._url_repository.find_by_short_code(short_code)`
    - Si `None` → HTTPException 404
    - Si expirado (`is_expired`) → HTTPException 404
    - Si vigente:
      - Calcula TTL restante: `expires_at - now`
      - `self._url_cache.set(short_code, {...}, ttl)` — popula Redis
      - `self._url_cache.increment_clicks(short_code)`
      - Retorna `long_url`
  - La inyección: recibe `UrlRepository` + `UrlCache` en el constructor (nuevo parámetro)
  - Capa: **Service** — orquesta cache y repository, no toca controller ni HTTP

### 5. `src/url/url_controller.py` — Handler del redirect

- [x] Agregar handler `GET /{short_code}`:
  - `@router.get("/{short_code}")`
  - Parámetro `short_code: str = Path(..., pattern=r"^[0-9a-zA-Z]{7}$")` — validación de formato en ruta
  - Llama a `url_service.resolve(short_code)`
  - Retorna `RedirectResponse(url=long_url, status_code=302)`
  - Sin DTO (no hay body, el path param se valida directo)
  - Capa: **Controller** — recibe request, valida, llama service, retorna HTTP

### 6. `src/conf/container.py` — Wiring del UrlCache + inyección en UrlService

- [x] Importar `UrlCache` desde `src.providers.classes.url_cache`
- [x] En `Container.__init__`, agregar propiedad `self.url_cache: UrlCache`:
  - Instanciar con `redis_client=self.redis_cache._client`
  - (Reusa el mismo cliente Redis del legacy, no duplica conexión)
- [x] Modificar `self.url_service` para que reciba `url_cache=self.url_cache` además de `url_repository`:
  - `UrlService(url_repository=self.url_repository, url_cache=self.url_cache)`

---

## Heurística 2ⁿ − m + b

| Componente | Valor |
|---|---|
| **2ⁿ** | 2² — cache hit/miss, luego vigente/expirado |
| **−m** | 1 — No write-through a cache en redirect (solo HINCRBY). Cache se popula en creación + cache miss |
| **+b** | Verificación de expiración + incremento de click counter |
| **Resultado** | `2² − 1 + b` |

## Notas

**Layer assignment:**

| Cambio | Layer |
|---|---|
| `is_expired()` en utils | Utils (dominio) |
| `find_by_short_code()` en repository | Repository |
| `UrlCache` clase completa | Provider |
| `resolve()` en service | Service |
| `GET /{short_code}` handler | Controller |
| Wiring UrlCache + inyectar en UrlService | Composition Root |

**Dependencia entre capas:**
- Controller → Service → Cache + Repository (service decide orden)
- Cache nunca llama a Repository, Repository nunca llama a Cache
- Provider (UrlCache) solo Redis, Repository solo DB

**Click counter:** El contador vive en Redis (HINCRBY). Se persigue a DB de forma lazy (cuando expira o en cache miss de stats). Ver `click-counter-architecture` en memoria.

**Dependencia:** Este sprint requiere que Sprint 3 (Parte 2) haya alambrado el módulo `url/` en el contenedor, para que UrlRepository esté disponible.
