# Sprint 3 — First Endpoint Par1

## Metadata

- **Estado**: Aprobado
- **Objetivo clave**: Crear ORM model, DTOs, repository, service y controller del endpoint `POST /api/v1/shorten` — guardar en DB sin Redis aún

---

## Archivos que afectan

- `src/url/domain/url.py` — (nuevo) ORM model SQLAlchemy
- `src/url/domain/utils.py` — (nuevo) Utilidades (nanoid, validación URL)
- `src/url/usecases/url_dtos.py` — (nuevo) Pydantic schemas input/output
- `src/url/usecases/url_service.py` — (nuevo) Lógica de negocio
- `src/url/repository/url_repository.py` — (nuevo) Data access
- `src/url/url_controller.py` — (nuevo) FastAPI router y handlers

**Referencias de patrón** (no se modifican, solo consulta):
- `src/controllers/` — estructura de controllers existentes
- `src/repositories/classes/product_repository.py` — patrón repository
- `src/helpers/` — helpers disponibles (rate_limit, pagination)

---

## Cambios a realizar

### 1. `src/url/domain/url.py` — ORM model

- [x] Crear entidad `Url` con SQLAlchemy declarative (`Base` del contenedor global):
  - `id`: UUID, PK, default `gen_random_uuid()`
  - `short_code`: VARCHAR(7), unique, not null
  - `long_url`: TEXT, not null
  - `created_at`: TIMESTAMPTZ, not null, default `now()`
  - `expires_at`: TIMESTAMPTZ, not null
  - `click_count`: Integer, not null, default 0
  - Nombre de tabla: `urls`

### 2. `src/url/domain/utils.py` — Utilidades del módulo

- [x] Función `generate_short_code() -> str`:
  - Usa nanoid con alfabeto `0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz` (62 chars)
  - Longitud: 7 caracteres
- [x] Función `validate_long_url(url: str) -> bool`:
  - Validación básica de formato URL (puede usar `pydantic.AnyHttpUrl` o regex)
- [x] Función `calculate_expires_at(ttl_hours: int | None) -> datetime`:
  - Si `ttl_hours` es None → default 30 días (720h)
  - Si `ttl_hours` es < 1 → raise `ValueError` (mínimo 1 hora)
  - Si `ttl_hours` es > 720 (30 días) → raise `ValueError` (máximo 30 días)
  - Retorna `datetime.utcnow() + timedelta(hours=ttl_hours)`

### 3. `src/url/usecases/url_dtos.py` — Pydantic DTOs

- [x] `CreateShortUrlRequest(BaseModel)`:
  - `long_url: AnyHttpUrl` (validación nativa de Pydantic v2)
  - `ttl_hours: int | None = None` (opcional, default 720h)
  - Validación custom: `ttl_hours` entre 1 y 720 si se provee
- [x] `CreateShortUrlResponse(BaseModel)`:
  - `short_code: str`
  - `long_url: str`
  - `expires_at: datetime`
  - `created_at: datetime`
- [x] Config de los modelos con `from_attributes = True` para compatibilidad con ORM

### 4. `src/url/repository/url_repository.py` — Repository

- [x] Clase `UrlRepository`:
  - `__init__(self, session_factory)` — recibe la factory de sesiones async
  - Método `async def create(self, long_url: str, short_code: str, expires_at: datetime) -> Url`:
    - Crea instancia de `Url(long_url=..., short_code=..., expires_at=...)`
    - `session.add()`, `await session.commit()`, `await session.refresh()`
    - Retorna el objeto `Url` persistido

### 5. `src/url/usecases/url_service.py` — Service

- [x] Clase `UrlService`:
  - `__init__(self, url_repository: UrlRepository)` — solo recibe el repository
  - Método `async def create_short_url(self, request: CreateShortUrlRequest) -> CreateShortUrlResponse`:
    - Valida `long_url` con `validate_long_url()` (capa extra sobre la validación del DTO)
    - Genera `short_code` con `generate_short_code()`
    - Calcula `expires_at` con `calculate_expires_at(request.ttl_hours)`
    - Llama a `self._url_repository.create(long_url, short_code, expires_at)`
    - Retorna `CreateShortUrlResponse` construido desde la entidad retornada

### 6. `src/url/url_controller.py` — Controller

- [x] Crear router `router = APIRouter(prefix="/api/v1", tags=["URL Shortener"])`
- [x] Endpoint `POST /shorten`:
  - Recibe `CreateShortUrlRequest` del body
  - Recibe IP del request (para rate limit, se pasa a service o se maneja en middleware)
  - Llama a `url_service.create_short_url(request)`
  - Retorna `201 Created` con `CreateShortUrlResponse`
- [x] Exportar `router` para registro en `src/conf/routes.py`

---

## Notas

**Heurística 2ⁿ − m + b — POST /api/v1/shorten:**
| Componente | Valor |
|---|---|
| **2ⁿ** | 2¹ — una decisión: guardar en DB (éxito o error) |
| **−m** | 0 — sin operaciones redundantes (aún no hay Redis) |
| **+b** | Generación de nanoid, cálculo de expires_at, validación de long_url + ttl |
| **Resultado** | `2¹ − 0 + b` — flujo lineal, toda la complejidad está en la validación de negocio (b) |

**Asignación de capas:**
- `domain/` → capa de dominio (ORM + utils)
- `repository/` → solo DB (no toca Redis)
- `usecases/` → service orquesta + DTOs definen contrato
- `url_controller.py` → controller llama a service

**Dependencias:**
- El ORM model (`url.py`) necesita `Base` del contenedor global (`src/conf/db.py`)
- El repository necesita `session_factory` inyectada
- El controller necesita `UrlService` inyectado
- (Esto se alambrará en un sprint posterior cuando se configure el contenedor)
