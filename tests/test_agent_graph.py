import pytest
from pydantic import BaseModel

pytest.importorskip("langgraph", reason="uv sync --extra langgraph")

from sre_agent.agent import Budget
from sre_agent.agent.graph import GraphAgent
from sre_agent.llm import FakeLLM, LLMResponse, text_response, tool_use_response
from sre_agent.tools import Tool, ToolRegistry


class Pod(BaseModel):
    name: str


def registry(ran):
    reg = ToolRegistry()
    reg.register(
        Tool(
            "restart_pod", "Restart a pod.", Pod, lambda a: ran.append(a.name) or "restarted", True
        )
    )
    reg.register(Tool("get_pod", "Read a pod.", Pod, lambda a: f"pod {a.name} is Running"))
    return reg


def run(script, approver, ran):
    llm = FakeLLM(script)
    return llm, GraphAgent(llm, registry(ran), budget=Budget(), approver=approver).run("fix it")


def test_a_denied_write_never_runs_and_the_model_is_told_why():
    ran: list[str] = []
    llm, result = run(
        [
            tool_use_response("t1", "restart_pod", {"name": "a"}),
            text_response("I could not restart it."),
        ],
        lambda name, args: False,
        ran,
    )

    assert ran == [] and result.status == "answered"
    block = llm.calls[1]["messages"][-1]["content"][0]
    assert block["is_error"] is True and "approval denied" in block["content"]
    assert result.evidence[0].is_error


def test_an_approved_write_runs():
    ran: list[str] = []
    asked: list[str] = []

    def approver(name, args):
        asked.append(name)
        return True

    _, result = run(
        [tool_use_response("t1", "restart_pod", {"name": "a"}), text_response("done")],
        approver,
        ran,
    )

    assert ran == ["a"] and asked == ["restart_pod"] and result.status == "answered"


def test_reads_never_ask_and_one_response_with_a_denied_and_an_allowed_call_gets_one_user_message():
    ran: list[str] = []
    asked: list[str] = []
    both = LLMResponse(
        [
            {"type": "tool_use", "id": "w", "name": "restart_pod", "input": {"name": "a"}},
            {"type": "tool_use", "id": "r", "name": "get_pod", "input": {"name": "a"}},
        ],
        stop_reason="tool_use",
    )

    def deny(name, args):
        asked.append(name)
        return False

    llm, _ = run([both, text_response("ok")], deny, ran)

    assert asked == ["restart_pod"] and ran == []
    results = llm.calls[1]["messages"][-1]["content"]
    assert sorted(r["tool_use_id"] for r in results) == ["r", "w"]  # both answered in one message
    by_id = {r["tool_use_id"]: r for r in results}
    assert by_id["w"]["is_error"] is True and "Running" in by_id["r"]["content"]


def test_without_an_approver_there_is_no_approval_step():
    ran: list[str] = []

    _, result = run(
        [tool_use_response("t1", "restart_pod", {"name": "a"}), text_response("done")], None, ran
    )

    assert ran == ["a"] and result.status == "answered"
