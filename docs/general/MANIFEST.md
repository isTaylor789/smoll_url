# Smoll URL — Manifiesto

## Propósito

Ser un acortador de URLs mínimo, funcional y bien diseñado que sirva como banco de pruebas para una arquitectura híbrida de módulos autónomos sobre infraestructura compartida.

## Principios

### 1. Simple por diseño
Tres endpoints. Una tabla. Sin cuentas de usuario, sin autenticación, sin analytics complejos. Cada línea de código debe justificar su existencia.

### 2. Bloques portables
El módulo `url/` contiene todas sus capas (controller, service, repository, ORM). No hay archivos del dominio regados por el proyecto. Si algún día se migra a Rust o Go, el módulo se traduce de una sola pasada.

### 3. Infraestructura compartida, no duplicada
Middlewares, mappers, rate limiter y configuración viven fuera del módulo. El módulo los consume, no los replica.

### 4. Resiliencia por omisión
- Rate limiting por IP (token bucket, 100 req/hora)
- Expiración automática de todos los short URLs
- Manejo centralizado de errores (sin try/except en los handlers)
- Logging estructurado de todas las requests

### 5. Calidad sobre cantidad
Preferimos un código bien modularizado, tipado, con errores informativos y respuestas estandarizadas, antes que docenas de features a medias.

## Lo que NO es Smoll URL

- ❌ No es Bitly — no hay analytics, dashboards ni cuentas de usuario
- ❌ No es un API pública — no hay API keys, planes ni facturación
- ❌ No es un sistema de generación de imágenes (el código legacy se eliminará)
- ❌ No es un framework — es un experimento arquitectónico con alcance acotado

## Stack

| Capa | Elección |
|---|---|
| Lenguaje | Python 3.13+ |
| Framework | FastAPI (async) |
| Base de datos | PostgreSQL (async via asyncpg) |
| Cache | Redis |
| Rate limiting | Token bucket en Redis (Lua script atómico) |
| Short codes | nanoid 7 caracteres |

## Roadmap inmediato

1. 🧹 Limpieza de código legacy (generación de imágenes)
2. 🏗️ Implementar módulo `url/` con sus 4 capas internas
3. 🔧 Adaptar rate limiter de manager_key → IP
4. 📝 Agregar middleware de logging
5. 🧪 Probar flujo completo: crear → redirigir → stats → expirar

---

*"Simple hasta que añadir complejidad duela, no al revés."*
