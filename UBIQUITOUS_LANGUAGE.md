# Ubiquitous Language

## Core domain — URL shortening

| Term | Definition | Aliases to avoid |
|---|---|---|
| **Long URL** | La dirección web original que se desea acortar | Original URL, target URL, full URL |
| **Short URL** | La URL acortada compuesta por un dominio base más un código corto | Short link, tiny URL, shortened link |
| **Short code** | Identificador alfanumérico de 7 caracteres generado con nanoid que hace única a cada Short URL | Slug, hash, token, key |
| **Shortening** | Acción de crear un Short URL a partir de un Long URL | Acortamiento, minificación |
| **Redirect** | Respuesta HTTP 302 (Found) que envía al cliente hacia el Long URL. Se usa 302 en vez de 301 porque el Short URL es temporal (tiene Expiration) y necesitamos click tracking preciso | Redirección, forward |
| **Click count** | Contador incremental de Redirects exitosos por cada Short URL | Visitas, hits, views |

## Time & lifecycle

| Term | Definition | Aliases to avoid |
|---|---|---|
| **Expiration** | Fecha y hora en que un Short URL deja de ser funcional y responde 404 | Expiry, caducidad, vencimiento |
| **TTL** | Tiempo de vida del Short URL desde su creación (mínimo 1 hora, máximo 30 días). Por defecto 30 días | Time-to-live, duración |

## Infrastructure & controls

| Term | Definition | Aliases to avoid |
|---|---|---|
| **Rate limit** | Control de admisión que permite máximo 100 requests por hora por dirección IP usando token bucket sobre Redis | Throttle, límite de velocidad |
| **Token bucket** | Algoritmo de rate limiting sobre Redis que mantiene un saldo de fichas que se regeneran con el tiempo | Bucket, token bucket algorithm |

## Arquitectura

| Term | Definition | Aliases to avoid |
|---|---|---|
| **Módulo autónomo** | Bloque autocontenido (`src/url/`) que contiene controller, service, repository y ORM en una sola jerarquía, sin capas regadas por el proyecto | Módulo portable, bounded context, módulo aislado |
| **Infraestructura compartida** | Componentes globales (middlewares, mappers, rate limiter, conf) que el módulo autónomo consume sin duplicar | Shared kernel, common infra |

## Relationships

- Un **Shortening** produce exactamente una **Short URL**
- Una **Short URL** contiene exactamente un **Short code**
- Una **Short URL** tiene una **Expiration** (siempre)
- Una **Short URL** tiene un **Click count** que se incrementa en cada **Redirect**
- Un **Redirect** consulta un **Short code** y responde con un **Long URL**
- El **Rate limit** se aplica por **IP** a todas las operaciones

## Example dialogue

> **Dev:** "Cuando alguien visita una **Short URL**, ¿siempre hacemos el **Redirect** aunque el **Short code** haya expirado?"

> **Domain expert:** "No — si la **Expiration** ya pasó, respondemos 404. El **Redirect** 301 solo ocurre si el **Short code** está vigente."

> **Dev:** "Entonces, ¿el **Click count** se incrementa incluso si el **Short code** está expirado?"

> **Domain expert:** "Tampoco. Si expiró, no hay **Redirect**, no hay click. El contador solo sube cuando efectivamente redirigimos."

> **Dev:** "¿Y el **Rate limit** por IP cuenta también los intentos a códigos expirados?"

> **Domain expert:** "Sí — el **rate limit** es por IP, no por estado del **Short code**. Si alguien nos escanea con 100 requests en un minuto, se le cierra el bucket aunque todos los códigos estén expirados."

## Flagged ambiguities

- **"Stats"** se usó inicialmente para referirse a analytics detallados (IP, user-agent, referer), pero se resolvió a **Click count** — un contador simple en la misma tabla. El término "stats" queda descartado por ambiguo; usar siempre **Click count**.
- **"Hash"** se mencionó como posible generador de short codes, pero se descartó en favor de **nanoid**. "Hash" es confuso porque sugiere determinismo (misma entrada → mismo código), que no es el comportamiento deseado.
- **"Slug"** y **"token"** son términos comunes en otros contextos para identificadores cortos, pero aquí el término canónico es **Short code**.
