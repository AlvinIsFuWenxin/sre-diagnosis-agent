import pytest

from sre_agent.llm import (
    FakeLLM,
    LoggedLLM,
    ToolCall,
    Usage,
    UsageLog,
    text_response,
    tool_use_response,
)


def test_fake_llm_replays_script_and_records_calls():
    fake = FakeLLM([text_response("hi")])

    reply = fake.complete([{"role": "user", "content": "yo"}], system="be brief")

    assert reply.text == "hi"
    assert fake.calls[0]["messages"][0]["content"] == "yo"
    assert fake.calls[0]["system"] == "be brief"


def test_fake_llm_fails_loudly_when_script_is_exhausted():
    fake = FakeLLM([])

    with pytest.raises(RuntimeError, match="script exhausted"):
        fake.complete([{"role": "user", "content": "yo"}])


def test_tool_use_response_exposes_tool_calls_and_stop_reason():
    reply = tool_use_response("t1", "query_metrics", {"service": "api"})

    assert reply.stop_reason == "tool_use"
    assert reply.tool_calls == [ToolCall(id="t1", name="query_metrics", input={"service": "api"})]
    assert reply.text == ""


def test_logged_llm_records_usage_per_call_and_totals():
    log = UsageLog()
    llm = LoggedLLM(
        FakeLLM([text_response("a", Usage(10, 3)), text_response("b", Usage(20, 5))]), log
    )

    llm.complete([{"role": "user", "content": "1"}])
    llm.complete([{"role": "user", "content": "2"}])

    assert [(u.input_tokens, u.output_tokens) for u in log.entries] == [(10, 3), (20, 5)]
    assert log.total == Usage(30, 8)
