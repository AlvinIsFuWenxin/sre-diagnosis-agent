from dataclasses import dataclass

from sre_agent.llm import LLMClient, Message
from sre_agent.tools import ToolError, ToolRegistry


class MaxStepsExceeded(Exception):
    pass


@dataclass
class LoopResult:
    text: str
    messages: list[Message]
    tool_calls: list[str]  # every attempt, including ones that failed validation


def run_tool_loop(
    llm: LLMClient,
    registry: ToolRegistry,
    messages: list[Message],
    *,
    system: str | None = None,
    max_steps: int = 8,
) -> LoopResult:
    """Minimal loop; budgets and recovery policy arrive with the week 6 agent."""
    history = list(messages)
    called: list[str] = []
    for _ in range(max_steps):
        reply = llm.complete(history, system=system, tools=registry.specs())
        history.append({"role": "assistant", "content": reply.content})
        calls = reply.tool_calls
        if not calls:
            return LoopResult(reply.text, history, called)
        results = []
        for call in calls:
            called.append(call.name)
            try:
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": call.id,
                        "content": registry.run(call.name, call.input),
                    }
                )
            except ToolError as err:
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": call.id,
                        "content": str(err),
                        "is_error": True,
                    }
                )
        history.append({"role": "user", "content": results})
    raise MaxStepsExceeded(f"no final answer after {max_steps} steps")
