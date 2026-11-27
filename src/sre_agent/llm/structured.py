import json

from pydantic import BaseModel, ValidationError

from sre_agent.llm.base import LLMClient, Message
from sre_agent.validation import format_validation_error


class StructuredOutputError(Exception):
    pass


def generate_structured[T: BaseModel](
    llm: LLMClient,
    messages: list[Message],
    model_cls: type[T],
    *,
    system: str | None = None,
    max_retries: int = 1,
) -> T:
    """Ask for JSON matching model_cls; on a validation error, feed it back and retry."""
    history = list(messages)
    for attempt in range(max_retries + 1):
        reply = llm.complete(history, system=system)
        try:
            return model_cls.model_validate_json(reply.text)
        except ValidationError as err:
            problem = format_validation_error(err)
            if attempt == max_retries:
                raise StructuredOutputError(problem) from err
            history.append({"role": "assistant", "content": reply.content})
            history.append(
                {
                    "role": "user",
                    "content": f"Your reply failed validation: {problem}. "
                    "Reply again with only valid JSON that matches this JSON schema: "
                    f"{json.dumps(model_cls.model_json_schema())}",
                }
            )
    raise AssertionError("unreachable")
