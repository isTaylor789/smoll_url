from datetime import datetime, timezone

from fastapi import HTTPException

from src.providers.classes.url_cache import UrlCache
from src.url.domain.utils import (
    calculate_expires_at,
    generate_short_code,
    is_expired,
    validate_long_url,
)
from src.url.domain.url import Url
from src.url.repository.url_repository import UrlRepository
from src.url.usecases.url_dtos import (
    CreateShortUrlRequest,
    CreateShortUrlResponse,
    ShortUrlStatsResponse,
)


class UrlService:
    """Lógica de negocio para el acortamiento y resolución de URLs.

    Orquesta validación, generación de short code, resolución,
    cacheo en Redis y persistencia en DB.
    """

    def __init__(self, url_repository: UrlRepository, url_cache: UrlCache):
        self._url_repository = url_repository
        self._url_cache = url_cache

    async def create_short_url(
        self,
        request: CreateShortUrlRequest,
    ) -> CreateShortUrlResponse:
        """Crea un nuevo short URL.

        Args:
            request: DTO validado con long_url y ttl_hours opcional.

        Returns:
            DTO de respuesta con los datos del short URL creado.

        Raises:
            ValueError: si la URL no pasa la validación de negocio.
        """
        # 1. Validación extra (capa defensiva sobre la validación del DTO)
        long_url_str = str(request.long_url)
        if not validate_long_url(long_url_str):
            raise ValueError("La URL proporcionada no es válida")

        # 2. Verificar si ya existe un short URL activo para esta long_url
        existing = await self._url_repository.find_by_long_url(long_url_str)
        if existing is not None and not is_expired(existing.expires_at):
            return CreateShortUrlResponse.model_validate(existing)

        # 3. Generar short code
        short_code = generate_short_code()

        # 4. Calcular expiración
        expires_at = calculate_expires_at(request.ttl_hours)

        # 5. Persistir
        url = await self._url_repository.create(
            long_url=long_url_str,
            short_code=short_code,
            expires_at=expires_at,
        )

        # 6. Mapear a DTO de respuesta
        return CreateShortUrlResponse.model_validate(url)

    async def resolve(self, short_code: str) -> str:
        """Resuelve un short code a su URL larga original.

        Cache-aside: busca en Redis primero, cae a DB en cache miss.
        Incrementa el click counter en Redis en ambos casos.

        Args:
            short_code: Código corto de 7 caracteres.

        Returns:
            URL larga original.

        Raises:
            HTTPException 404: si el short code no existe o expiró.
        """
        # 1. Intentar cache (Redis)
        cached = await self._url_cache.get(short_code)

        if cached is not None:
            # Cache hit — verificar expiración
            expires_at = datetime.fromisoformat(cached["expires_at"])
            if is_expired(expires_at):
                raise HTTPException(
                    status_code=404, detail="Short URL not found or expired"
                )
            await self._url_cache.increment_clicks(short_code)
            return cached["long_url"]

        # 2. Cache miss — buscar en DB
        url = await self._url_repository.find_by_short_code(short_code)
        if url is None:
            raise HTTPException(
                status_code=404, detail="Short URL not found or expired"
            )

        if is_expired(url.expires_at):
            raise HTTPException(
                status_code=404, detail="Short URL not found or expired"
            )

        # 3. Popular cache con TTL = expires_at - now (segundos)
        now = datetime.now(timezone.utc)
        ttl = int((url.expires_at - now).total_seconds())
        await self._url_cache.set(
            short_code,
            {
                "long_url": url.long_url,
                "created_at": url.created_at.isoformat(),
                "expires_at": url.expires_at.isoformat(),
                "clicks": url.click_count,
            },
            ttl,
        )

        # 4. Incrementar click counter en Redis
        await self._url_cache.increment_clicks(short_code)

        return url.long_url

    async def get_stats(self, short_code: str) -> ShortUrlStatsResponse:
        """Obtiene estadísticas de un short URL con click count en vivo.

        Cache-aside: si está en Redis usa el click_count en memoria.
        En cache miss, popula Redis desde DB y reconcilia contadores.

        Args:
            short_code: Código corto de 7 caracteres.

        Returns:
            ShortUrlStatsResponse con datos del short URL y click count.

        Raises:
            HTTPException 404: si no existe o expiró.
        """
        # 1. Intentar cache (Redis)
        cached = await self._url_cache.get(short_code)

        if cached is not None:
            # Cache hit — verificar expiración
            expires_at = datetime.fromisoformat(cached["expires_at"])
            if is_expired(expires_at):
                raise HTTPException(
                    status_code=404, detail="Short URL not found or expired"
                )
            return ShortUrlStatsResponse(
                short_code=short_code,
                long_url=cached["long_url"],
                click_count=int(cached.get("clicks", 0)),
                created_at=datetime.fromisoformat(cached["created_at"]),
                expires_at=expires_at,
            )

        # 2. Cache miss — buscar en DB
        url = await self._url_repository.find_by_short_code(short_code)
        if url is None:
            raise HTTPException(
                status_code=404, detail="Short URL not found or expired"
            )

        if is_expired(url.expires_at):
            raise HTTPException(
                status_code=404, detail="Short URL not found or expired"
            )

        # 3. Popular cache con TTL restante
        now = datetime.now(timezone.utc)
        ttl = int((url.expires_at - now).total_seconds())
        await self._url_cache.set(
            short_code,
            {
                "long_url": url.long_url,
                "created_at": url.created_at.isoformat(),
                "expires_at": url.expires_at.isoformat(),
                "clicks": url.click_count,
            },
            ttl,
        )

        # 4. Reconciliación de clicks
        redis_clicks = await self._url_cache.get_click_count(short_code)
        reconciled_count = url.click_count
        if redis_clicks is not None and redis_clicks > url.click_count:
            reconciled_count = redis_clicks
            await self._url_repository.update_click_count(
                short_code, reconciled_count
            )

        return ShortUrlStatsResponse(
            short_code=short_code,
            long_url=url.long_url,
            click_count=reconciled_count,
            created_at=url.created_at,
            expires_at=url.expires_at,
        )
