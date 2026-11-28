import pytest

from sre_agent.tools import ToolArgError, ToolError
from sre_agent.tools.kube import kube_registry


class Runner:
    def __init__(self, out="ok", code=0):
        self.calls, self.out, self.code = [], out, code

    def __call__(self, cmd, timeout):
        self.calls.append((cmd, timeout))
        return self.code, self.out


def reg(runner):
    return kube_registry("/k/config", "kind-sre-agent", run=runner)


def test_every_command_names_the_kubeconfig_and_context_and_is_a_read_verb():
    r = Runner()
    t = reg(r)

    t.run("kube_get_pods", {"namespace": "demo"})
    t.run("kube_describe_pod", {"namespace": "demo", "name": "oom-1"})
    t.run("kube_pod_logs", {"namespace": "demo", "name": "oom-1", "previous": True, "tail": 50})

    for cmd, _ in r.calls:
        assert cmd[0] == "kubectl" and cmd[cmd.index("--context") + 1] == "kind-sre-agent"
        assert cmd[cmd.index("--kubeconfig") + 1] == "/k/config"
    assert [c[1] for c, _ in r.calls] == ["get", "describe", "logs"]
    assert "--previous" in r.calls[2][0] and "--tail=50" in r.calls[2][0]


@pytest.mark.parametrize("bad", ["x; rm -rf /", "a b", "--all-namespaces", "../x", "", "A" * 70])
def test_names_that_could_inject_flags_or_commands_are_rejected_before_running(bad):
    r = Runner()

    with pytest.raises(ToolArgError):
        reg(r).run("kube_describe_pod", {"namespace": "demo", "name": bad})

    assert r.calls == []


def test_there_is_no_write_tool():
    names = {s["name"] for s in reg(Runner()).specs()}

    assert names == {"kube_get_pods", "kube_describe_pod", "kube_pod_logs"}
    assert not any(reg(Runner()).is_write(n) for n in names)


def test_a_failing_kubectl_is_a_tool_error_with_its_message():
    with pytest.raises(ToolError, match="not found"):
        reg(Runner("Error from server (NotFound): pod not found", code=1)).run(
            "kube_get_pods", {"namespace": "nope"}
        )


def test_long_output_is_cut_and_says_so():
    out = reg(Runner("x" * 20_000)).run("kube_pod_logs", {"namespace": "d", "name": "p"})

    assert len(out) < 6000 and "truncated" in out


def test_empty_output_is_reported_not_returned_empty():
    assert reg(Runner("")).run("kube_get_pods", {"namespace": "d"}) == "no output"


def test_all_namespaces_can_be_listed_with_the_word_all():
    r = Runner()

    reg(r).run("kube_get_pods", {"namespace": "all"})

    assert "-A" in r.calls[0][0] and "-n" not in r.calls[0][0]


def test_a_missing_namespace_is_found_from_the_pod_name():
    outs = iter([(0, "demo"), (0, "fatal: config missing")])
    calls = []

    def run(cmd, timeout):
        calls.append(cmd)
        return next(outs)

    out = reg(run).run("kube_pod_logs", {"name": "crash-demo"})

    assert out == "fatal: config missing"
    assert "--field-selector=metadata.name=crash-demo" in calls[0] and "-A" in calls[0]
    assert calls[1][calls[1].index("-n") + 1] == "demo"


@pytest.mark.parametrize("found", ["", "demo prod"])
def test_an_unknown_or_ambiguous_pod_name_is_an_error_naming_the_options(found):
    with pytest.raises(ToolError, match="namespace"):
        reg(Runner(found)).run("kube_pod_logs", {"name": "crash-demo"})


def test_a_guessed_namespace_that_does_not_have_the_pod_falls_back_to_finding_it_by_name():
    outs = iter(
        [
            (1, 'Error from server (NotFound): pods "crash-demo" not found'),
            (0, "demo"),
            (0, "fatal"),
        ]
    )
    calls = []

    def run(cmd, timeout):
        calls.append(cmd)
        return next(outs)

    out = reg(run).run("kube_pod_logs", {"name": "crash-demo", "namespace": "default"})

    assert out == "fatal" and calls[2][calls[2].index("-n") + 1] == "demo"


def test_other_failures_are_not_retried():
    r = Runner("connection refused", code=1)

    with pytest.raises(ToolError, match="connection refused"):
        reg(r).run("kube_pod_logs", {"name": "p", "namespace": "demo"})

    assert len(r.calls) == 1


def test_kubectls_unable_to_retrieve_message_is_an_error_with_a_hint_not_evidence():
    with pytest.raises(ToolError, match="previous=false"):
        reg(Runner("unable to retrieve container logs for containerd://abc")).run(
            "kube_pod_logs", {"name": "p", "namespace": "demo", "previous": True}
        )


def test_empty_logs_point_to_describe_so_the_model_stops_retrying_logs():
    out = reg(Runner("")).run("kube_pod_logs", {"name": "p", "namespace": "demo"})

    assert "no log output" in out and "kube_describe_pod" in out
