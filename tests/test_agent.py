import pytest
from pydantic import BaseModel

from sre_agent.agent import Budget, LoopAgent
from sre_agent.llm import FakeLLM, LLMResponse, Usage, text_response, tool_use_response
from sre_agent.tools import Tool, ToolRegistry, default_registry

GOOD = {"service": "checkout", "metric": "error_rate"}


_IMPL = "loop"


@pytest.fixture(params=["loop", "graph"], autouse=True)
def implementation(request):
    """Every test here runs against both AgentRunner implementations: the contract is shared."""
    global _IMPL
    if request.param == "graph":
        pytest.importorskip("langgraph", reason="uv sync --extra langgraph")
    _IMPL = request.param


def agent(script, budget=None, tools=None, nudge=None):
    fake = FakeLLM(script)
    args = (fake, tools or default_registry())
    if _IMPL == "graph":
        from sre_agent.agent.graph import GraphAgent

        return fake, GraphAgent(*args, budget=budget or Budget(), nudge=nudge)
    return fake, LoopAgent(*args, budget=budget or Budget(), nudge=nudge)


def test_direct_answer_sums_usage():
    _, a = agent([text_response("all fine", Usage(10, 4))])

    result = a.run("status?")

    assert (result.status, result.answer, result.steps) == ("answered", "all fine", 1)
    assert result.usage == Usage(10, 4)


def test_tool_use_is_recorded_as_evidence():
    _, a = agent([tool_use_response("t1", "query_metrics", GOOD), text_response("4.2%")])

    result = a.run("error rate?")

    assert result.status == "answered" and result.steps == 2
    [ev] = result.evidence
    assert (ev.tool, ev.args, ev.is_error) == ("query_metrics", GOOD, False)
    assert '"metric": "error_rate"' in ev.result


def test_step_budget_ends_with_the_evidence_gathered_so_far():
    script = [tool_use_response(f"t{i}", "lookup_docs", {"topic": "oomkilled"}) for i in range(5)]
    script[1] = tool_use_response("t1", "query_metrics", GOOD)
    fake, a = agent(script, Budget(max_steps=2))

    result = a.run("why?")

    assert result.status == "budget_exhausted"
    assert len(fake.calls) == 2 and len(result.evidence) == 2
    assert "OOMKilled" in result.answer and "error_rate" in result.answer


def test_token_budget_also_stops_the_run():
    fake, a = agent(
        [tool_use_response("t1", "lookup_docs", {"topic": "oomkilled"}, Usage(400, 200))] * 3,
        Budget(max_tokens=500),
    )

    result = a.run("why?")

    assert result.status == "budget_exhausted"
    assert len(fake.calls) == 1 and len(result.evidence) == 1


class Count(BaseModel):
    n: int


def counting_registry(calls: list[int]) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(Tool("count", "Counts.", Count, lambda a: calls.append(a.n) or f"seen {a.n}"))
    return registry


def test_an_identical_tool_call_in_one_run_executes_once():
    calls: list[int] = []
    script = [
        tool_use_response("a", "count", {"n": 1}),
        tool_use_response("b", "count", {"n": 1}),
        text_response("done"),
    ]
    fake, a = agent(script, tools=counting_registry(calls))

    result = a.run("go")

    assert calls == [1]
    assert len(result.evidence) == 1
    second = fake.calls[2]["messages"][-1]["content"][0]
    assert second["tool_use_id"] == "b" and second["content"] == "seen 1"


def test_a_failed_call_is_evidence_and_the_loop_continues():
    bad = {"service": "checkout", "metric": "bogus"}
    _, a = agent(
        [tool_use_response("t1", "query_metrics", bad), text_response("could not read metrics")]
    )

    result = a.run("error rate?")

    assert result.status == "answered"
    assert result.evidence[0].is_error and "metric" in result.evidence[0].result


def test_refusal_and_truncation_are_not_reported_as_answers():
    _, refusing = agent([LLMResponse([{"type": "text", "text": ""}], stop_reason="refusal")])
    _, truncated = agent(
        [LLMResponse([{"type": "text", "text": "partial"}], stop_reason="max_tokens")]
    )

    assert refusing.run("x").status == "refused"
    cut = truncated.run("x")
    assert (cut.status, cut.answer) == ("truncated", "partial")


def test_unknown_tool_becomes_an_error_result_not_a_crash():
    fake, a = agent([tool_use_response("t1", "drop_database", {}), text_response("ok")])

    result = a.run("go")

    block = fake.calls[1]["messages"][-1]["content"][0]
    assert block["is_error"] is True and "unknown tool" in block["content"]
    assert result.status == "answered" and result.evidence[0].is_error


def test_parallel_tool_calls_return_all_results_in_one_user_message():
    two_calls = LLMResponse(
        [
            {"type": "tool_use", "id": "a", "name": "lookup_docs", "input": {"topic": "oomkilled"}},
            {"type": "tool_use", "id": "b", "name": "query_metrics", "input": GOOD},
        ],
        stop_reason="tool_use",
    )
    fake, a = agent([two_calls, text_response("done")])

    a.run("go")

    results = fake.calls[1]["messages"][-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["a", "b"]


NUDGE = "Use a tool to look this up first."


def test_a_nudge_sends_a_model_that_skipped_the_tools_back_to_look_it_up():
    fake, a = agent(
        [
            text_response("From memory: it is X."),
            tool_use_response("t1", "lookup_docs", {"topic": "oomkilled"}),
            text_response("From the docs: it is Y."),
        ],
        nudge=NUDGE,
    )

    result = a.run("what is it?")

    assert result.answer == "From the docs: it is Y." and result.steps == 3
    second_call = fake.calls[1]["messages"]
    assert second_call[-1] == {"role": "user", "content": NUDGE}
    assert second_call[-2]["role"] == "assistant"


def test_the_nudge_is_sent_once_and_the_second_answer_is_accepted():
    _, a = agent([text_response("memory one"), text_response("memory two")], nudge=NUDGE)

    result = a.run("q")

    assert (result.answer, result.steps) == ("memory two", 2)


def test_no_nudge_when_a_tool_was_used_or_when_none_is_configured():
    with_tool, a = agent(
        [tool_use_response("t", "lookup_docs", {"topic": "x"}), text_response("done")], nudge=NUDGE
    )
    a.run("q")
    without, b = agent([text_response("plain")])
    b.run("q")

    assert all(m.get("content") != NUDGE for m in with_tool.calls[-1]["messages"])
    assert len(without.calls) == 1


def test_earlier_conversation_is_sent_ahead_of_the_new_question():
    fake, a = agent([text_response("because of X")])
    earlier = [
        {"role": "user", "content": "why is checkout slow?"},
        {"role": "assistant", "content": "Looks like the database."},
    ]

    a.run("and why now?", earlier)

    assert fake.calls[0]["messages"] == [*earlier, {"role": "user", "content": "and why now?"}]
