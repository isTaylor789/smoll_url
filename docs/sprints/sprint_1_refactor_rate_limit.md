# Sprint 1 — Refactor Rate Limit

## Metadata

- **Estado**: Implementado
- **Objetivo clave**: Migrar rate limiting de manager_key → IP-based, con fixed window de 1 hora, 100 req/h/IP, limpieza automática por inactividad

---

## Archivos que afectan

- `src/helpers/rate_limit.py`
- `src/middlewares/rate_limit_middleware.py` (nuevo)
- `src/conf/container.py`
- `src/main.py`

---

## Cambios a realizar

### 1. `src/helpers/rate_limit.py` — Nueva clase `IPRateLimiter`

- [x] Crear clase `IPRateLimiter` que gestione un fixed window por IP usando Redis HASH
  - Estructura en Redis: `rate_limit:<ip>` con campos:
    - `tokens` (entero, 0–100)
    - `window_start` (timestamp Unix de la primera request en la ventana)
  - TTL de 30 min en la key para limpieza automática por inactividad
- [x] Implementar método `check(ip: str) -> dict` con la lógica:
  - **Key no existe** → crear HASH con `tokens=99`, `window_start=now` y TTL=30 min. Retorna éxito.
  - **Key existe y ventana vigente** (`now - window_start < 1h`):
    - Si `tokens <= 0` → retorna denegado (429). El peticionario debe esperar a que venza la ventana.
    - Si `tokens > 0` → decrementa `tokens` y refresca TTL a 30 min. Retorna éxito.
  - **Key existe pero ventana expiró** (`now - window_start >= 1h`):
    - Refill completo: asigna `tokens=99`, actualiza `window_start=now`, refresca TTL. Retorna éxito.
- [x] Mantener intactos todos los métodos actuales de `RateLimiter` (legacy de image generation)

### 2. `src/middlewares/rate_limit_middleware.py` — Nuevo middleware

- [x] Crear `RateLimitMiddleware` de FastAPI:
  - Extrae IP del cliente de `request.client.host`
  - Llama a `IPRateLimiter.check(ip)` en cada request
  - Si denegado: responde `429 Too Many Requests` con headers:
    - `Retry-After: <segundos hasta fin de ventana>`
    - `X-RateLimit-Remaining: 0`
  - Si exitoso: opcionalmente añade header `X-RateLimit-Remaining: <tokens restantes>`
  - No interfiere con endpoints internos ni docs (`/docs`, `/openapi.json`, `/health`, `/redoc`)

### 3. `src/conf/container.py` — Registro en DI

- [x] Instanciar `IPRateLimiter` con la misma conexión Redis
- [x] Exponer como dependencia para el middleware

### 4. `src/main.py` — Montar middleware

- [x] Agregar `RateLimitMiddleware` a la app
  - En la implementación actual se monta después de `CORSMiddleware`, porque el logger middleware del roadmap aún no existe.

---

## Notas

- Es **middleware** (no decorador) porque blinda los 3 endpoints por igual y se mantiene la separación de responsabilidades: controller llama a service, service orquesta, el rate limit vive en la capa de infraestructura.
- El TTL de 30 min en Redis implementa la limpieza por inactividad: si después de que se regeneran las 100 fichas pasan 30 min sin requests, Redis elimina la key automáticamente.
- No hay write-through a cache en el redirect por decisión arquitectónica (heurística 2² - 1 + b). El cache se popula solo en creación (POST /shorten).
- Los endpoints exentos del rate limit (por ahora `/docs`, `/openapi.json`, `/health`) se definen en el middleware.
- Los métodos actuales de `RateLimiter` (manager_key + model cost) se mantienen sin cambios para no romper código legacy mientras no se elimine.
