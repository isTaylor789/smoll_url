# Sprint 3 (Parte 2) — Wiring del módulo `url/` en DI y rutas

## Metadata

- **Estado**: Implementado
- **Objetivo clave**: Conectar el módulo `url/` al contenedor de dependencias y registrar su router en la aplicación para que los endpoints sean accesibles

---

## Archivos que afectan

- `src/conf/container.py` — modificar (agregar imports + instancias del módulo url)
- `src/conf/routes.py` — modificar (registrar url_controller.router)

---

## Cambios a realizar

### 1. `src/conf/container.py` — Alambrar dependencias del módulo url

- [x] Importar `UrlRepository` desde `src.url.repository.url_repository`
- [x] Importar `UrlService` desde `src.url.usecases.url_service`
- [ ] En `Container.__init__`, agregar propiedad `self.url_repository: UrlRepository`:
  - Instanciar con `session_factory=self.session_factory`
  - (El `UrlRepository` vive dentro del módulo url y solo recibe la factory de sesiones — misma inyección que `ProductRepository`)
- [x] En `Container.__init__`, agregar propiedad `self.url_service: UrlService`:
  - Instanciar con `url_repository=self.url_repository`
  - (El `UrlService` es la capa de negocio del módulo, recibe el repository inyectado)
- [ ] NO agregar el controller al container — los FastAPI routers se registran directamente en routes.py, no pasan por DI

### 2. `src/conf/routes.py` — Registrar el router del módulo url

- [x] Importar `router as url_router` desde `src.url.url_controller`
- [x] En `register_routers()`, agregar `app.include_router(url_router)`
- [x] Mantener el registro del `generation_router` existente (legacy) — no se elimina en este sprint

---

## Notas

**Heurística:** No aplica — este sprint no introduce ni modifica endpoints. Es puramente infraestructura (wiring de DI + registro de rutas).

**Dependencia:** Este sprint requiere que Sprint 3 (Parte 1) haya definido los archivos del módulo `url/`. Si los archivos están vacíos, el import fallará. Idealmente la parte 1 ya pobló los módulos con el código necesario.

**Layer assignment:**

| Cambio | Layer |
|---|---|
| Importar UrlRepository + UrlService en container | Composition Root (infraestructura) |
| Instanciar UrlRepository + UrlService | Composition Root (infraestructura) |
| Registrar url_router en app | Routing (infraestructura) |

**¿Y Redis?** El módulo url no usa Redis en este sprint. El cache y el contador de clicks (click_counter_architecture.md) se integran en un sprint posterior. Por ahora solo DB.

**Container legacy:** El `container.py` mantiene todo el código de image generation (SeaweedFS, GenerationService, ProductRepository). En este sprint no se toca — la deuda es consciente y se pagará cuando se limpie el legacy.
