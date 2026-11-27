import json
from typing import Any

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from sre_agent.retrieval.models import Chunk, Hit


def _vec(values: list[float]) -> str:
    # pgvector's text format; avoids a dependency on the pgvector Python package.
    return "[" + ",".join(repr(float(v)) for v in values) + "]"


class PgVectorStore:
    """Same interface as InMemoryVectorStore, backed by Postgres + pgvector (cosine, HNSW)."""

    def __init__(self, database_url: str, table: str = "chunks", dim: int = 768) -> None:
        self._url, self._table, self._dim = database_url, sql.Identifier(table), dim
        self._index = sql.Identifier(f"{table}_embedding_hnsw")

    def init_schema(self) -> None:
        with psycopg.connect(self._url, autocommit=True) as conn:
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            conn.execute(
                sql.SQL(
                    "CREATE TABLE IF NOT EXISTS {t} (id TEXT PRIMARY KEY, doc_id TEXT NOT NULL, "
                    "text TEXT NOT NULL, metadata JSONB NOT NULL DEFAULT '{{}}', "
                    "embedding vector({d}) NOT NULL)"
                ).format(t=self._table, d=sql.Literal(self._dim))
            )
            conn.execute(
                sql.SQL(
                    "CREATE INDEX IF NOT EXISTS {i} ON {t} USING hnsw (embedding vector_cosine_ops)"
                ).format(i=self._index, t=self._table)
            )

    def add(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("chunks and vectors must have the same length")
        query = sql.SQL(
            "INSERT INTO {t} (id, doc_id, text, metadata, embedding) "
            "VALUES (%s, %s, %s, %s::jsonb, %s::vector) "
            "ON CONFLICT (id) DO UPDATE SET doc_id = EXCLUDED.doc_id, text = EXCLUDED.text, "
            "metadata = EXCLUDED.metadata, embedding = EXCLUDED.embedding"
        ).format(t=self._table)
        rows = [
            (c.id, c.doc_id, c.text, json.dumps(c.metadata), _vec(v))
            for c, v in zip(chunks, vectors, strict=True)
        ]
        with psycopg.connect(self._url, autocommit=True) as conn:
            conn.cursor().executemany(query, rows)

    def chunks(self) -> list[Chunk]:
        """Every stored chunk (without vectors), for building a keyword index over the same data."""
        query = sql.SQL("SELECT id, doc_id, text, metadata FROM {t} ORDER BY id").format(
            t=self._table
        )
        with psycopg.connect(self._url, autocommit=True, row_factory=dict_row) as conn:
            rows = conn.execute(query).fetchall()
        return [Chunk(r["id"], r["doc_id"], r["text"], r["metadata"]) for r in rows]

    def search(
        self, query_vec: list[float], k: int, filters: dict[str, Any] | None = None
    ) -> list[Hit]:
        # `<=>` is cosine distance, so similarity = 1 - distance. `@>` is JSON containment.
        query = sql.SQL(
            "SELECT id, doc_id, text, metadata, 1 - (embedding <=> %s::vector) AS score "
            "FROM {t} WHERE metadata @> %s::jsonb ORDER BY embedding <=> %s::vector LIMIT %s"
        ).format(t=self._table)
        vec, flt = _vec(query_vec), json.dumps(filters or {})
        with psycopg.connect(self._url, autocommit=True, row_factory=dict_row) as conn:
            rows = conn.execute(query, (vec, flt, vec, k)).fetchall()
        return [
            Hit(Chunk(r["id"], r["doc_id"], r["text"], r["metadata"]), float(r["score"]))
            for r in rows
        ]
