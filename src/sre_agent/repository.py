from datetime import UTC, datetime
from typing import Protocol

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from .models import Incident

SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
    id BIGSERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


class IncidentRepo(Protocol):
    async def create(self, title: str, description: str) -> Incident: ...
    async def get(self, incident_id: int) -> Incident | None: ...


class PgIncidentRepo:
    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def init_schema(self) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(SCHEMA)

    async def create(self, title: str, description: str) -> Incident:
        async with self._pool.connection() as conn:
            conn.row_factory = dict_row
            cur = await conn.execute(
                "INSERT INTO incidents (title, description) VALUES (%s, %s) "
                "RETURNING id, title, description, created_at",
                (title, description),
            )
            return Incident(**await cur.fetchone())

    async def get(self, incident_id: int) -> Incident | None:
        async with self._pool.connection() as conn:
            conn.row_factory = dict_row
            cur = await conn.execute(
                "SELECT id, title, description, created_at FROM incidents WHERE id = %s",
                (incident_id,),
            )
            row = await cur.fetchone()
            return Incident(**row) if row else None


class MemoryIncidentRepo:
    """In-process fake for tests; counts calls so tests can assert cache hits."""

    def __init__(self) -> None:
        self.rows: dict[int, Incident] = {}
        self.create_calls = 0
        self.get_calls = 0

    async def create(self, title: str, description: str) -> Incident:
        self.create_calls += 1
        inc = Incident(
            id=len(self.rows) + 1,
            title=title,
            description=description,
            created_at=datetime.now(UTC),
        )
        self.rows[inc.id] = inc
        return inc

    async def get(self, incident_id: int) -> Incident | None:
        self.get_calls += 1
        return self.rows.get(incident_id)
