# ADR 0001 — Click counter: Redis como fuente primaria, PostgreSQL como persistencia eventual

**Status:** Accepted

El endpoint de redirect (`GET /{short_code}`) incrementa un contador de clicks cada vez que se resuelve un short code. Si ese incremento se hiciera contra PostgreSQL (UPDATE click_count), cada redirect generaría una escritura en DB — WAL churn, autovacuum pressure, y row contention en URLs populares.

**Decisión:** El click counter vive en Redis como fuente primaria (HINCRBY en el hash `url:{short_code}`). El flush a PostgreSQL es lazy — ocurre cuando la URL expira o cuando se pide stats con cache miss. No hay write-through ni sincronía fuerte entre Redis y DB para el contador.

## Consideradas

| Opción | Qué implica | Por qué se descartó |
|---|---|---|
| UPDATE directo en DB por redirect | Una escritura por visita, consistencia fuerte | Cuello de botella en DB, no escala para URLs populares |
| Redis como primary + write-through síncrono | Cada HINCRBY → encola UPDATE a DB | Complejidad innecesaria para un experimento sin requisitos de durabilidad fuerte |
| Batch periódico (cada N min / N clicks) | Cron que barre Redis y persigue a DB | Más infraestructura (cron, scheduler), no necesaria para el volumen esperado |
| **Elegida: Lazy persistence** | Flush cuando expira o cache miss en stats | Simple, zero infraestructura extra, pérdida máxima acotada por TTL |

## Consecuencias

1. **Redirect rápido** — solo Redis, sin DB en el hot path.
2. **Consistencia eventual** — si Redis se cae antes del flush, se pierden los clicks desde el último flush. La pérdida máxima está acotada por el TTL del hash Redis (que es `expires_at - now`).
3. **Sin infraestructura extra** — no hay cron jobs, workers, ni colas. El flush se hace en el momento natural (expiración de la URL o consulta de stats).
4. **El hash Redis `url:{short_code}` unifica cache y contador** — un solo viaje a Redis sirve tanto para el redirect como para el contador.

## Referencias

- [Click counter architecture](/home/maverick/.claude/projects/-home-maverick-dev-sys-design-short-url-smoll-url/memory/click-counter-architecture.md)
- [Sprint 4 — Redirect endpoint](/home/maverick/dev/sys_design/short_url/smoll_url/docs/sprints/sprint_4_redirect_endpoint.md)
