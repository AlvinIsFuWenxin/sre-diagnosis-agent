from dataclasses import dataclass, field
from typing import Any, Protocol

Message = dict[str, Any]


class LLMError(Exception):
    pass


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.input_tokens + other.input_tokens, self.output_tokens + other.output_tokens
        )


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class LLMResponse:
    # content mirrors Anthropic content blocks so it can be replayed as an assistant message.
    content: list[dict[str, Any]]
    usage: Usage = field(default_factory=Usage)
    stop_reason: str = "end_turn"

    @property
    def text(self) -> str:
        return "".join(b["text"] for b in self.content if b["type"] == "text")

    @property
    def tool_calls(self) -> list[ToolCall]:
        return [
            ToolCall(b["id"], b["name"], b["input"])
            for b in self.content
            if b["type"] == "tool_use"
        ]


class LLMClient(Protocol):
    def complete(
        self,
        messages: list[Message],
        *,
        system: str | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse: ...


@dataclass
class UsageLog:
    entries: list[Usage] = field(default_factory=list)

    @property
    def total(self) -> Usage:
        return sum(self.entries, Usage())


class LoggedLLM:
    """Wraps any LLMClient and records token usage per call."""

    def __init__(self, inner: LLMClient, log: UsageLog) -> None:
        self._inner = inner
        self.log = log

    def complete(self, messages, *, system=None, tools=None) -> LLMResponse:
        reply = self._inner.complete(messages, system=system, tools=tools)
        self.log.entries.append(reply.usage)
        return reply
