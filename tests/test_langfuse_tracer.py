from contextlib import contextmanager

import pytest

from sre_agent.config import Settings
from sre_agent.llm import FakeLLM, Usage, text_response, tool_use_response
from sre_agent.observability import InMemoryTracer, TracedAgent
from sre_agent.observability.langfuse import LangfuseTracer, observation_type
from sre_agent.retrieval import (
    BM25Index,
    Document,
    HashEmbedder,
    HybridRetriever,
    InMemoryVectorStore,
    chunk_document,
)
from sre_agent.wiring import build_agent


class FakeObservation:
    def __init__(self, name, as_type):
        self.name, self.as_type, self.updates = name, as_type, []

    def update(self, **kw):
        self.updates.append(kw)


class FakeLangfuse:
    """Records the observations a tracer opens, in order, with what they were updated with."""

    def __init__(self):
        self.observations: list[FakeObservation] = []
        self.flushed = 0

    @contextmanager
    def start_as_current_observation(self, *, name, as_type="span", **kw):
        obs = FakeObservation(name, as_type)
        self.observations.append(obs)
        yield obs

    def flush(self):
        self.flushed += 1


def test_span_names_map_to_langfuse_observation_types():
    assert observation_type("llm.complete") == "generation"
    assert observation_type("tool.run") == "tool"
    assert observation_type("retrieval.search") == "retriever"
    assert observation_type("agent.run") == "agent"
    assert observation_type("something.else") == "span"


def test_a_span_opens_an_observation_and_is_closed_with_its_attributes():
    client = FakeLangfuse()
    tracer = LangfuseTracer(client)

    with tracer.span("tool.run", tool="query_metrics") as span:
        span.attributes["result_chars"] = 42

    [obs] = client.observations
    assert (obs.name, obs.as_type) == ("tool.run", "tool")
    assert obs.updates[-1]["metadata"] == {"tool": "query_metrics", "result_chars": 42}
    assert [s.name for s in tracer.spans] == ["tool.run"]  # still recorded locally


def test_a_llm_span_reports_token_usage_as_a_generation():
    client = FakeLangfuse()
    with LangfuseTracer(client).span("llm.complete") as span:
        span.attributes.update(input_tokens=120, output_tokens=30, stop_reason="end_turn")

    update = client.observations[0].updates[-1]
    assert client.observations[0].as_type == "generation"
    assert update["usage_details"] == {"input": 120, "output": 30}


def test_an_exception_marks_the_observation_as_an_error_and_still_propagates():
    client = FakeLangfuse()

    with pytest.raises(ValueError), LangfuseTracer(client).span("tool.run"):
        raise ValueError("bad args")

    update = client.observations[0].updates[-1]
    assert update["level"] == "ERROR" and "bad args" in update["status_message"]


def test_flush_is_forwarded_to_the_client():
    client = FakeLangfuse()

    LangfuseTracer(client).flush()

    assert client.flushed == 1


# --- the default agent is traced end to end
def test_a_traced_agent_run_records_the_run_the_model_calls_the_tool_and_the_search():
    chunks = chunk_document(
        Document("oom", "OOMKilled means the container exceeded its memory limit.")
    )
    embedder, store = HashEmbedder(), InMemoryVectorStore()
    store.add(chunks, embedder.embed([c.text for c in chunks]))
    retriever = HybridRetriever(embedder, store, BM25Index(chunks))
    llm = FakeLLM(
        [
            tool_use_response("t1", "search_docs", {"query": "memory limit"}),
            text_response("It hit its memory limit [oom#0].", Usage(30, 8)),
        ]
    )
    tracer = InMemoryTracer()

    agent = build_agent(Settings(), llm=llm, retriever=retriever, tracer=tracer)
    result = agent.run("why OOMKilled?")

    names = [s.name for s in tracer.spans]
    assert result.status == "answered"
    assert names[0] == "agent.run" and names.count("llm.complete") == 2
    assert "tool.run" in names and "retrieval.search" in names
    root = tracer.spans[0]
    assert root.attributes["status"] == "answered" and root.attributes["steps"] == 2
    assert all(s.parent_id is not None for s in tracer.spans[1:])  # everything hangs under the run


def test_a_traced_agent_wrapper_records_the_status_of_a_refused_request():
    tracer = InMemoryTracer()

    class Refuser:
        def run(self, question, history=None):
            from sre_agent.agent import AgentResult

            return AgentResult("no", "refused")

    TracedAgent(Refuser(), tracer).run("q")

    assert tracer.spans[0].attributes["status"] == "refused"
