from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.url.domain.url import Url


class UrlRepository:
    """Acceso a datos de la entidad Url.

    Sin interfaz explícita — los parámetros están tipados
    y la inyección se hace vía el contenedor.
    """

    def __init__(self, session_factory):
        self._session_factory = session_factory

    async def create(
        self,
        long_url: str,
        short_code: str,
        expires_at: datetime,
    ) -> Url:
        """Persiste un nuevo short URL en la base de datos.

        Args:
            long_url: URL larga original.
            short_code: Código corto generado con nanoid.
            expires_at: Fecha de expiración del short URL.

        Returns:
            Instancia de Url persistida (con id, created_at generados por DB).
        """
        async with self._session_factory() as session:  # type: AsyncSession
            url = Url(
                long_url=long_url,
                short_code=short_code,
                expires_at=expires_at,
            )
            session.add(url)
            await session.commit()
            await session.refresh(url)
            return url

    async def find_by_long_url(self, long_url: str) -> Url | None:
        """Busca un short URL existente por su URL larga.

        Args:
            long_url: URL larga a buscar.

        Returns:
            Url si existe, None si no.
        """
        async with self._session_factory() as session:  # type: AsyncSession
            stmt = select(Url).where(Url.long_url == long_url)
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def find_by_short_code(self, short_code: str) -> Url | None:
        """Busca un short URL por su código.

        Args:
            short_code: Código corto a buscar.

        Returns:
            Url si existe, None si no.
        """
        async with self._session_factory() as session:  # type: AsyncSession
            stmt = select(Url).where(Url.short_code == short_code)
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def update_click_count(self, short_code: str, click_count: int) -> None:
        """UPDATE urls SET click_count = :click_count WHERE short_code = :short_code.

        Asigna el valor absoluto — operación idempotente.
        Solo se llama cuando hay que persistir el contador de Redis a DB.
        """
        async with self._session_factory() as session:  # type: AsyncSession
            stmt = (
                update(Url)
                .where(Url.short_code == short_code)
                .values(click_count=click_count)
            )
            await session.execute(stmt)
            await session.commit()
