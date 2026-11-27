import pytest

from sre_agent.llm import FakeLLM, LLMResponse, text_response, tool_use_response
from sre_agent.tool_loop import MaxStepsExceeded, run_tool_loop
from sre_agent.tools import default_registry

ASK = [{"role": "user", "content": "why is checkout failing?"}]
GOOD_METRICS = {"service": "checkout", "metric": "error_rate"}


def last_tool_results(fake: FakeLLM, call_index: int) -> list[dict]:
    return fake.calls[call_index]["messages"][-1]["content"]


def test_calls_two_tools_then_answers():
    fake = FakeLLM(
        [
            tool_use_response("t1", "query_metrics", GOOD_METRICS),
            tool_use_response("t2", "lookup_docs", {"topic": "oomkilled"}),
            text_response("memory limit too low"),
        ]
    )

    result = run_tool_loop(fake, default_registry(), ASK)

    assert result.text == "memory limit too low"
    assert result.tool_calls == ["query_metrics", "lookup_docs"]
    assert len(fake.calls) == 3
    docs_result = last_tool_results(fake, 2)[0]
    assert docs_result["tool_use_id"] == "t2"
    assert "OOMKilled" in docs_result["content"]
    assert not docs_result.get("is_error")


def test_invalid_args_are_fed_back_and_the_model_retries():
    fake = FakeLLM(
        [
            tool_use_response("t1", "query_metrics", {"service": "checkout", "metric": "bogus"}),
            tool_use_response("t2", "query_metrics", GOOD_METRICS),
            text_response("error rate is 4.2"),
        ]
    )

    result = run_tool_loop(fake, default_registry(), ASK)

    bad = last_tool_results(fake, 1)[0]
    assert bad["tool_use_id"] == "t1"
    assert bad["is_error"] is True
    assert "metric" in bad["content"]
    good = last_tool_results(fake, 2)[0]
    assert good["tool_use_id"] == "t2"
    assert not good.get("is_error")
    assert result.text == "error rate is 4.2"


def test_unknown_tool_becomes_an_error_result_not_a_crash():
    fake = FakeLLM([tool_use_response("t1", "drop_database", {}), text_response("ok")])

    run_tool_loop(fake, default_registry(), ASK)

    result = last_tool_results(fake, 1)[0]
    assert result["is_error"] is True
    assert "unknown tool" in result["content"]


def test_parallel_tool_calls_return_all_results_in_one_user_message():
    two_calls = LLMResponse(
        [
            {"type": "tool_use", "id": "a", "name": "lookup_docs", "input": {"topic": "oomkilled"}},
            {"type": "tool_use", "id": "b", "name": "query_metrics", "input": GOOD_METRICS},
        ],
        stop_reason="tool_use",
    )
    fake = FakeLLM([two_calls, text_response("done")])

    run_tool_loop(fake, default_registry(), ASK)

    results = last_tool_results(fake, 1)
    assert [r["tool_use_id"] for r in results] == ["a", "b"]


def test_runaway_loop_stops_at_max_steps():
    fake = FakeLLM([tool_use_response(f"t{i}", "lookup_docs", {"topic": "x"}) for i in range(5)])

    with pytest.raises(MaxStepsExceeded):
        run_tool_loop(fake, default_registry(), ASK, max_steps=2)

    assert len(fake.calls) == 2
