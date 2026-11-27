import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sre_agent.retrieval import HybridRetriever
from sre_agent.retrieval.hybrid import MODES


@dataclass(frozen=True)
class GoldenCase:
    id: str
    question: str
    relevant: set[str]  # ids of documents that answer the question
    category: str = ""


@dataclass
class RetrievalReport:
    hit_rate: float
    mrr: float
    missed: list[str] = field(default_factory=list)


def _first_relevant_rank(ranked: list[str], relevant: set[str]) -> int | None:
    for rank, doc_id in enumerate(ranked, start=1):
        if doc_id in relevant:
            return rank
    return None


def hit_rate_at_k(ranked: dict[str, list[str]], relevant: dict[str, set[str]], k: int) -> float:
    if not ranked:
        return 0.0
    hits = sum(1 for cid, docs in ranked.items() if _first_relevant_rank(docs[:k], relevant[cid]))
    return hits / len(ranked)


def mrr(ranked: dict[str, list[str]], relevant: dict[str, set[str]]) -> float:
    if not ranked:
        return 0.0
    total = 0.0
    for cid, docs in ranked.items():
        rank = _first_relevant_rank(docs, relevant[cid])
        total += 1 / rank if rank else 0.0
    return total / len(ranked)


def evaluate_retrieval(
    retriever: HybridRetriever,
    cases: list[GoldenCase],
    k: int = 5,
    modes: tuple[str, ...] = MODES,
    filters: dict[str, Any] | None = None,
) -> dict[str, RetrievalReport]:
    """Score each retrieval mode on the same cases, looking only at the top k chunks.

    filters restrict every search to chunks whose metadata matches (for example one domain).
    """
    relevant = {c.id: c.relevant for c in cases}
    reports = {}
    for mode in modes:
        ranked: dict[str, list[str]] = {}
        for case in cases:
            doc_ids = [
                h.chunk.doc_id
                for h in retriever.search(case.question, k=k, mode=mode, filters=filters)
            ]
            ranked[case.id] = list(dict.fromkeys(doc_ids))  # dedupe, keep order
        reports[mode] = RetrievalReport(
            hit_rate_at_k(ranked, relevant, k),
            mrr(ranked, relevant),
            [cid for cid, docs in ranked.items() if not _first_relevant_rank(docs, relevant[cid])],
        )
    return reports


def format_table(reports: dict[str, RetrievalReport], k: int) -> str:
    lines = [f"| mode | hit@{k} | MRR |", "|---|---|---|"]
    lines += [f"| {mode} | {r.hit_rate:.2f} | {r.mrr:.2f} |" for mode, r in reports.items()]
    return "\n".join(lines)


def load_golden(path: Path) -> list[GoldenCase]:
    cases = []
    for line in Path(path).read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            cases.append(
                GoldenCase(
                    row["id"], row["question"], set(row["relevant"]), row.get("category", "")
                )
            )
    return cases
