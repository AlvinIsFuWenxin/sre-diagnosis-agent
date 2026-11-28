import json
from typing import Any

from sre_agent.cache import Cache


class SessionStore:
    """Conversation memory per session id, kept in the cache with a TTL."""

    def __init__(self, cache: Cache, ttl_seconds: int, prefix: str = "session") -> None:
        self._cache, self._ttl, self._prefix = cache, ttl_seconds, prefix

    async def load(self, session_id: str) -> dict[str, Any] | None:
        raw = await self._cache.get(f"{self._prefix}:{session_id}")  # callers pass "<topic>:<id>"
        return json.loads(raw) if raw else None

    async def save(self, session_id: str, state: dict[str, Any]) -> None:
        await self._cache.set(f"{self._prefix}:{session_id}", json.dumps(state), self._ttl)
