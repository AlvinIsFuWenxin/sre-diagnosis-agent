"""Send spans to Langfuse while they happen (so durations and parent/child links are real).

The langfuse package is optional (uv sync --extra langfuse) and imported only when no client
is given. Question and answer texts are not sent, only names, timings, statuses and token counts.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sre_agent.observability.tracing import InMemoryTracer, Span

_TYPES = {"llm.": "generation", "tool.": "tool", "retrieval.": "retriever", "agent.": "agent"}


def observation_type(name: str) -> str:
    for prefix, kind in _TYPES.items():
        if name.startswith(prefix):
            return kind
    return "span"


class LangfuseTracer(InMemoryTracer):
    """InMemoryTracer that also opens a Langfuse observation for every span."""

    def __init__(
        self,
        client: Any = None,
        *,
        public_key: str = "",
        secret_key: str = "",
        host: str = "",
    ) -> None:
        super().__init__()
        if client is None:
            from langfuse import Langfuse

            client = Langfuse(public_key=public_key, secret_key=secret_key, base_url=host or None)
        self._client = client

    @contextmanager
    def span(self, name: str, **attributes: Any) -> Iterator[Span]:
        kind = observation_type(name)
        with self._client.start_as_current_observation(name=name, as_type=kind) as obs:
            current: Span | None = None
            try:
                with super().span(name, **attributes) as current:
                    yield current
            except Exception as err:
                self._finish(obs, kind, current, err)
                raise
            else:
                self._finish(obs, kind, current, None)

    @staticmethod
    def _finish(obs: Any, kind: str, span: Span | None, error: Exception | None) -> None:
        attrs = dict(span.attributes) if span else {}
        update: dict[str, Any] = {"metadata": attrs}
        if kind == "generation" and "input_tokens" in attrs:
            update["usage_details"] = {
                "input": attrs["input_tokens"],
                "output": attrs.get("output_tokens", 0),
            }
        if error is not None:
            update.update(level="ERROR", status_message=str(error))
        obs.update(**update)

    def flush(self) -> None:
        self._client.flush()
