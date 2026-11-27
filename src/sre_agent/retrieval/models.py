from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Document:
    id: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Chunk:
    id: str  # "<doc id>#<index>"
    doc_id: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


def matches(chunk: Chunk, filters: dict[str, Any] | None) -> bool:
    return not filters or all(chunk.metadata.get(k) == v for k, v in filters.items())
