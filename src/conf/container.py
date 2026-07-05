import os

from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import AsyncEngine

from src.conf.db import engine, AsyncSessionLocal, get_db

# ── url module ────────────────────────────────────────────────────
# Importar el modelo para que SQLAlchemy lo registre en Base.metadata
import src.url.domain.url  # noqa: F401

from src.url.repository.url_repository import UrlRepository
from src.url.usecases.url_service import UrlService

# ── providers ─────────────────────────────────────────────────────
from src.providers.classes.redis_cache import RedisCache
from src.providers.classes.url_cache import UrlCache
from src.providers.interfaces.Iredis_cache import IRedisCache

# ── helpers ───────────────────────────────────────────────────────
from src.helpers.rate_limit import IPRateLimiter

load_dotenv()


class Container:
    """
    Composition Root del sistema.
    TODO lo que se construya aquí es accesible al resto de la app.
    """

    def __init__(self):
        # 🌱 ENV VARS
        self.database_url: str = os.getenv("DATABASE_URL")
        self.redis_host: str = os.getenv("REDIS_HOST", "localhost")
        self.redis_port: int = int(os.getenv("REDIS_PORT", "6379"))
        self.redis_password: str | None = os.getenv("REDIS_PASSWORD")

        if not self.database_url:
            raise RuntimeError("DATABASE_URL no definida")

        # 🧱 Infraestructura
        self.engine: AsyncEngine = engine
        self.session_factory = AsyncSessionLocal
        self.db_session = get_db  # 👈 Para usar con Depends()

        # 📦 Repositories
        self.url_repository = UrlRepository(session_factory=self.session_factory)

        # 📦 Providers
        self.redis_cache: IRedisCache = RedisCache(
            host=self.redis_host,
            port=self.redis_port,
            password=self.redis_password,
        )

        # 📦 Url Cache (Redis hash: url:{short_code})
        self.url_cache = UrlCache(redis_client=self.redis_cache._client)

        # 🛠️ Helpers
        self.ip_rate_limiter = IPRateLimiter(redis=self.redis_cache._client)

        # 🧠 Services
        self.url_service = UrlService(
            url_repository=self.url_repository,
            url_cache=self.url_cache,
        )


# instancia única
container = Container()
