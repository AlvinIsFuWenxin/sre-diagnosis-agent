from dataclasses import dataclass


@dataclass(frozen=True)
class Separation:
    auc: float  # chance that a random answerable score beats a random unanswerable one
    threshold: float  # best cut: score >= threshold means "answerable"
    true_positive_rate: float  # answerable questions above the threshold
    true_negative_rate: float  # unanswerable questions below the threshold

    @property
    def balanced_accuracy(self) -> float:
        return (self.true_positive_rate + self.true_negative_rate) / 2


def separation(answerable: list[float], unanswerable: list[float]) -> Separation:
    """How well retrieval scores tell answerable questions from unanswerable ones."""
    if not answerable or not unanswerable:
        raise ValueError("need scores for both answerable and unanswerable questions")
    wins = sum((a > u) + 0.5 * (a == u) for a in answerable for u in unanswerable)
    auc = wins / (len(answerable) * len(unanswerable))

    best: Separation | None = None
    for t in sorted(set(answerable) | set(unanswerable)):
        tpr = sum(a >= t for a in answerable) / len(answerable)
        tnr = sum(u < t for u in unanswerable) / len(unanswerable)
        candidate = Separation(auc, t, tpr, tnr)
        if best is None or candidate.balanced_accuracy > best.balanced_accuracy:
            best = candidate
    assert best is not None
    return best
