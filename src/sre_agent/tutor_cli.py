"""Practise a concept in the terminal with the Feynman tutor (the API must be running):

    uv run uvicorn sre_agent.main:app          # in another terminal
    uv run python -m sre_agent.tutor_cli --learner alvin

Type a concept first, then explain it in your own words. 'next concept' switches, q quits.
"""

import argparse
import uuid
from collections.abc import Callable

from sre_agent.voice import ApiTeach


def main(
    argv: list[str] | None = None,
    *,
    teach: Callable[[str], dict] | None = None,
    input_fn: Callable[[str], str] = input,
    out: Callable[..., None] = print,
) -> int:
    parser = argparse.ArgumentParser(description="Feynman tutor in the terminal")
    parser.add_argument("--api", default="http://127.0.0.1:8000")
    parser.add_argument("--learner", default=None)
    parser.add_argument("--topic", default=None)
    args = parser.parse_args(argv)
    session = f"tutor-{uuid.uuid4().hex[:8]}"
    teach = teach or ApiTeach(args.api, session, args.learner, args.topic)

    out("Name a concept you want to practise. q quits.")
    turns = 0
    while True:
        try:
            text = input_fn("> ").strip()
        except EOFError:
            break
        if text.lower() in {"q", "quit"}:
            break
        if not text:
            continue
        reply = teach(text)
        out(f"\n{reply['answer']}\n")
        turns += 1
    return turns


if __name__ == "__main__":
    main()
