from typing import Any

from sre_agent.guardrails.checks import detect_injection
from sre_agent.tools import ToolSource

WITHHELD = "[tool output withheld: possible prompt injection]"


class ScreenedTools:
    """Wraps a tool source; output that looks like an injection never reaches the model."""

    def __init__(self, inner: ToolSource) -> None:
        self._inner = inner

    def specs(self) -> list[dict[str, Any]]:
        return self._inner.specs()

    def run(self, name: str, raw_args: dict[str, Any]) -> str:
        out = self._inner.run(name, raw_args)
        return WITHHELD if detect_injection(out).flagged else out
