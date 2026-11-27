import math
from collections import Counter
from typing import Any

from sre_agent.retrieval.embedding import tokenize
from sre_agent.retrieval.models import Chunk, Hit, matches


class InMemoryVectorStore:
    """Cosine search with metadata equality filters; the pgvector store replaces it later."""

    def __init__(self) -> None:
        self._items: list[tuple[Chunk, list[float]]] = []

    def add(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("chunks and vectors must have the same length")
        self._items.extend(zip(chunks, vectors, strict=True))

    def search(
        self, query_vec: list[float], k: int, filters: dict[str, Any] | None = None
    ) -> list[Hit]:
        qn = math.sqrt(sum(x * x for x in query_vec))
        hits = []
        for chunk, vec in self._items:
            if not matches(chunk, filters):
                continue
            vn = math.sqrt(sum(x * x for x in vec))
            dot = sum(a * b for a, b in zip(query_vec, vec, strict=True))
            hits.append(Hit(chunk, dot / (qn * vn) if qn and vn else 0.0))
        return sorted(hits, key=lambda h: -h.score)[:k]


class BM25Index:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self._chunks = chunks
        self._k1, self._b = k1, b
        self._tf = [Counter(tokenize(c.text)) for c in chunks]
        self._len = [sum(tf.values()) for tf in self._tf]
        self._avg = (sum(self._len) / len(chunks)) if chunks else 0.0
        self._df: Counter[str] = Counter()
        for tf in self._tf:
            self._df.update(tf.keys())

    def search(self, query: str, k: int, filters: dict[str, Any] | None = None) -> list[Hit]:
        n = len(self._chunks)
        terms = set(tokenize(query))
        hits = []
        for chunk, tf, length in zip(self._chunks, self._tf, self._len, strict=True):
            if not matches(chunk, filters):
                continue
            score = 0.0
            for term in terms:
                if term not in tf:
                    continue
                df = self._df[term]
                idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
                norm = tf[term] + self._k1 * (1 - self._b + self._b * length / self._avg)
                score += idf * tf[term] * (self._k1 + 1) / norm
            if score > 0:
                hits.append(Hit(chunk, score))
        return sorted(hits, key=lambda h: -h.score)[:k]
