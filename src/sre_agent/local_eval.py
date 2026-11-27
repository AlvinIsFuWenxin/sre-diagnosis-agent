"""Measure retrieval and the agent on the sample runbooks with a local Ollama model.

Needs Postgres (docker compose up -d) and Ollama with the chat and embedding models:
    uv run python -m sre_agent.local_eval
"""

import argparse
import time
from pathlib import Path

import psycopg
from psycopg import sql

from sre_agent.agent import SYSTEM, AgentResult, Budget, LoopAgent
from sre_agent.config import Settings
from sre_agent.eval import (
    evaluate_agent,
    evaluate_retrieval,
    format_table,
    load_agent_cases,
    load_golden,
)
from sre_agent.guardrails import GuardedAgent
from sre_agent.llm import LoggedLLM, OllamaLLM, UsageLog
from sre_agent.retrieval import (
    BM25Index,
    HybridRetriever,
    OllamaEmbedder,
    PgVectorStore,
    ingest,
    load_documents,
)
from sre_agent.tools import default_registry, search_docs_tool

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
TABLE = "chunks_local_eval"
# Variants are kept so recorded results stay reproducible; `current` is the live default.
PROMPTS = {
    "baseline": (
        "You are an SRE assistant. Use the tools to gather evidence before answering, "
        "and cite documents as [doc#index]. Say so when the evidence is insufficient."
    ),
    "v1-explicit-citations": (
        "You are an SRE assistant. Gather evidence with the tools before answering. Retrieved "
        "document lines start with an id in square brackets, such as [oomkilled#0]. When your "
        "answer uses a retrieved document, copy that id in square brackets right after the "
        "sentence it supports, for example: 'The container hit its memory limit [oomkilled#0].' "
        "Never invent ids. If the evidence is insufficient, say so."
    ),
    "current": SYSTEM,
}


class Recorder:
    """Passes runs through to the agent and keeps per-case results and timings."""

    def __init__(self, inner) -> None:
        self._inner = inner
        self.rows: list[tuple[str, AgentResult, float]] = []

    def run(self, question: str, history=None) -> AgentResult:
        start = time.perf_counter()
        result = self._inner.run(question, history)
        self.rows.append((question, result, time.perf_counter() - start))
        return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", choices=PROMPTS, default="current")
    args = parser.parse_args(argv)
    cfg = Settings()
    embedder = OllamaEmbedder(cfg.ollama_url, cfg.embedding_model)
    store = PgVectorStore(cfg.database_url, TABLE, dim=cfg.embedding_dim)
    store.init_schema()
    try:
        chunks = ingest(load_documents(EXAMPLES / "runbooks"), embedder, store).chunks
        retriever = HybridRetriever(embedder, store, BM25Index(chunks))

        cases = load_golden(EXAMPLES / "golden_retrieval.jsonl")
        print(
            f"Retrieval: {len(cases)} questions, {len(chunks)} chunks, embeddings {cfg.embedding_model}"
        )
        for k in (1, 3):
            reports = evaluate_retrieval(retriever, cases, k=k)
            print(f"\n{format_table(reports, k=k)}")
            for mode, r in reports.items():
                print(f"missed at k={k} by {mode}: {r.missed or 'none'}")

        registry = default_registry({"query_metrics"})
        registry.register(search_docs_tool(retriever))
        log = UsageLog()
        llm = LoggedLLM(OllamaLLM(cfg.llm_model, cfg.ollama_url), log)
        agent = Recorder(
            GuardedAgent(
                LoopAgent(
                    llm,
                    registry,
                    budget=Budget(max_steps=6, max_tokens=20_000),
                    system=PROMPTS[args.prompt],
                ),
                require_citations=True,
            )
        )
        agent_cases = load_agent_cases(EXAMPLES / "golden_agent.jsonl")
        report = evaluate_agent(agent, agent_cases)

        print(
            f"\nAgent: {len(agent_cases)} questions, model {cfg.llm_model}, temperature 0, prompt {args.prompt}\n"
        )
        print("| id | expected | got status | tools used | tokens | seconds |")
        print("|---|---|---|---|---|---|")
        for case, (_, res, secs) in zip(agent_cases, agent.rows, strict=True):
            used = sorted({e.tool for e in res.evidence}) or "-"
            tokens = res.usage.input_tokens + res.usage.output_tokens
            print(
                f"| {case.id} | {case.expect_status} / {sorted(case.expected_tools) or '-'} "
                f"| {res.status} | {used} | {tokens} | {secs:.1f} |"
            )
        print(
            f"\nstatus as expected: {report.status_rate:.2f}, exact tool selection: "
            f"{report.tool_selection_accuracy:.2f}, failures: {report.failures or 'none'}, "
            f"total tokens: {report.total_tokens}"
        )
    finally:
        with psycopg.connect(cfg.database_url, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(TABLE)))


if __name__ == "__main__":
    main()
