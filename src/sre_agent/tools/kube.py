"""Read-only Kubernetes tools: get pods, describe a pod, read its logs. Only against one named kubeconfig and context."""

import subprocess
from collections.abc import Callable

from pydantic import BaseModel, Field

from sre_agent.tools.registry import Tool, ToolError, ToolRegistry

Run = Callable[[list[str], float], tuple[int, str]]
NAME = r"^[a-z0-9]([-a-z0-9.]{0,61}[a-z0-9])?$"  # a Kubernetes name: no spaces, no leading dash
MAX_CHARS = 4000
TIMEOUT = 20.0


class Namespaced(BaseModel):
    namespace: str = Field(
        default="all", pattern=NAME, description="Namespace, or 'all' for every namespace"
    )


class PodRef(BaseModel):
    name: str = Field(pattern=NAME, description="Pod name")
    namespace: str = Field(
        default="",
        pattern=r"^([a-z0-9]([-a-z0-9.]{0,61}[a-z0-9])?)?$",
        description="Namespace of the pod; if unknown call kube_get_pods first",
    )


class LogArgs(PodRef):
    previous: bool = Field(default=False, description="Logs of the previous (crashed) container")
    tail: int = Field(default=50, ge=1, le=200, description="Last N lines")


def _subprocess_run(cmd: list[str], timeout: float) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return 124, f"kubectl timed out after {timeout:.0f}s"
    return p.returncode, (p.stdout if p.returncode == 0 else p.stderr or p.stdout)


def kube_registry(kubeconfig: str, context: str, run: Run = _subprocess_run) -> ToolRegistry:
    base = ["kubectl", "--kubeconfig", kubeconfig, "--context", context]

    def where(namespace: str, pod: str = "") -> list[str]:
        if namespace == "all":
            return ["-A"]
        return ["-n", namespace or find_namespace(pod)]

    def find_namespace(pod: str) -> str:
        cmd = ["kubectl", "get", "pods", *base[1:], "-A", f"--field-selector=metadata.name={pod}"]
        code, out = run([*cmd, "-o", "jsonpath={.items[*].metadata.namespace}"], TIMEOUT)
        found = out.split() if code == 0 else []
        if len(found) != 1:
            raise ToolError(
                f"namespace is required: pod {pod} was found in {found or 'no namespace'}"
            )
        return found[0]

    def pod_call(verb: list[str], a: PodRef, *extra: str) -> str:
        # The model often guesses "default"; if the pod is not there, look it up by name once.
        try:
            return call(*verb, a.name, *where(a.namespace, a.name), *extra)
        except ToolError as err:
            if "NotFound" not in str(err) or not a.namespace:
                raise
            return call(*verb, a.name, *where("", a.name), *extra)

    def call(*verb_args: str) -> str:
        code, out = run([*base[:1], verb_args[0], *base[1:], *verb_args[1:]], TIMEOUT)
        if code != 0:
            raise ToolError(f"kubectl failed: {out.strip()[:500]}")
        out = out.strip()
        if out.startswith("unable to retrieve container logs"):  # exit 0, but not logs
            raise ToolError("no logs for that container; retry with previous=false")
        if not out:
            if verb_args[0] == "logs":
                return "no log output: the container printed nothing; see kube_describe_pod for why it stopped"
            return "no output"
        if len(out) > MAX_CHARS:
            return out[:MAX_CHARS] + f"\n... (truncated, {len(out)} characters)"
        return out

    reg = ToolRegistry()
    reg.register(
        Tool(
            "kube_get_pods",
            "List pods in a namespace of the local cluster with status and restart counts.",
            Namespaced,
            lambda a: call("get", "pods", *where(a.namespace), "-o", "wide"),
        )
    )
    reg.register(
        Tool(
            "kube_describe_pod",
            "Describe a pod: state, last termination reason and exit code, limits, events.",
            PodRef,
            lambda a: pod_call(["describe", "pod"], a),
        )
    )
    reg.register(
        Tool(
            "kube_pod_logs",
            "Read the last lines of a pod's logs (optionally the previous container's).",
            LogArgs,
            lambda a: pod_call(
                ["logs"], a, f"--tail={a.tail}", *(["--previous"] if a.previous else [])
            ),
        )
    )
    return reg
