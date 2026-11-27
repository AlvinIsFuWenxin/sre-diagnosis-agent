"""Assemble the default agent: search_docs over a pgvector table, guarded, on a local model."""

from sre_agent.agent import AgentRunner, Budget, LoopAgent
from sre_agent.config import Settings
from sre_agent.guardrails import GuardedAgent, ScreenedTools
from sre_agent.llm import LLMClient, OllamaLLM
from sre_agent.retrieval import BM25Index, HybridRetriever, OllamaEmbedder, PgVectorStore
from sre_agent.tools import default_registry, search_docs_tool

LOOKUP_NUDGE = (
    "Use one of your tools to look this up before answering. "
    "If the tools return nothing relevant, say you could not find it."
)


def build_agent(
    cfg: Settings,
    *,
    llm: LLMClient | None = None,
    retriever: HybridRetriever | None = None,
    embedder=None,
) -> AgentRunner:
    """Guards wrap the loop: injection and PII checks in, tool output screened, and out an answer
    must rest on a real tool result (else an honest "can't find it") and cite what it retrieved.

    Pass llm, retriever or embedder to replace the real local ones (tests do).
    """
    if retriever is None:
        store = PgVectorStore(cfg.database_url, cfg.agent_table, dim=cfg.embedding_dim)
        retriever = HybridRetriever(
            embedder or OllamaEmbedder(cfg.ollama_url, cfg.embedding_model),
            store,
            BM25Index(store.chunks()),
            min_vector_score=cfg.agent_min_vector_score,
        )
    tools = default_registry({"query_metrics"})
    tools.register(search_docs_tool(retriever))
    loop = LoopAgent(
        llm or OllamaLLM(cfg.llm_model, cfg.ollama_url),
        ScreenedTools(tools),
        budget=Budget(max_steps=6, max_tokens=20_000),
        nudge=LOOKUP_NUDGE,
    )
    return GuardedAgent(loop, require_citations=True, require_evidence=True)
