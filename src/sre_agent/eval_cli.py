"""Retrieval comparison on an ingested Hugo corpus (chunking must match ingest_cli: defaults).

    SRE_AGENT_DATABASE_URL=... uv run python -m sre_agent.eval_cli \\
        corpus/k8s-website/content/en/docs --subdir tasks/debug --url-base https://kubernetes.io/docs \\
        --table chunks_k8s_debug --golden examples/golden_k8s_retrieval.draft.jsonl
"""

import argparse
from pathlib import Path

from sre_agent.config import Settings
from sre_agent.eval import evaluate_retrieval, format_table, load_golden
from sre_agent.retrieval import (
    BM25Index,
    HybridRetriever,
    OllamaEmbedder,
    PgVectorStore,
    chunk_document,
    load_hugo_documents,
)
from sre_agent.retrieval.hybrid import MODES


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Compare retrieval modes on a golden set")
    parser.add_argument("docs_root", type=Path)
    parser.add_argument("--subdir", action="append", required=True)
    parser.add_argument("--url-base", required=True)
    parser.add_argument("--table", required=True)
    parser.add_argument("--golden", type=Path, required=True)
    parser.add_argument("--ks", type=int, nargs="+", default=[1, 3, 5])
    args = parser.parse_args(argv)

    cfg = Settings()
    docs = load_hugo_documents(args.docs_root, args.subdir, args.url_base)
    chunks = [c for d in docs for c in chunk_document(d)]
    embedder = OllamaEmbedder(cfg.ollama_url, cfg.embedding_model)
    store = PgVectorStore(cfg.database_url, args.table, dim=cfg.embedding_dim)
    retriever = HybridRetriever(embedder, store, BM25Index(chunks))
    cases = load_golden(args.golden)

    print(
        f"{len(cases)} questions, {len(docs)} documents, {len(chunks)} chunks, {cfg.embedding_model}"
    )
    for k in args.ks:
        print(
            f"\nAll questions, k={k}\n{format_table(evaluate_retrieval(retriever, cases, k=k), k=k)}"
        )
    for category in sorted({c.category for c in cases}):
        subset = [c for c in cases if c.category == category]
        table = format_table(evaluate_retrieval(retriever, subset, k=1), k=1)
        print(f"\nCategory '{category}' ({len(subset)} questions), k=1\n{table}")

    print("\nMisses at k=1 (top three documents returned):")
    for mode in MODES:
        for case in cases:
            top = [h.chunk.doc_id for h in retriever.search(case.question, k=1, mode=mode)]
            if not set(top) & case.relevant:
                got = list(
                    dict.fromkeys(
                        h.chunk.doc_id for h in retriever.search(case.question, k=6, mode=mode)
                    )
                )[:3]
                print(
                    f"- {mode} {case.id} [{case.category}] {case.question!r}\n    expected {sorted(case.relevant)}\n    got {got}"
                )


if __name__ == "__main__":
    main()
