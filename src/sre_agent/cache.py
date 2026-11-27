from typing import Protocol

from redis.asyncio import Redis


class Cache(Protocol):
    async def get(self, key: str) -> str | None: ...
    async def set(self, key: str, value: str, ttl: int) -> None: ...
    async def set_if_absent(self, key: str, value: str, ttl: int) -> bool: ...
    async def delete(self, key: str) -> None: ...


class RedisCache:
    def __init__(self, client: Redis):
        self._r = client

    async def get(self, key: str) -> str | None:
        return await self._r.get(key)

    async def set(self, key: str, value: str, ttl: int) -> None:
        await self._r.set(key, value, ex=ttl)

    async def set_if_absent(self, key: str, value: str, ttl: int) -> bool:
        return bool(await self._r.set(key, value, ex=ttl, nx=True))

    async def delete(self, key: str) -> None:
        await self._r.delete(key)


class MemoryCache:
    """In-process fake for tests; ignores TTLs."""

    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self.data.get(key)

    async def set(self, key: str, value: str, ttl: int) -> None:
        self.data[key] = value

    async def set_if_absent(self, key: str, value: str, ttl: int) -> bool:
        if key in self.data:
            return False
        self.data[key] = value
        return True

    async def delete(self, key: str) -> None:
        self.data.pop(key, None)
