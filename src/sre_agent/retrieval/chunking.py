import re

from sre_agent.retrieval.models import Chunk, Document


def _hard_split(text: str, max_chars: int, overlap: int) -> list[str]:
    step = max_chars - overlap
    pieces = []
    for start in range(0, len(text), step):
        pieces.append(text[start : start + max_chars])
        if start + max_chars >= len(text):
            break
    return pieces


def chunk_document(doc: Document, *, max_chars: int = 800, overlap: int = 100) -> list[Chunk]:
    """Pack paragraphs into chunks up to max_chars; split an oversized paragraph with overlap."""
    pieces: list[str] = []
    for para in re.split(r"\n\s*\n", doc.text):
        para = para.strip()
        if not para:
            continue
        pieces.extend([para] if len(para) <= max_chars else _hard_split(para, max_chars, overlap))

    texts: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + 2 + len(piece) <= max_chars:
            current += "\n\n" + piece
        else:
            if current:
                texts.append(current)
            current = piece
    if current:
        texts.append(current)

    return [
        Chunk(f"{doc.id}#{i}", doc.id, text, dict(doc.metadata)) for i, text in enumerate(texts)
    ]
