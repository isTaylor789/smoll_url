from redis.asyncio import Redis


class UrlCache:
    """Cache Redis para URLs — lookup, counter y TTL en un solo hash.

    Key pattern: url:{short_code}
    Hash fields: long_url, created_at, expires_at, clicks

    Capa: Provider — solo Redis, no llama a repository ni service.
    """

    def __init__(self, redis_client: Redis) -> None:
        self._redis = redis_client

    def _key(self, short_code: str) -> str:
        return f"url:{short_code}"

    async def get(self, short_code: str) -> dict | None:
        """HGETALL url:{short_code}.

        Returns:
            Dict con campos (long_url, created_at, expires_at, clicks?)
            como strings, o None si la key no existe.
        """
        key = self._key(short_code)
        raw = await self._redis.hgetall(key)
        if not raw:
            return None
        # decode_responses=False → decodificar bytes a str
        return {
            k.decode("utf-8") if isinstance(k, bytes) else k: v.decode("utf-8") if isinstance(v, bytes) else v
            for k, v in raw.items()
        }

    async def set(self, short_code: str, data: dict, ttl: int) -> None:
        """HSET url:{short_code} + EXPIRE url:{short_code} ttl.

        Args:
            short_code: Código corto.
            data: Dict con campos a guardar (se convierten a str).
            ttl: TTL en segundos para la key Redis.
        """
        key = self._key(short_code)
        str_data = {k: str(v) for k, v in data.items()}
        await self._redis.hset(key, mapping=str_data)
        if ttl > 0:
            await self._redis.expire(key, ttl)

    async def increment_clicks(self, short_code: str) -> int:
        """HINCRBY url:{short_code} clicks 1.

        Returns:
            Nuevo valor del contador de clicks.
        """
        key = self._key(short_code)
        return await self._redis.hincrby(key, "clicks", 1)

    async def get_click_count(self, short_code: str) -> int | None:
        """HGET url:{short_code} clicks.

        Returns:
            int si el campo clicks existe, None si no.
        """
        key = self._key(short_code)
        raw = await self._redis.hget(key, "clicks")
        if raw is None:
            return None
        return int(raw)

    async def delete(self, short_code: str) -> None:
        """DEL url:{short_code}."""
        key = self._key(short_code)
        await self._redis.delete(key)
