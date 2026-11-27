from collections.abc import Callable
from typing import Any

from sre_agent.tools import ToolError, ToolRegistry

Approver = Callable[[str, dict[str, Any]], bool]


class ApprovalDenied(ToolError):
    pass


class GuardedRegistry:
    """Same interface as ToolRegistry, but write tools need an approver's yes first."""

    def __init__(self, inner: ToolRegistry, approver: Approver) -> None:
        self._inner, self._approver = inner, approver

    def specs(self) -> list[dict[str, Any]]:
        return self._inner.specs()

    def run(self, name: str, raw_args: dict[str, Any]) -> str:
        if self._inner.is_write(name) and not self._approver(name, raw_args):
            raise ApprovalDenied(f"approval denied for {name}")
        return self._inner.run(name, raw_args)
