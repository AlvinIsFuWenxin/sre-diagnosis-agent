"""Can the local model judge explanations? Runs the tutor on examples/golden_tutor.jsonl.

    uv run python -m sre_agent.tutor_eval [--golden examples/golden_tutor.jsonl]
Needs the compose services, Ollama and SRE_AGENT_AGENT_TABLE.
"""

import argparse
import json
from pathlib import Path

from sre_agent.config import Settings
from sre_agent.tutor import ProgressStore, judging_accuracy
from sre_agent.wiring import build_tutor_factory


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Measure the tutor's judging on a golden set")
    parser.add_argument("--golden", type=Path, default=Path("examples/golden_tutor.jsonl"))
    args = parser.parse_args(argv)
    cfg = Settings()
    if not cfg.agent_table:
        parser.error("SRE_AGENT_AGENT_TABLE is empty; set it to an ingested table")
    make = build_tutor_factory(cfg)
    cases = [json.loads(line) for line in args.golden.read_text().splitlines() if line.strip()]

    rows, detail = [], []
    for c in cases:
        _, reply = make(ProgressStore()).turn({"concept": c["concept"]}, "eval", c["explanation"])
        got = reply.verdict or reply.kind
        rows.append((c["expected"], got))
        detail.append((c["id"], c["expected"], got))

    print("| id | expected | tutor said |\n|---|---|---|")
    for cid, expected, got in detail:
        print(f"| {cid} | {expected} | {got}{'' if expected == got else '  <- differs'} |")
    r = judging_accuracy(rows)
    print(
        f"\nexact match: {r.exact:.0%} ({sum(e == g for e, g in rows)} of {len(rows)}); "
        f"wrong explanations judged good: {r.wrong_passed}; good judged wrong: {r.good_failed}"
    )


if __name__ == "__main__":
    main()
