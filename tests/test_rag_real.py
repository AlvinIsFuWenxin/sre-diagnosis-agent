"""Real backends: Ollama embeddings + Postgres pgvector.

Needs `docker compose up -d`, a running Ollama with the embedding model, and
SRE_AGENT_INTEGRATION=1 SRE_AGENT_OLLAMA=1.
"""

import os
import uuid

import psycopg
import pytest
from psycopg import sql

from sre_agent.config import Settings
from sre_agent.retrieval import (
    BM25Index,
    Document,
    HybridRetriever,
    OllamaEmbedder,
    PgVectorStore,
    chunk_document,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not (os.getenv("SRE_AGENT_INTEGRATION") and os.getenv("SRE_AGENT_OLLAMA")),
        reason="set SRE_AGENT_INTEGRATION=1 and SRE_AGENT_OLLAMA=1",
    ),
]

DOCS = [
    Document("oom", "OOMKilled means the container exceeded its memory limit."),
    Document("crash", "CrashLoopBackOff means the container keeps exiting."),
    Document("pg", "Postgres replication lag grows when the replica is overloaded."),
    Document("img", "ImagePullBackOff means the image could not be pulled from the registry."),
]


@pytest.fixture
def retriever():
    s = Settings()
    table = f"chunks_rag_{uuid.uuid4().hex[:8]}"
    store = PgVectorStore(s.database_url, table, dim=s.embedding_dim)
    store.init_schema()
    embedder = OllamaEmbedder(s.ollama_url, s.embedding_model)
    chunks = [c for d in DOCS for c in chunk_document(d)]
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    yield HybridRetriever(embedder, store, BM25Index(chunks))
    with psycopg.connect(s.database_url, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(table)))


def test_vector_search_finds_a_paraphrase_that_keyword_search_cannot(retriever):
    query = "pod ran out of RAM and was terminated"  # shares no word with any document

    assert retriever.search(query, k=3, mode="keyword") == []
    assert retriever.search(query, k=1, mode="vector")[0].chunk.id == "oom#0"
    assert retriever.search(query, k=1, mode="hybrid")[0].chunk.id == "oom#0"


def test_keyword_search_still_wins_on_an_exact_identifier(retriever):
    hits = retriever.search("ImagePullBackOff", k=1, mode="keyword")

    assert hits[0].chunk.id == "img#0"
