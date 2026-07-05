# Endpoints — Smoll URL

API REST de acortamiento de URLs. Tres endpoints, una tabla, sin cuentas de usuario.

**Stack:** FastAPI async · PostgreSQL (asyncpg) · Redis · SQLAlchemy 2.x  
**Short code:** nanoid(7) con alfabeto de 62 caracteres (`0-9A-Za-z`)  
**TTL por defecto:** 720 horas (30 días)

---

## 1. `POST /api/v1/shorten` — Crear short URL

Crea un short code a partir de una URL larga.

### Request

```json
{
  "long_url": "https://ejemplo.com/ruta/muy/larga/que/no/quieres/compartir",
  "ttl_hours": 720
}
```

| Campo      | Tipo    | Obligatorio | Default | Descripción                        |
|------------|---------|-------------|---------|------------------------------------|
| `long_url` | string  | ✅          | —       | URL válida (http/https)            |
| `ttl_hours`| integer | ❌          | `720`   | Horas de vida (1–720, 30d máximo)  |

### Response — `201 Created`

```json
{
  "status": "success",
  "message": "Short URL created successfully",
  "data": {
    "short_code": "aB3xK9m",
    "long_url": "https://ejemplo.com/ruta/muy/larga/que/no/quieres/compartir",
    "created_at": "2026-06-29T12:00:00+00:00",
    "expires_at": "2026-07-29T12:00:00+00:00"
  }
}
```

### Errors

| Código | Condición                          |
|--------|------------------------------------|
| 422    | URL inválida o TTL fuera de rango  |

### Ejemplo con curl

```bash
curl -s -X POST http://localhost:8000/api/v1/shorten \
  -H "Content-Type: application/json" \
  -d '{"long_url": "https://ejemplo.com/ruta/muy/larga/que/no/quieres/compartir", "ttl_hours": 720}' | jq .
```

```json
{
  "status": "success",
  "message": "Short URL created successfully",
  "data": {
    "short_code": "aB3xK9m",
    "long_url": "https://ejemplo.com/ruta/muy/larga/que/no/quieres/compartir",
    "created_at": "2026-06-29T12:00:00+00:00",
    "expires_at": "2026-07-29T12:00:00+00:00"
  }
}
```

### Flujo interno

1. Validación defensiva de la URL con `AnyHttpUrl` (Pydantic v2) + `validate_long_url()` por si el DTO se saltó algo.
2. Generación de short code con `nanoid(7)` — 62⁷ combinaciones (~3.5 billones).
3. Cálculo de `expires_at` con el TTL proporcionado (o default 720h).
4. Persistencia en PostgreSQL (`urls` table).
5. Retorno del DTO mapeado desde la entidad.

### Capas que atraviesa

```
Cliente HTTP
  → url_controller.create_short_url()    # Router FastAPI
    → url_service.create_short_url()     # Lógica de negocio
      → url_repository.create()          # SQLAlchemy INSERT
        → PostgreSQL
      → domain.utils.generate_short_code()
      → domain.utils.calculate_expires_at()
    → response_mapper.to_created_response()
```

---

## 2. `GET /{short_code}` — Redirigir a URL larga

Resuelve un short code y redirige con **HTTP 302 Found**.

### Parámetros

| Parámetro    | Tipo   | Validación                    | Descripción               |
|-------------|--------|-------------------------------|---------------------------|
| `short_code` | string | `^[0-9a-zA-Z]{7}$` (7 chars) | Código corto a resolver   |

### Response — `302 Found`

```
Location: https://ejemplo.com/ruta/muy/larga/que/no/quieres/compartir
```

El navegador/cliente sigue la redirección automáticamente.

### Errors

| Código | Condición                                         |
|--------|---------------------------------------------------|
| 404    | Short code no existe o ha expirado                |

### Flujo interno

1. **Cache-aside**: busca en Redis (`url:{short_code}`).
2. **Cache hit**: verifica expiración, incrementa clicks con `HINCRBY`, retorna `long_url`.
3. **Cache miss**: busca en PostgreSQL con `find_by_short_code()`.
   - No existe → `404`.
   - Expirado → `404`.
4. **Popula Redis**: guarda el registro en Redis con TTL dinámico (`expires_at - now`).
5. **Incrementa clicks**: `HINCRBY url:{short_code} clicks 1` en Redis.
6. Retorna `long_url` para construir el `RedirectResponse(302)`.

### Ejemplo con curl

```bash
curl -s -o /dev/null -w "%{redirect_url}" http://localhost:8000/aB3xK9m
```

```
https://ejemplo.com/ruta/muy/larga/que/no/quieres/compartir
```

### Click counter

El contador se incrementa **exclusivamente en Redis** en el hot path.  
La persistencia a DB es **lazy** (solo cuando se piden stats con cache miss o al expirar).

### Capas que atraviesa

```
Cliente HTTP
  → url_controller.redirect_to_long_url()     # Router FastAPI
    → url_service.resolve(short_code)          # Lógica de negocio
      → url_cache.get(short_code)              # Redis GET hash
        → [cache hit] url_cache.increment_clicks()  # HINCRBY
      → [cache miss] url_repository.find_by_short_code()  # SELECT
        → PostgreSQL
      → url_cache.set(short_code, data, ttl)   # Redis SET hash
      → url_cache.increment_clicks()            # HINCRBY
    → RedirectResponse(url=long_url, status_code=302)
```

---

## 3. `GET /api/v1/shorten/{short_code}` — Estadísticas

Obtiene los datos del short URL con el contador de clicks en vivo desde Redis.

### Parámetros

| Parámetro    | Tipo   | Validación                    | Descripción                    |
|-------------|--------|-------------------------------|--------------------------------|
| `short_code` | string | `^[0-9a-zA-Z]{7}$` (7 chars) | Código corto a consultar       |

### Response — `200 OK`

```json
{
  "short_code": "aB3xK9m",
  "long_url": "https://ejemplo.com/ruta/muy/larga",
  "click_count": 42,
  "created_at": "2026-06-29T12:00:00+00:00",
  "expires_at": "2026-07-29T12:00:00+00:00"
}
```

### Errors

| Código | Condición                                         |
|--------|---------------------------------------------------|
| 404    | Short code no existe o ha expirado                |

### Ejemplo con curl

```bash
curl -s http://localhost:8000/api/v1/shorten/aB3xK9m | jq .
```

```json
{
  "short_code": "aB3xK9m",
  "long_url": "https://ejemplo.com/ruta/muy/larga/que/no/quieres/compartir",
  "click_count": 42,
  "created_at": "2026-06-29T12:00:00+00:00",
  "expires_at": "2026-07-29T12:00:00+00:00"
}
```

### Flujo interno

1. **Cache-aside**: busca en Redis.
2. **Cache hit**: retorna stats con `click_count` en vivo desde Redis.
3. **Cache miss**: busca en PostgreSQL.
   - No existe → `404`.
   - Expirado → `404`.
4. **Puebla Redis** con los datos de DB y TTL dinámico.
5. **Reconciliación de clicks**: si Redis tiene un contador residual mayor que el de DB, flushea el valor reconciliado a DB via `UPDATE ... SET click_count = :value`.
6. Retorna `ShortUrlStatsResponse`.

### Capas que atraviesa

```
Cliente HTTP
  → url_controller.get_short_url_stats(short_code)     # Router FastAPI
    → url_service.get_stats(short_code)                 # Lógica de negocio
      → url_cache.get(short_code)                        # Redis GET hash
        → [cache hit] retorna stats inmediato
      → [cache miss] url_repository.find_by_short_code() # SELECT
        → PostgreSQL
      → url_cache.set(short_code, data, ttl)             # Redis SET hash
      → url_cache.get_click_count(short_code)             # Redis HGET clicks
      → [si redis > db] url_repository.update_click_count()  # UPDATE
        → PostgreSQL
      → ShortUrlStatsResponse(...)
```

---

## Mapa de routers

| Router            | Prefix       | Tags            | Endpoints                           |
|-------------------|-------------|-----------------|-------------------------------------|
| `url_controller`  | `/api/v1`   | URL Shortener   | `POST /shorten`, `GET /shorten/{sc}` |
| `redirect_router` | `/`         | Redirect        | `GET /{short_code}`                  |

El `redirect_router` está registrado **sin prefix** en `main.py` para que `/{short_code}` sea la raíz y no haya conflicto con `POST /api/v1/shorten`.

---

## Validaciones

### Formato de short code

```python
pattern=r"^[0-9a-zA-Z]{7}$"
```

Exactamente 7 caracteres alfanuméricos. Definido en el `Path()` del controlador.

### URL larga

- `AnyHttpUrl` de Pydantic v2 valida formato http/https en el DTO.
- `validate_long_url()` en `domain/utils.py` es una capa defensiva extra.

### TTL

- Rango: 1–720 horas.
- Validado por `@field_validator("ttl_hours")` en `CreateShortUrlRequest`.
- Validado nuevamente en `calculate_expires_at()` en la capa de dominio.
