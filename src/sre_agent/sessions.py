import json
from typing import Any

from sre_agent.cache import Cache


class SessionStore:
    """Conversation memory per session id, kept in the cache with a TTL."""

    def __init__(self, cache: Cache, ttl_seconds: int) -> None:
        self._cache, self._ttl = cache, ttl_seconds

    async def load(self, session_id: str) -> dict[str, Any] | None:
        raw = await self._cache.get(f"session:{session_id}")  # callers pass "<topic>:<id>"
        return json.loads(raw) if raw else None

    async def save(self, session_id: str, state: dict[str, Any]) -> None:
        await self._cache.set(f"session:{session_id}", json.dumps(state), self._ttl)
