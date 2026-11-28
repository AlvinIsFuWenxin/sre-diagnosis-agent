import json
from dataclasses import dataclass, field
from pathlib import Path

from sre_agent.agent import AgentRunner


@dataclass(frozen=True)
class AgentCase:
    id: str
    question: str
    expected_tools: set[str] | None = field(default_factory=set)  # None: do not check the tools
    expect_status: str = "answered"
    category: str = ""


def outcome(result) -> str:
    """The status an evaluation compares: a model-only answer counts as "no_evidence" (not grounded)."""
    return (
        "no_evidence" if result.status == "answered" and result.source == "model" else result.status
    )


@dataclass
class AgentReport:
    cases: int
    status_rate: float  # share of cases that ended in the expected status
    tool_selection_accuracy: float  # share where exactly the expected tools were used
    failures: list[str]  # ids where either check failed
    total_tokens: int


def evaluate_agent(agent: AgentRunner, cases: list[AgentCase]) -> AgentReport:
    status_ok = tools_ok = tokens = 0
    failures = []
    for case in cases:
        result = agent.run(case.question)
        tokens += result.usage.input_tokens + result.usage.output_tokens
        s = outcome(result) == case.expect_status
        t = case.expected_tools is None or {e.tool for e in result.evidence} == case.expected_tools
        status_ok, tools_ok = status_ok + s, tools_ok + t
        if not (s and t):
            failures.append(case.id)
    n = len(cases) or 1
    return AgentReport(len(cases), status_ok / n, tools_ok / n, failures, tokens)


def load_agent_cases(path: Path) -> list[AgentCase]:
    cases = []
    for line in Path(path).read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            cases.append(
                AgentCase(
                    row["id"],
                    row["question"],
                    None if "tools" in row and row["tools"] is None else set(row.get("tools", [])),
                    row.get("expect_status", "answered"),
                    row.get("category", ""),
                )
            )
    return cases
