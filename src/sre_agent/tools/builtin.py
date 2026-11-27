import json
from typing import Literal

from pydantic import BaseModel, Field

from sre_agent.tools.registry import Tool, ToolRegistry

# Original one-line summaries (public-data rule: no copied text).
_DOCS = {
    "oomkilled": "OOMKilled: the container exceeded its memory limit and the kernel killed it. "
    "Check the limit against real usage, then look for leaks or raise the limit.",
    "crashloopbackoff": "CrashLoopBackOff: the container keeps exiting and kubelet delays each "
    "restart. Read the previous container's logs and its exit code first.",
    "imagepullbackoff": "ImagePullBackOff: the image could not be pulled. Check the image name, "
    "tag, registry reachability and pull credentials.",
}


class QueryMetricsArgs(BaseModel):
    service: str = Field(min_length=1, description="Service name, e.g. checkout")
    metric: Literal["error_rate", "latency_p99", "cpu"]
    window_minutes: int = Field(default=15, ge=1, le=1440)


class LookupDocsArgs(BaseModel):
    topic: str = Field(min_length=1, description="Topic keyword, e.g. OOMKilled")


def _query_metrics(args: QueryMetricsArgs) -> str:
    # Mock: deterministic value derived from the inputs; real queries come later.
    seed = sum(ord(c) for c in args.service + args.metric)
    value = round((seed % 1000) / 10, 1)
    return json.dumps(
        {
            "service": args.service,
            "metric": args.metric,
            "window_minutes": args.window_minutes,
            "value": value,
        }
    )


def _lookup_docs(args: LookupDocsArgs) -> str:
    return _DOCS.get(args.topic.strip().lower(), f"no doc found for '{args.topic}'")


def default_registry(names: set[str] | None = None) -> ToolRegistry:
    """The built-in mock tools; pass names to keep only some of them."""
    tools = [
        Tool(
            "query_metrics",
            "Read a service metric over a recent window (mocked data).",
            QueryMetricsArgs,
            _query_metrics,
        ),
        Tool(
            "lookup_docs",
            "Look up a short runbook summary for a Kubernetes failure topic.",
            LookupDocsArgs,
            _lookup_docs,
        ),
    ]
    registry = ToolRegistry()
    for tool in tools:
        if names is None or tool.name in names:
            registry.register(tool)
    return registry
