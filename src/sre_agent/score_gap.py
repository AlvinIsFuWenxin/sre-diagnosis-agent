"""Can retrieval scores tell answerable questions from unanswerable ones?

    uv run python -m sre_agent.score_gap --table chunks_sre_docs \\
        --answerable examples/golden_k8s_retrieval.jsonl examples/golden_prometheus_retrieval.jsonl \\
        --unanswerable examples/unanswerable_sre.jsonl
"""

import argparse
from pathlib import Path

from sre_agent.config import Settings
from sre_agent.eval import load_golden, separation
from sre_agent.llm import OllamaLLM
from sre_agent.retrieval import BM25Index, OllamaEmbedder, PgVectorStore, rewrite_query


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Score separation for answerable questions")
    parser.add_argument("--table", required=True)
    parser.add_argument("--answerable", type=Path, nargs="+", required=True)
    parser.add_argument("--unanswerable", type=Path, nargs="+", required=True)
    parser.add_argument(
        "--rewrite", action="store_true", help="score the LLM-rewritten keyword query instead"
    )
    args = parser.parse_args(argv)

    cfg = Settings()
    store = PgVectorStore(cfg.database_url, args.table, dim=cfg.embedding_dim)
    bm25 = BM25Index(store.chunks())
    embedder = OllamaEmbedder(cfg.ollama_url, cfg.embedding_model)
    llm = OllamaLLM(cfg.llm_model, cfg.ollama_url) if args.rewrite else None

    def top_scores(path_list):
        rows = []
        for path in path_list:
            for case in load_golden(path):
                query = rewrite_query(llm, case.question) if llm else case.question
                vec_hits = store.search(embedder.embed([query])[0], k=1)
                kw_hits = bm25.search(query, k=1)
                rows.append(
                    (
                        case,
                        vec_hits[0].score if vec_hits else 0.0,
                        kw_hits[0].score if kw_hits else 0.0,
                        vec_hits[0].chunk.doc_id if vec_hits else "-",
                    )
                )
        return rows

    yes, no = top_scores(args.answerable), top_scores(args.unanswerable)
    print(f"{len(yes)} answerable, {len(no)} unanswerable questions")
    for name, idx in (("vector cosine", 1), ("keyword BM25", 2)):
        a, u = [r[idx] for r in yes], [r[idx] for r in no]
        sep = separation(a, u)
        print(
            f"\n{name}: answerable top-1 score min/median/max "
            f"{min(a):.2f}/{sorted(a)[len(a) // 2]:.2f}/{max(a):.2f}; "
            f"unanswerable {min(u):.2f}/{sorted(u)[len(u) // 2]:.2f}/{max(u):.2f}"
        )
        print(
            f"  AUC {sep.auc:.2f}; best threshold {sep.threshold:.2f} keeps "
            f"{sep.true_positive_rate:.0%} of answerable and rejects {sep.true_negative_rate:.0%} of unanswerable"
        )
    print("\nUnanswerable questions (vector top-1 score, BM25 top score, top document):")
    for case, vec, kw, doc in sorted(no, key=lambda r: -r[1]):
        print(f"  {vec:.2f} {kw:5.1f} [{case.category}] {case.question[:62]!r} -> {doc}")


if __name__ == "__main__":
    main()
