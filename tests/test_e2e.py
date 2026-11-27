import pytest

from sre_agent.agent import LoopAgent
from sre_agent.guardrails import GuardedAgent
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
from sre_agent.tools import ToolArgError, default_registry, search_docs_tool

DOCS = [
    Document("oom", "OOMKilled means the container exceeded its memory limit."),
    Document("crash", "CrashLoopBackOff means the container keeps exiting."),
]


@pytest.fixture
def retriever():
    chunks = [c for d in DOCS for c in chunk_document(d)]
    embedder = HashEmbedder()
    store = InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    return HybridRetriever(embedder, store, BM25Index(chunks))


def test_search_docs_returns_chunks_labelled_with_citable_ids(retriever):
    out = search_docs_tool(retriever).func(
        search_docs_tool(retriever).args_model(query="memory limit", k=1)
    )

    assert out.startswith("[oom#0] OOMKilled")


def test_search_docs_validates_its_arguments(retriever):
    from sre_agent.tools import ToolRegistry

    registry = ToolRegistry()
    registry.register(search_docs_tool(retriever))

    with pytest.raises(ToolArgError, match="query"):
        registry.run("search_docs", {"query": ""})
    with pytest.raises(ToolArgError, match="k"):
        registry.run("search_docs", {"query": "x", "k": 99})


def test_a_question_travels_through_every_layer_to_a_cited_answer(retriever):
    tracer = InMemoryTracer()
    registry = default_registry()
    registry.register(search_docs_tool(TracedRetriever(retriever, tracer)))
    llm = FakeLLM(
        [
            tool_use_response("t1", "search_docs", {"query": "memory limit"}),
            text_response("Raise the memory limit [oom#0].", Usage(30, 8)),
        ]
    )
    agent = GuardedAgent(
        LoopAgent(TracedLLM(llm, tracer), TracedTools(registry, tracer)), require_citations=True
    )

    result = agent.run("why was checkout OOMKilled? mail bob@example.com")

    assert result.status == "answered" and "[oom#0]" in result.answer
    assert "bob@example.com" not in llm.calls[0]["messages"][0]["content"]
    assert [s.name for s in tracer.spans].count("llm.complete") == 2
    assert {"tool.run", "retrieval.search"} <= {s.name for s in tracer.spans}


def test_an_answer_that_invents_a_citation_is_declined(retriever):
    registry = default_registry()
    registry.register(search_docs_tool(retriever))
    llm = FakeLLM(
        [
            tool_use_response("t1", "search_docs", {"query": "memory limit"}),
            text_response("It is the scheduler [sched#4]."),
        ]
    )

    result = GuardedAgent(LoopAgent(llm, registry), require_citations=True).run("why?")

    assert result.status == "declined"
