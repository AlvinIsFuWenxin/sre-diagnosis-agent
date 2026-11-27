from typing import Any

from sre_agent.llm.base import LLMResponse, Message, Usage


def text_response(text: str, usage: Usage | None = None) -> LLMResponse:
    return LLMResponse([{"type": "text", "text": text}], usage or Usage())


def tool_use_response(
    id: str, name: str, input: dict[str, Any], usage: Usage | None = None
) -> LLMResponse:
    block = {"type": "tool_use", "id": id, "name": name, "input": input}
    return LLMResponse([block], usage or Usage(), stop_reason="tool_use")


class FakeLLM:
    """Replays a scripted list of responses and records every call; no network."""

    def __init__(self, script: list[LLMResponse]) -> None:
        self._script = list(script)
        self.calls: list[dict[str, Any]] = []

    def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        # Snapshot messages: callers keep appending to the same list.
        self.calls.append({"messages": list(messages), "system": system, "tools": tools})
        if not self._script:
            raise RuntimeError("FakeLLM script exhausted")
        return self._script.pop(0)
