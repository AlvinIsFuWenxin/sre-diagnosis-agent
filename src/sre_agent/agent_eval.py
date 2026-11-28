"""Run the real default agent (build_agent) over an agent golden file and print each outcome.

    uv run python -m sre_agent.agent_eval --golden examples/golden_sre_agent.jsonl
Needs the compose services, Ollama, and SRE_AGENT_AGENT_TABLE set (for example in .env).
"""

import argparse
from pathlib import Path

from sre_agent.config import Settings
from sre_agent.eval import evaluate_agent, load_agent_cases
from sre_agent.eval.agent import outcome
from sre_agent.local_eval import Recorder
from sre_agent.wiring import build_agent


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Evaluate the default agent on a golden file")
    parser.add_argument("--golden", type=Path, required=True)
    args = parser.parse_args(argv)

    cfg = Settings()
    if not cfg.agent_table:
        parser.error("SRE_AGENT_AGENT_TABLE is empty; set it to an ingested table")
    cases = load_agent_cases(args.golden)
    agent = Recorder(build_agent(cfg))
    report = evaluate_agent(agent, cases)

    print(
        f"{len(cases)} questions, model {cfg.llm_model}, table {cfg.agent_table}, gate {cfg.agent_min_vector_score}\n"
    )
    print("| id | category | expected | got | source | tools used | tokens | seconds |")
    print("|---|---|---|---|---|---|---|---|")
    for case, (_, res, secs) in zip(cases, agent.rows, strict=True):
        used = sorted({e.tool for e in res.evidence if not e.is_error}) or "-"
        got = outcome(res)
        mark = "" if got == case.expect_status else "  <- differs"
        tokens = res.usage.input_tokens + res.usage.output_tokens
        print(
            f"| {case.id} | {case.category} | {case.expect_status} | {got}{mark} | {res.source or '-'} | {used} | {tokens} | {secs:.0f} |"
        )
    print(
        f"\nstatus as expected: {report.status_rate:.2f} ({round(report.status_rate * len(cases))} of {len(cases)}); failures: {report.failures or 'none'}"
    )
    print("\nAnswers that differ from the expectation:")
    for case, (_, res, _) in zip(cases, agent.rows, strict=True):
        if outcome(res) != case.expect_status:
            print(
                f"- {case.id} [{outcome(res)}/{res.source or '-'}] {case.question!r}\n    {res.answer[:260]!r}"
            )


if __name__ == "__main__":
    main()
