from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

# Days until the next review after 1, 2, 3 ... good answers in a row (a simple Leitner schedule).
INTERVALS_DAYS = (1, 3, 7, 14, 30)


@dataclass
class Progress:
    concept: str
    next_review: datetime
    streak: int = 0
    attempts: int = 0
    last_verdict: str = ""


class ProgressStore:
    """What each learner has practised, when to review it, and which questions found no material."""

    def __init__(self) -> None:
        self._learners: dict[str, dict[str, Any]] = {}

    def _entry(self, learner: str) -> dict[str, Any]:
        return self._learners.setdefault(learner, {"concepts": {}, "gaps": []})

    def record(self, learner: str, concept: str, verdict: str, now: datetime) -> Progress:
        concepts = self._entry(learner)["concepts"]
        p = concepts.get(concept) or Progress(concept, now)
        p.attempts += 1
        p.last_verdict = verdict
        if verdict == "good":
            p.streak += 1
            p.next_review = now + timedelta(
                days=INTERVALS_DAYS[min(p.streak - 1, len(INTERVALS_DAYS) - 1)]
            )
        else:
            p.streak = 0
            p.next_review = now + (
                timedelta(days=1) if verdict == "partial" else timedelta(minutes=10)
            )
        concepts[concept] = p
        return p

    def progress(self, learner: str, concept: str) -> Progress | None:
        return self._entry(learner)["concepts"].get(concept)

    def due(self, learner: str, now: datetime) -> list[str]:
        items = [p for p in self._entry(learner)["concepts"].values() if p.next_review <= now]
        return [p.concept for p in sorted(items, key=lambda p: p.next_review)]

    def log_gap(self, learner: str, concept: str, now: datetime) -> None:
        self._entry(learner)["gaps"].append({"concept": concept, "at": now.isoformat()})

    def gaps(self, learner: str) -> list[dict[str, str]]:
        return list(self._entry(learner)["gaps"])

    def to_state(self, learner: str) -> dict[str, Any]:
        e = self._entry(learner)
        return {
            "learner": learner,
            "gaps": list(e["gaps"]),
            "concepts": {
                name: {**vars(p), "next_review": p.next_review.isoformat()}
                for name, p in e["concepts"].items()
            },
        }

    @classmethod
    def from_state(cls, state: dict[str, Any] | None) -> "ProgressStore":
        store = cls()
        if state:
            entry = store._entry(state["learner"])
            entry["gaps"] = list(state.get("gaps", []))
            for name, d in state.get("concepts", {}).items():
                d = dict(d)
                d["next_review"] = datetime.fromisoformat(d["next_review"]).astimezone(UTC)
                entry["concepts"][name] = Progress(**d)
        return store
