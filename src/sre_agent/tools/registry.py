from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from sre_agent.validation import format_validation_error

EMPTY_RESULTS = ("no results", "no output", "no log output")


def is_empty_result(text: str) -> bool:
    """A tool answered, but with nothing: that is not evidence."""
    return text.strip().lower().startswith(EMPTY_RESULTS)


class ToolError(Exception):
    pass


class ToolArgError(ToolError):
    """Arguments failed validation; the message is safe to feed back to the model."""


class UnknownToolError(ToolError):
    pass


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args_model: type[BaseModel]
    func: Callable[[Any], str]
    writes: bool = False  # write tools need approval (see guardrails)


class ToolSource(Protocol):
    """What the tool loop needs; ToolRegistry and GuardedRegistry both fit."""

    def specs(self) -> list[dict[str, Any]]: ...

    def run(self, name: str, raw_args: dict[str, Any]) -> str: ...


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def tools(self) -> list[Tool]:
        return list(self._tools.values())

    def is_write(self, name: str) -> bool:
        tool = self._tools.get(name)
        return tool is not None and tool.writes

    def specs(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": t.args_model.model_json_schema(),
            }
            for t in self._tools.values()
        ]

    def run(self, name: str, raw_args: dict[str, Any]) -> str:
        tool = self._tools.get(name)
        if tool is None:
            raise UnknownToolError(f"unknown tool: {name}")
        try:
            args = tool.args_model.model_validate(raw_args)
        except ValidationError as err:
            raise ToolArgError(
                f"invalid arguments for {name}: {format_validation_error(err)}"
            ) from err
        return tool.func(args)
