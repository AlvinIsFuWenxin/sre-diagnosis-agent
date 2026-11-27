from typing import Any, Protocol

from sre_agent.llm import LLMClient
from sre_agent.retrieval.embedding import Embedder
from sre_agent.retrieval.index import BM25Index, InMemoryVectorStore
from sre_agent.retrieval.models import Hit

MODES = ("vector", "keyword", "hybrid")


def rrf(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Reciprocal rank fusion: score = sum of 1 / (k + rank) over every ranking."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: -kv[1])


class Reranker(Protocol):
    def rerank(self, query: str, hits: list[Hit]) -> list[Hit]: ...


class HybridRetriever:
    def __init__(
        self,
        embedder: Embedder,
        store: InMemoryVectorStore,
        bm25: BM25Index,
        reranker: Reranker | None = None,
        min_vector_score: float | None = None,
    ) -> None:
        self._embedder, self._store, self._bm25, self._reranker = embedder, store, bm25, reranker
        # Relevance gate: if even the best vector hit scores below this, return nothing.
        # Applies to vector and hybrid search; the score is model specific (cosine).
        self._min_vector_score = min_vector_score

    def search(
        self,
        query: str,
        k: int = 5,
        mode: str = "hybrid",
        filters: dict[str, Any] | None = None,
        pool: int = 20,
    ) -> list[Hit]:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}, got {mode!r}")
        vector = (
            self._store.search(self._embedder.embed([query])[0], pool, filters)
            if mode in ("vector", "hybrid")
            else []
        )
        gated = self._min_vector_score is not None and mode != "keyword"
        if gated and (not vector or vector[0].score < self._min_vector_score):
            return []
        keyword = self._bm25.search(query, pool, filters) if mode in ("keyword", "hybrid") else []

        if mode == "hybrid":
            by_id = {h.chunk.id: h for h in [*keyword, *vector]}
            fused = rrf([[h.chunk.id for h in vector], [h.chunk.id for h in keyword]])
            hits = [Hit(by_id[cid].chunk, score) for cid, score in fused]
        else:
            hits = vector or keyword

        if self._reranker:
            hits = self._reranker.rerank(query, hits)
        return hits[:k]


def rewrite_query(llm: LLMClient, question: str) -> str:
    prompt = (
        "Rewrite this question as a short keyword search query for a Kubernetes and SRE "
        f"runbook index. Reply with the query only.\n\nQuestion: {question}"
    )
    return llm.complete([{"role": "user", "content": prompt}]).text.strip()
