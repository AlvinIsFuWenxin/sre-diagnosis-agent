"""Ingest a directory of .md/.txt files: uv run python -m sre_agent.ingest_cli <directory>"""

import argparse
from pathlib import Path

from sre_agent.config import Settings
from sre_agent.retrieval import (
    IngestReport,
    OllamaEmbedder,
    PgVectorStore,
    ingest,
    load_documents,
)


def main(argv: list[str] | None = None, *, embedder=None, store=None) -> IngestReport:
    parser = argparse.ArgumentParser(description="Embed documents into pgvector")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--table", default="chunks")
    args = parser.parse_args(argv)
    if not args.directory.is_dir():
        parser.error(f"not a directory: {args.directory}")

    cfg = Settings()
    embedder = embedder or OllamaEmbedder(cfg.ollama_url, cfg.embedding_model)
    if store is None:
        store = PgVectorStore(cfg.database_url, args.table, dim=cfg.embedding_dim)
        store.init_schema()
    report = ingest(load_documents(args.directory), embedder, store)
    print(f"ingested {report.documents} documents, {len(report.chunks)} chunks")
    return report


if __name__ == "__main__":
    main()
