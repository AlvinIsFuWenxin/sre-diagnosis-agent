from dataclasses import dataclass
from pathlib import Path

from sre_agent.retrieval.chunking import chunk_document
from sre_agent.retrieval.embedding import Embedder
from sre_agent.retrieval.models import Chunk, Document


@dataclass
class IngestReport:
    documents: int
    chunks: list[Chunk]  # also needed to build the BM25 index


def load_documents(root: Path, suffixes: tuple[str, ...] = (".md", ".txt")) -> list[Document]:
    """Read text files under root; id is the relative path without suffix. Skips empty files."""
    root = Path(root)
    docs = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix not in suffixes:
            continue
        text = path.read_text(encoding="utf-8")
        if not text.strip():
            continue
        rel = path.relative_to(root)
        title = next((ln[2:].strip() for ln in text.splitlines() if ln.startswith("# ")), path.stem)
        docs.append(
            Document(
                rel.with_suffix("").as_posix(), text, {"source": rel.as_posix(), "title": title}
            )
        )
    return docs


def ingest(
    documents: list[Document],
    embedder: Embedder,
    store,
    *,
    max_chars: int = 800,
    overlap: int = 100,
    batch_size: int = 32,
) -> IngestReport:
    chunks = [c for d in documents for c in chunk_document(d, max_chars=max_chars, overlap=overlap)]
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        store.add(batch, embedder.embed([c.text for c in batch]))
    return IngestReport(len(documents), chunks)
