import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from sre_agent.llm import LLMClient, LLMResponse, Message
from sre_agent.retrieval import Hit, HybridRetriever


@dataclass
class Span:
    id: int
    name: str
    parent_id: int | None
    attributes: dict[str, Any] = field(default_factory=dict)
    status: str = "ok"
    error: str = ""
    duration_ms: float = 0.0


class InMemoryTracer:
    """Collects spans in memory; a Langfuse exporter can replace it without touching callers."""

    def __init__(self) -> None:
        self.spans: list[Span] = []
        self._stack: list[Span] = []

    @contextmanager
    def span(self, name: str, **attributes: Any) -> Iterator[Span]:
        parent = self._stack[-1].id if self._stack else None
        span = Span(len(self.spans) + 1, name, parent, dict(attributes))
        self.spans.append(span)
        self._stack.append(span)
        start = time.perf_counter()
        try:
            yield span
        except Exception as err:
            span.status, span.error = "error", str(err)
            raise
        finally:
            span.duration_ms = (time.perf_counter() - start) * 1000
            self._stack.pop()


class TracedLLM:
    def __init__(self, inner: LLMClient, tracer: InMemoryTracer) -> None:
        self._inner, self._tracer = inner, tracer

    def complete(self, messages: list[Message], *, system=None, tools=None) -> LLMResponse:
        with self._tracer.span("llm.complete") as span:
            reply = self._inner.complete(messages, system=system, tools=tools)
            span.attributes.update(
                input_tokens=reply.usage.input_tokens,
                output_tokens=reply.usage.output_tokens,
                stop_reason=reply.stop_reason,
            )
            return reply


class TracedTools:
    def __init__(self, inner, tracer: InMemoryTracer) -> None:
        self._inner, self._tracer = inner, tracer

    def specs(self) -> list[dict[str, Any]]:
        return self._inner.specs()

    def run(self, name: str, raw_args: dict[str, Any]) -> str:
        with self._tracer.span("tool.run", tool=name):
            return self._inner.run(name, raw_args)


class TracedRetriever:
    def __init__(self, inner: HybridRetriever, tracer: InMemoryTracer) -> None:
        self._inner, self._tracer = inner, tracer

    def search(self, query: str, k: int = 5, mode: str = "hybrid", **kwargs: Any) -> list[Hit]:
        with self._tracer.span("retrieval.search", mode=mode, k=k) as span:
            hits = self._inner.search(query, k=k, mode=mode, **kwargs)
            span.attributes["hits"] = len(hits)
            return hits


class TracedAgent:
    """Wraps an AgentRunner in a root span, so the model, tool and search spans hang under it.

    Only the outcome is recorded (status, steps, tokens), not the question or the answer.
    """

    def __init__(self, inner, tracer: InMemoryTracer) -> None:
        self._inner, self._tracer = inner, tracer

    def run(self, question: str, history=None):
        with self._tracer.span("agent.run") as span:
            result = self._inner.run(question, history)
            span.attributes.update(
                status=result.status,
                steps=result.steps,
                tokens_total=result.usage.input_tokens + result.usage.output_tokens,
            )
            return result
