# Sprint 2 — Helper Logger

## Metadata

- **Estado**: Aprobado
- **Objetivo clave**: Crear helper de logging con loguru + colores pastel para observabilidad sin saturar consola

---

## Archivos que afectan

- `src/helpers/logger.py` (nuevo)
- `src/middlewares/error_handler_middleware.py`
- `src/middlewares/rate_limit_middleware.py` (sprint 1)
- `src/conf/container.py` (opcional, si se requiere inyectar)

---

## Cambios a realizar

### 1. `src/helpers/logger.py` — Helper de logging con loguru

- [ ] Crear módulo `src/helpers/logger.py` con configuración centralizada de loguru:
  - Remover el handler por defecto de loguru
  - Agregar handler a stdout con formato pastel personalizado
  - Esquema de colores pastel por nivel:
    - `DEBUG` → `<magenta>` (pastel purple)
    - `INFO` → `<cyan>` (pastel blue)
    - `SUCCESS` → `<green>` (pastel green)
    - `WARNING` → `<yellow>` (pastel amber)
    - `ERROR` → `<red>` (pastel coral)
  - Formato: `{time:HH:mm:ss} | <level>{level:<8}</level> | {module}:{line} | <level>{message}</level>`
- [ ] Exponer una instancia `log` preconfigurada como importable:
  - `from src.helpers.logger import log`
  - Uso: `log.info("…")`, `log.warning("…")`, `log.error("…")`, `log.exception("…")`
  - Cada llamado incluye automáticamente archivo y línea de origen
- [ ] Agregar handler opcional a archivo `logs/smoll_url.log` con rotación diaria
  - Solo para producción (controlado por variable de entorno `LOG_TO_FILE`)
  - Rotación: `"1 day"`, retención: `"7 days"`
  - Sin colores ANSI en archivo (formato texto plano)

### 2. `src/middlewares/error_handler_middleware.py` — Migrar a loguru

- [ ] Reemplazar `import logging; logger = logging.getLogger(__name__)` por `from src.helpers.logger import log`
  - `logger.warning(...)` → `log.warning(...)`
  - `logger.exception(...)` → `log.exception(...)`

### 3. `src/middlewares/rate_limit_middleware.py` — Integrar logging

- [ ] En deny (429): `log.warning("Rate limit | IP={} | path={}", ip, path)`
- [ ] En cleanup (TTL expirado o primer refill): `log.info("Rate limit window reset | IP={}", ip)`

### 4. `src/helpers/rate_limit.py` — Opcional: logs en IPRateLimiter

- [ ] `IPRateLimiter.check()` usa `log.debug(...)` para trazas internas (desactivado por defecto si LOG_LEVEL=INFO)

---

## Notas

- Es **helper** (no middleware) porque cumple con la estandarización: es reutilizable entre capas (middlewares, services, providers), a diferencia de un middleware que solo vive en la pila HTTP.
- Los colores pastel se eligen para que en consola no compitan visualmente con los logs de uvicorn, sino que complementen la legibilidad.
- loguru captura excepciones automáticamente con `log.exception(...)` sin necesidad de `exc_info=True`.
- Este helper no sustituye el logging de uvicorn — lo complementa. Uvicorn logea el request HTTP (method, path, status), el helper logea eventos de *negocio* (rate limit, 404, expiraciones).
