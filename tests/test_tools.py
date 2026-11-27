import json

import pytest

from sre_agent.tools import ToolArgError, UnknownToolError, default_registry


@pytest.fixture
def registry():
    return default_registry()


def test_specs_describe_both_tools_with_json_schema(registry):
    specs = {s["name"]: s for s in registry.specs()}

    assert set(specs) == {"query_metrics", "lookup_docs"}
    assert specs["query_metrics"]["description"]
    props = specs["query_metrics"]["input_schema"]["properties"]
    assert {"service", "metric", "window_minutes"} <= set(props)


def test_query_metrics_returns_mock_data_as_json(registry):
    out = json.loads(registry.run("query_metrics", {"service": "checkout", "metric": "error_rate"}))

    assert out["service"] == "checkout"
    assert out["metric"] == "error_rate"
    assert out["window_minutes"] == 15
    assert isinstance(out["value"], float)


def test_lookup_docs_finds_topic_and_reports_a_miss(registry):
    assert "OOMKilled" in registry.run("lookup_docs", {"topic": "oomkilled"})
    assert "no doc found" in registry.run("lookup_docs", {"topic": "nonexistent-topic"})


def test_invalid_args_raise_with_the_offending_field_named(registry):
    with pytest.raises(ToolArgError) as exc:
        registry.run("query_metrics", {"service": "checkout", "metric": "disk_color"})

    assert "metric" in str(exc.value)


def test_missing_required_arg_is_reported(registry):
    with pytest.raises(ToolArgError, match="service"):
        registry.run("query_metrics", {"metric": "cpu"})


def test_window_minutes_is_bounded(registry):
    with pytest.raises(ToolArgError, match="window_minutes"):
        registry.run("query_metrics", {"service": "api", "metric": "cpu", "window_minutes": 100000})


def test_unknown_tool_raises(registry):
    with pytest.raises(UnknownToolError, match="drop_database"):
        registry.run("drop_database", {})


def test_default_registry_can_be_limited_to_named_tools():
    names = [s["name"] for s in default_registry({"query_metrics"}).specs()]

    assert names == ["query_metrics"]


def test_search_docs_reports_an_empty_result_with_a_shared_constant():
    from sre_agent.retrieval import (
        BM25Index,
        Document,
        HashEmbedder,
        HybridRetriever,
        InMemoryVectorStore,
        chunk_document,
    )
    from sre_agent.tools import NO_RESULTS, search_docs_tool

    chunks = chunk_document(Document("a", "alpha beta"))
    embedder, store = HashEmbedder(), InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    retriever = HybridRetriever(embedder, store, BM25Index(chunks), min_vector_score=0.9)
    tool = search_docs_tool(retriever)

    assert tool.func(tool.args_model(query="zebra quantum")) == NO_RESULTS
