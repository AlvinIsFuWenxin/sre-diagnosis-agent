from collections import Counter
from dataclasses import dataclass


@dataclass
class JudgingAccuracy:
    exact: float  # share of explanations whose verdict matched the expected one
    wrong_passed: int  # wrong explanations judged "good": the harmful mistake for a tutor
    good_failed: int  # good explanations judged "wrong"
    confusion: Counter  # (expected, got) -> count


def judging_accuracy(rows: list[tuple[str, str]]) -> JudgingAccuracy:
    """rows are (expected verdict, verdict the tutor gave)."""
    confusion = Counter(rows)
    return JudgingAccuracy(
        exact=sum(e == g for e, g in rows) / len(rows) if rows else 0.0,
        wrong_passed=confusion[("wrong", "good")],
        good_failed=confusion[("good", "wrong")],
        confusion=confusion,
    )
