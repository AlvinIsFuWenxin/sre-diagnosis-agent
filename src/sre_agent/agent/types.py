from dataclasses import dataclass, field
from typing import Any, Protocol

from sre_agent.llm import Message, Usage


@dataclass(frozen=True)
class Budget:
    max_steps: int = 8  # LLM calls
    max_tokens: int = 50_000  # input plus output, summed over the run


@dataclass(frozen=True)
class Evidence:
    tool: str
    args: dict[str, Any]
    result: str
    is_error: bool = False


@dataclass
class AgentResult:
    answer: str
    # answered | budget_exhausted | truncated | refused | declined | no_evidence
    status: str
    evidence: list[Evidence] = field(default_factory=list)
    steps: int = 0
    usage: Usage = field(default_factory=Usage)
    # Where the answer came from, set by GuardedAgent in the open policy: docs | tools | model
    source: str = ""


class AgentRunner(Protocol):
    """The seam between the hand-written loop (W6) and the LangGraph rewrite (W7)."""

    def run(self, question: str, history: list[Message] | None = None) -> AgentResult: ...
