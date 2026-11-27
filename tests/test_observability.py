import pytest

from sre_agent.agent import LoopAgent
from sre_agent.llm import FakeLLM, Usage, text_response, tool_use_response
from sre_agent.observability import InMemoryTracer, TracedLLM, TracedRetriever, TracedTools
from sre_agent.retrieval import (
    BM25Index,
    Document,
    HashEmbedder,
    HybridRetriever,
    InMemoryVectorStore,
    chunk_document,
)
from sre_agent.tools import default_registry


def test_span_records_name_attributes_duration_and_status():
    tracer = InMemoryTracer()

    with tracer.span("work", job="x") as span:
        span.attributes["n"] = 3

    [done] = tracer.spans
    assert (done.name, done.attributes, done.status) == ("work", {"job": "x", "n": 3}, "ok")
    assert done.duration_ms >= 0


def test_an_exception_marks_the_span_and_still_propagates():
    tracer = InMemoryTracer()

    with pytest.raises(ValueError), tracer.span("boom"):
        raise ValueError("bad input")

    assert tracer.spans[0].status == "error" and "bad input" in tracer.spans[0].error


def test_nested_spans_know_their_parent():
    tracer = InMemoryTracer()

    with tracer.span("outer") as outer, tracer.span("inner"):
        pass

    inner = next(s for s in tracer.spans if s.name == "inner")
    assert inner.parent_id == outer.id
    assert next(s for s in tracer.spans if s.name == "outer").parent_id is None


def test_traced_llm_and_tools_inside_an_agent_run():
    tracer = InMemoryTracer()
    fake = FakeLLM(
        [
            tool_use_response("t1", "query_metrics", {"service": "api", "metric": "bogus"}),
            text_response("done", Usage(7, 2)),
        ]
    )

    with tracer.span("agent.run"):
        LoopAgent(TracedLLM(fake, tracer), TracedTools(default_registry(), tracer)).run("q")

    names = [s.name for s in tracer.spans]
    assert names.count("llm.complete") == 2 and names.count("tool.run") == 1
    llm_span = [s for s in tracer.spans if s.name == "llm.complete"][-1]
    assert llm_span.attributes["input_tokens"] == 7 and llm_span.attributes["output_tokens"] == 2
    tool_span = next(s for s in tracer.spans if s.name == "tool.run")
    assert tool_span.attributes["tool"] == "query_metrics" and tool_span.status == "error"
    root = next(s for s in tracer.spans if s.name == "agent.run")
    assert all(s.parent_id == root.id for s in tracer.spans if s is not root)


def test_traced_retriever_records_mode_and_hit_count():
    chunks = chunk_document(Document("oom", "OOMKilled means the memory limit was exceeded."))
    embedder = HashEmbedder()
    store = InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    tracer = InMemoryTracer()
    retriever = TracedRetriever(HybridRetriever(embedder, store, BM25Index(chunks)), tracer)

    hits = retriever.search("memory limit", k=3, mode="keyword")

    [span] = tracer.spans
    assert span.name == "retrieval.search"
    assert span.attributes["mode"] == "keyword" and span.attributes["hits"] == len(hits) == 1
