"""The same agent as LoopAgent, written as a LangGraph state graph (optional group `langgraph`).

model -> (tools | model again after a nudge | end), tools -> model, with a human-approval node in
front of write tools. It implements AgentRunner, so everything built for LoopAgent (guards,
sessions, the evaluation harness, the tests in tests/test_agent.py) works on it unchanged.
"""

import json
import uuid
from collections.abc import Callable
from typing import Any, TypedDict

from sre_agent.agent.loop import SYSTEM, _block, _summarise
from sre_agent.agent.types import AgentResult, Budget, Evidence
from sre_agent.llm import LLMClient, Message, ToolCall, Usage
from sre_agent.tools import ToolError, ToolSource


class GraphState(TypedDict, total=False):
    messages: list[Message]
    evidence: list[Evidence]
    done: dict[str, str]  # identical successful calls are answered from here
    pending: list[ToolCall]  # tool calls the model asked for, not yet run
    denied: list[dict[str, Any]]  # results for calls refused at approval, sent with the rest
    steps: int
    tokens_in: int
    tokens_out: int
    nudged: bool
    answer: str
    status: str


class GraphAgent:
    def __init__(
        self,
        llm: LLMClient,
        tools: ToolSource,
        budget: Budget | None = None,
        system: str = SYSTEM,
        nudge: str | None = None,
        approver: Callable[[str, dict[str, Any]], bool] | None = None,
        checkpointer: Any = None,
    ) -> None:
        self._llm, self._tools, self._budget, self._system = llm, tools, budget or Budget(), system
        self._nudge, self._approver = nudge, approver
        self._graph = self._build(checkpointer)

    # --- nodes
    def _model(self, state: GraphState) -> GraphState:
        spent = state["tokens_in"] + state["tokens_out"]
        if state["steps"] >= self._budget.max_steps or spent >= self._budget.max_tokens:
            return {"answer": _summarise(state["evidence"]), "status": "budget_exhausted"}

        reply = self._llm.complete(
            state["messages"], system=self._system, tools=self._tools.specs()
        )
        update: GraphState = {
            "steps": state["steps"] + 1,
            "tokens_in": state["tokens_in"] + reply.usage.input_tokens,
            "tokens_out": state["tokens_out"] + reply.usage.output_tokens,
        }
        messages = [*state["messages"], {"role": "assistant", "content": reply.content}]

        if reply.stop_reason == "refusal":
            return {
                **update,
                "messages": messages,
                "answer": reply.text or "The model declined to answer.",
                "status": "refused",
            }
        calls = reply.tool_calls
        if calls:
            return {**update, "messages": messages, "pending": calls}
        if (
            self._nudge
            and not state["nudged"]
            and not state["evidence"]
            and reply.stop_reason != "max_tokens"
        ):
            messages.append({"role": "user", "content": self._nudge})
            return {**update, "messages": messages, "nudged": True, "pending": []}
        status = "truncated" if reply.stop_reason == "max_tokens" else "answered"
        return {**update, "messages": messages, "answer": reply.text, "status": status}

    def _approve(self, state: GraphState) -> GraphState:
        """Human-approval node: a denied write call never runs and the model is told why."""
        is_write = getattr(self._tools, "is_write", lambda name: False)
        kept, blocks, evidence = [], [], list(state["evidence"])
        for call in state["pending"]:
            if is_write(call.name) and not self._approver(call.name, call.input):
                msg = f"approval denied for {call.name}"
                evidence.append(Evidence(call.name, call.input, msg, is_error=True))
                blocks.append(_block(call.id, msg, is_error=True))
            else:
                kept.append(call)
        if blocks and not kept:  # nothing left to run: answer the denied calls now
            messages = [*state["messages"], {"role": "user", "content": blocks}]
            return {"pending": [], "evidence": evidence, "messages": messages, "denied": []}
        return {"pending": kept, "evidence": evidence, "denied": blocks}

    def _run_tools(self, state: GraphState) -> GraphState:
        done, evidence = dict(state["done"]), list(state["evidence"])
        blocks = list(state.get("denied", []))
        for call in state["pending"]:
            key = call.name + json.dumps(call.input, sort_keys=True)
            if key in done:
                blocks.append(_block(call.id, done[key]))
                continue
            try:
                out = self._tools.run(call.name, call.input)
                done[key] = out
                evidence.append(Evidence(call.name, call.input, out))
                blocks.append(_block(call.id, out))
            except ToolError as err:
                evidence.append(Evidence(call.name, call.input, str(err), is_error=True))
                blocks.append(_block(call.id, str(err), is_error=True))
        messages = [*state["messages"], {"role": "user", "content": blocks}]
        return {
            "messages": messages,
            "evidence": evidence,
            "done": done,
            "pending": [],
            "denied": [],
        }

    # --- graph
    def _build(self, checkpointer: Any):
        from langgraph.graph import END, START, StateGraph  # optional dependency

        graph = StateGraph(GraphState)
        graph.add_node("model", self._model)
        graph.add_node("tools", self._run_tools)
        graph.add_edge(START, "model")

        def after_model(state: GraphState) -> str:
            if state.get("status"):
                return END
            if not state.get("pending"):
                return "model"  # nudged: let the model try again
            return "approve" if self._approver else "tools"

        targets = {END: END, "model": "model", "tools": "tools"}
        if self._approver:
            graph.add_node("approve", self._approve)
            graph.add_conditional_edges(
                "approve",
                lambda s: "tools" if s["pending"] else "model",
                {"tools": "tools", "model": "model"},
            )
            targets["approve"] = "approve"
        graph.add_conditional_edges("model", after_model, targets)
        graph.add_edge("tools", "model")
        return graph.compile(checkpointer=checkpointer)

    def run(self, question: str, history: list[Message] | None = None) -> AgentResult:
        start: GraphState = {
            "messages": [*(history or []), {"role": "user", "content": question}],
            "evidence": [],
            "done": {},
            "pending": [],
            "steps": 0,
            "tokens_in": 0,
            "tokens_out": 0,
            "nudged": False,
        }
        config = {
            "recursion_limit": 4 * self._budget.max_steps + 10,
            "configurable": {"thread_id": uuid.uuid4().hex},
        }
        final = self._graph.invoke(start, config)
        return AgentResult(
            final["answer"],
            final["status"],
            final["evidence"],
            final["steps"],
            Usage(final["tokens_in"], final["tokens_out"]),
        )
