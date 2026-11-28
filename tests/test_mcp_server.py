import asyncio

import pytest

pytest.importorskip("mcp", reason="uv sync --extra mcp")

from mcp import Client

from sre_agent.config import Settings
from sre_agent.mcp_server import make_server
from sre_agent.retrieval import (
    BM25Index,
    Document,
    HashEmbedder,
    HybridRetriever,
    InMemoryVectorStore,
    chunk_document,
)
from sre_agent.topics import TopicNotFound

DOC = Document("probes", "A startup probe checks whether the application has started.")


def retriever(min_vector_score=None):
    chunks = chunk_document(DOC)
    embedder, store = HashEmbedder(), InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    return HybridRetriever(embedder, store, BM25Index(chunks), min_vector_score=min_vector_score)


def server(retr=None):
    def retriever_for(topic):
        if topic != "sre":
            raise TopicNotFound(topic)
        return retr or retriever()

    return make_server(Settings(), retriever_for)


def call(srv, tool, args):
    async def go():
        async with Client(srv) as client:
            return await client.call_tool(tool, args)

    return asyncio.run(go())


def test_the_server_offers_two_read_only_tools():
    async def go():
        async with Client(server()) as client:
            return (await client.list_tools()).tools

    tools = {t.name: t for t in asyncio.run(go())}

    assert set(tools) == {"search_docs", "list_topics"}
    assert all(t.annotations and t.annotations.read_only_hint for t in tools.values())


def test_search_docs_returns_citable_chunks():
    result = call(server(), "search_docs", {"query": "startup probe application started"})

    assert not result.is_error
    assert "[probes#0]" in result.content[0].text


def test_search_docs_says_so_when_nothing_relevant_is_found():
    result = call(
        server(retriever(min_vector_score=0.99)), "search_docs", {"query": "zebra quantum violin"}
    )

    assert result.content[0].text == "no results"


def test_bad_arguments_and_unknown_topics_are_tool_errors_not_crashes():
    srv = server()

    assert call(srv, "search_docs", {"query": "x", "k": 99}).is_error
    assert call(srv, "search_docs", {"query": "x", "topic": "nope"}).is_error
    assert call(srv, "search_docs", {"query": ""}).is_error


def test_list_topics_names_the_available_topics():
    result = call(server(), "list_topics", {})

    assert "sre" in str(result.content[0].text) or "sre" in str(result.structured_content)
