"""Ingest .md/.txt files, or Hugo docs with --format hugo:
uv run python -m sre_agent.ingest_cli <directory> [--format hugo --subdir A --url-base URL]
"""

import argparse
from dataclasses import replace
from pathlib import Path

from sre_agent.config import Settings
from sre_agent.retrieval import (
    IngestReport,
    OllamaEmbedder,
    PgVectorStore,
    ingest,
    load_documents,
    load_hugo_documents,
)


def main(argv: list[str] | None = None, *, embedder=None, store=None) -> IngestReport:
    parser = argparse.ArgumentParser(description="Embed documents into pgvector")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--table", default="chunks")
    parser.add_argument(
        "--suffix", action="append", default=[], help="plain: file suffix to read (repeatable)"
    )
    parser.add_argument("--format", choices=["plain", "hugo"], default="plain")
    parser.add_argument(
        "--subdir", action="append", default=[], help="hugo: subtree to read (repeatable)"
    )
    parser.add_argument("--url-base", default="", help="hugo: base URL used to build citable links")
    parser.add_argument(
        "--meta",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="metadata added to every document",
    )
    args = parser.parse_args(argv)
    if not args.directory.is_dir():
        parser.error(f"not a directory: {args.directory}")
    if args.format == "hugo" and not (args.subdir and args.url_base):
        parser.error("--format hugo needs at least one --subdir and a --url-base")

    cfg = Settings()
    embedder = embedder or OllamaEmbedder(cfg.ollama_url, cfg.embedding_model)
    if store is None:
        store = PgVectorStore(cfg.database_url, args.table, dim=cfg.embedding_dim)
        store.init_schema()
    if args.format == "hugo":
        documents = load_hugo_documents(args.directory, args.subdir, args.url_base)
    else:
        documents = load_documents(args.directory, tuple(args.suffix) or (".md", ".txt"))
    extra = dict(item.split("=", 1) for item in args.meta)
    documents = [replace(d, metadata={**d.metadata, **extra}) for d in documents]
    report = ingest(documents, embedder, store)
    print(f"ingested {report.documents} documents, {len(report.chunks)} chunks")
    return report


if __name__ == "__main__":
    main()
