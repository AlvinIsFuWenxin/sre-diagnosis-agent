"""Run the side reviewer over the recorded exchanges and write a report.

    uv run python -m sre_agent.review_cli                  # review what is new, write .data/review-report.md
    uv run python -m sre_agent.review_cli --watch 300      # keep doing that every 5 minutes
It shares the local model with the agent, so in watch mode it reviews a few exchanges per round.
"""

import argparse
import time
from pathlib import Path

from sre_agent.config import Settings
from sre_agent.interactions import InteractionLog
from sre_agent.llm import OllamaLLM
from sre_agent.reviewer import Reviewer, build_report


def main(argv: list[str] | None = None, *, llm=None) -> None:
    cfg = Settings()
    parser = argparse.ArgumentParser(description="Review recorded exchanges")
    parser.add_argument("--dir", type=Path, default=Path(cfg.log_dir))
    parser.add_argument("--file", default="interactions.jsonl")
    parser.add_argument("--limit", type=int, default=None, help="exchanges to review per round")
    parser.add_argument(
        "--watch", type=int, default=0, metavar="SECONDS", help="repeat every N seconds"
    )
    args = parser.parse_args(argv)

    log = InteractionLog(args.dir / args.file)
    reviewer = Reviewer(
        llm or OllamaLLM(cfg.llm_model, cfg.ollama_url), log, args.dir / "reviews.jsonl"
    )
    report = args.dir / "review-report.md"
    while True:
        done = reviewer.review_new(args.limit)
        report.write_text(build_report(log.interactions(), reviewer.reviews()), encoding="utf-8")
        print(f"reviewed {done} new exchanges; report: {report}", flush=True)
        if not args.watch:
            return
        time.sleep(args.watch)


if __name__ == "__main__":
    main()
