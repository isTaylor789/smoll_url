# Smoll URL — Contexto del dominio

## Glosario

### URL larga (long URL)
La dirección web original que se desea acortar. Es el input del sistema.

### Código corto (short code)
Identificador alfanumérico de 7 caracteres generado con nanoid. Es la parte variable del short URL. Ejemplo: `https://smol.lu/Ab3Xkz7`

### Short URL
La URL acortada compuesta por el dominio base más el código corto.

### Acortamiento (shortening)
Acción de crear un short URL a partir de una URL larga. Cada acortamiento genera un nuevo código corto y un registro en la base de datos.

### Redirección (redirect)
Cuando un usuario visita un short URL, el sistema responde con un HTTP 302 (Found) hacia la URL larga original. Se usa 302 en lugar de 301 para permitir click tracking preciso y respetar la naturaleza temporal del short URL (tiene expiración).

### Expiración (expiration)
Todo short URL tiene una fecha de expiración calculada al crearse. Por defecto expira en 30 días; mínimo 1 hora, máximo 30 días. Al expirar, el short URL deja de redirigir.

### Click count
Contador incremental de redirecciones exitosas por cada short URL.

### Rate limiting
Control de admisión por IP usando token bucket sobre Redis. Límite: 100 requests por hora por IP.

## Arquitectura

### Módulo autónomo (url/)
El módulo `url/` se comporta como un bloque portable: contiene su propio controller, service, repository y ORM model dentro de su jerarquía. No extiende sus capas fuera del módulo. Sus dependencias externas (DB, Redis) se inyectan vía el contenedor global.

### Infraestructura compartida
- `src/conf/container.py` — composition root (DI container)
- `src/conf/db.py` — engine PostgreSQL async
- `src/helpers/rate_limit.py` — token bucket con Redis
- `src/middlewares/` — error handler, validation, logger
- `src/mappers/` — formatos de respuesta estandarizados

### Rutas
- `POST /api/v1/shorten` — crear short URL
- `GET /{short_code}` — resolver short code y redirigir (HTTP 302)
- `GET /api/v1/shorten/{short_code}` — obtener stats del short URL
