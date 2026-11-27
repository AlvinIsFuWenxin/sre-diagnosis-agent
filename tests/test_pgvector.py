"""Needs `docker compose up -d`. Run: SRE_AGENT_INTEGRATION=1 uv run pytest -m integration"""

import os
import uuid

import psycopg
import pytest
from psycopg import sql

from sre_agent.config import Settings
from sre_agent.retrieval import (
    BM25Index,
    Document,
    HashEmbedder,
    HybridRetriever,
    InMemoryVectorStore,
    PgVectorStore,
    chunk_document,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.getenv("SRE_AGENT_INTEGRATION"), reason="set SRE_AGENT_INTEGRATION=1"
    ),
]

DIM = 32
DOCS = [
    Document("oom", "OOMKilled means the container exceeded its memory limit.", {"kind": "k8s"}),
    Document("crash", "CrashLoopBackOff means the container keeps exiting.", {"kind": "k8s"}),
    Document(
        "pg", "Postgres replication lag grows when the replica is overloaded.", {"kind": "db"}
    ),
]


@pytest.fixture
def store():
    url = Settings().database_url
    table = f"chunks_test_{uuid.uuid4().hex[:8]}"
    s = PgVectorStore(url, table, dim=DIM)
    s.init_schema()
    yield s
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(table)))


def loaded(store):
    embedder = HashEmbedder(dim=DIM)
    chunks = [c for d in DOCS for c in chunk_document(d)]
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    return embedder, chunks


def test_nearest_chunk_comes_first_with_a_cosine_score(store):
    embedder, chunks = loaded(store)

    hits = store.search(embedder.embed([chunks[0].text])[0], k=3)

    assert hits[0].chunk.id == "oom#0"
    assert hits[0].score == pytest.approx(1.0, abs=1e-6)
    assert hits[0].chunk.metadata == {"kind": "k8s"} and hits[0].chunk.doc_id == "oom"


def test_metadata_filter_is_applied_in_the_database(store):
    embedder, _ = loaded(store)

    hits = store.search(embedder.embed(["memory limit"])[0], k=5, filters={"kind": "db"})

    assert [h.chunk.id for h in hits] == ["pg#0"]


def test_adding_the_same_chunk_twice_keeps_one_row(store):
    embedder, chunks = loaded(store)
    store.add(chunks, embedder.embed([c.text for c in chunks]))

    assert len(store.search(embedder.embed(["container"])[0], k=10)) == 3


def test_ranking_matches_the_in_memory_store(store):
    embedder, chunks = loaded(store)
    memory = InMemoryVectorStore()
    memory.add(chunks, embedder.embed([c.text for c in chunks]))

    for query in ["memory limit exceeded", "container keeps exiting", "replica lag"]:
        q = embedder.embed([query])[0]
        assert [h.chunk.id for h in store.search(q, k=3)] == [
            h.chunk.id for h in memory.search(q, k=3)
        ]


def test_works_as_the_vector_side_of_the_hybrid_retriever(store):
    embedder, chunks = loaded(store)

    retriever = HybridRetriever(embedder, store, BM25Index(chunks))

    assert retriever.search("memory limit", k=1, mode="hybrid")[0].chunk.id == "oom#0"


def test_all_stored_chunks_can_be_read_back_with_their_metadata(store):
    _, chunks = loaded(store)

    stored = {c.id: c for c in store.chunks()}

    assert set(stored) == {c.id for c in chunks}
    assert stored["oom#0"].metadata == {"kind": "k8s"} and stored["oom#0"].doc_id == "oom"
    assert stored["pg#0"].text.startswith("Postgres replication lag")
