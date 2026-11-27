from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from sre_agent.validation import format_validation_error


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


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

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
