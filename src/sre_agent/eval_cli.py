"""Compare retrieval modes on an ingested table; the keyword index is built from the stored chunks.

    uv run python -m sre_agent.eval_cli --table chunks_k8s_debug \\
        --golden examples/golden_k8s_retrieval.draft.jsonl [--filter domain=kubernetes]
"""

import argparse
from pathlib import Path

from sre_agent.config import Settings
from sre_agent.eval import evaluate_retrieval, format_table, load_golden
from sre_agent.retrieval import BM25Index, HybridRetriever, OllamaEmbedder, PgVectorStore
from sre_agent.retrieval.hybrid import MODES


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Compare retrieval modes on a golden set")
    parser.add_argument("--table", required=True)
    parser.add_argument("--golden", type=Path, nargs="+", required=True, help="one or more files")
    parser.add_argument("--ks", type=int, nargs="+", default=[1, 3, 5])
    parser.add_argument(
        "--filter", action="append", default=[], metavar="KEY=VALUE", help="metadata filter"
    )
    args = parser.parse_args(argv)

    cfg = Settings()
    filters = dict(item.split("=", 1) for item in args.filter) or None
    store = PgVectorStore(cfg.database_url, args.table, dim=cfg.embedding_dim)
    chunks = store.chunks()
    retriever = HybridRetriever(
        OllamaEmbedder(cfg.ollama_url, cfg.embedding_model), store, BM25Index(chunks)
    )
    cases = [c for path in args.golden for c in load_golden(path)]

    docs = len({c.doc_id for c in chunks})
    print(f"{len(cases)} questions, {docs} documents, {len(chunks)} chunks, {cfg.embedding_model}")
    print(f"metadata filter: {filters or 'none'}")
    for k in args.ks:
        reports = evaluate_retrieval(retriever, cases, k=k, filters=filters)
        print(f"\nAll questions, k={k}\n{format_table(reports, k=k)}")
    for category in sorted({c.category for c in cases}):
        subset = [c for c in cases if c.category == category]
        table = format_table(evaluate_retrieval(retriever, subset, k=1, filters=filters), k=1)
        print(f"\nCategory '{category}' ({len(subset)} questions), k=1\n{table}")

    print("\nMisses at k=1 (top three documents returned):")
    for mode in MODES:
        for case in cases:
            top = [
                h.chunk.doc_id
                for h in retriever.search(case.question, k=1, mode=mode, filters=filters)
            ]
            if not set(top) & case.relevant:
                wider = retriever.search(case.question, k=6, mode=mode, filters=filters)
                got = list(dict.fromkeys(h.chunk.doc_id for h in wider))[:3]
                print(
                    f"- {mode} {case.id} [{case.category}] {case.question!r}\n"
                    f"    expected {sorted(case.relevant)}\n    got {got}"
                )


if __name__ == "__main__":
    main()
