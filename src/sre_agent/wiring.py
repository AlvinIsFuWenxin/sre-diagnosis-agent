"""Assemble the default agent for a topic: search over its table, guarded, on a local model."""

from collections.abc import Callable

from sre_agent.agent import SYSTEM, SYSTEM_OPEN, AgentRunner, Budget, LoopAgent
from sre_agent.config import Settings
from sre_agent.guardrails import GuardedAgent, ScreenedTools
from sre_agent.llm import LLMClient, OllamaLLM
from sre_agent.observability import TracedAgent, TracedLLM, TracedRetriever, TracedTools
from sre_agent.retrieval import BM25Index, HybridRetriever, OllamaEmbedder, PgVectorStore
from sre_agent.tools import default_registry, search_docs_tool
from sre_agent.topics import Topic, load_topic
from sre_agent.tutor import ProgressStore, Tutor

OPEN_NUDGE = (
    "Try one of your tools first. If nothing relevant comes back, answer from your own knowledge."
)
LOOKUP_NUDGE = (
    "Use one of your tools to look this up before answering. "
    "If the tools return nothing relevant, say you could not find it."
)


def local_llm(cfg: Settings, post=None) -> OllamaLLM:
    """The local chat model with a bounded context window."""
    extra = {"post": post} if post else {}
    return OllamaLLM(cfg.llm_model, cfg.ollama_url, options={"num_ctx": cfg.llm_num_ctx}, **extra)


def table_for(cfg: Settings, topic: Topic) -> str:
    # SRE_AGENT_AGENT_TABLE overrides the table of the default topic only; the suffix applies to all.
    base = cfg.agent_table if cfg.agent_table and topic.name == cfg.topic else topic.table
    return base + cfg.table_suffix


def build_retriever(cfg: Settings, topic: Topic, embedder=None) -> HybridRetriever:
    """Hybrid search over the topic's table, with the relevance gate (settings override the topic)."""
    table = table_for(cfg, topic)
    gate = cfg.agent_min_vector_score
    store = PgVectorStore(cfg.database_url, table, dim=cfg.embedding_dim)
    return HybridRetriever(
        embedder or OllamaEmbedder(cfg.ollama_url, cfg.embedding_model),
        store,
        BM25Index(store.chunks()),
        min_vector_score=gate if gate is not None else topic.gate_for(cfg.embedding_model),
    )


def build_tutor_factory(
    cfg: Settings,
    topic: Topic | str | None = None,
    *,
    llm: LLMClient | None = None,
    retriever: HybridRetriever | None = None,
) -> Callable[[ProgressStore], Tutor]:
    """A Feynman tutor for the topic. The factory takes the learner's progress store because the
    server loads and saves that per request."""
    if not isinstance(topic, Topic):
        topic = load_topic(topic or cfg.topic)
    retriever = retriever or build_retriever(cfg, topic)
    llm = llm or local_llm(cfg)
    return lambda progress: Tutor(
        llm,
        retriever,
        progress,
        about=topic.about,
        about_zh=topic.about_zh,
        concepts=topic.concepts,
    )


def build_agent(
    cfg: Settings,
    topic: Topic | str | None = None,
    *,
    llm: LLMClient | None = None,
    retriever: HybridRetriever | None = None,
    embedder=None,
    tracer=None,
) -> AgentRunner:
    """Guards wrap the loop: injection and PII checks in, tool output screened, and out an answer
    must rest on a real tool result (else the topic's honest "can't find it") and cite what it
    retrieved. The topic decides the table, tools, prompt, relevance gate and that message.

    Pass llm, retriever or embedder to replace the real local ones (tests do).
    """
    if not isinstance(topic, Topic):
        topic = load_topic(topic or cfg.topic)
    retriever = retriever or build_retriever(cfg, topic, embedder)
    if tracer is None and cfg.langfuse_public_key:
        from sre_agent.observability.langfuse import LangfuseTracer  # optional dependency

        tracer = LangfuseTracer(
            public_key=cfg.langfuse_public_key,
            secret_key=cfg.langfuse_secret_key,
            host=cfg.langfuse_host,
        )
    llm = llm or local_llm(cfg)
    if tracer:
        llm, retriever = TracedLLM(llm, tracer), TracedRetriever(retriever, tracer)
    tools = default_registry(set(topic.tools) - {"search_docs"})
    if cfg.kube_kubeconfig and cfg.kube_context:
        from sre_agent.tools.kube import kube_registry

        for tool in kube_registry(cfg.kube_kubeconfig, cfg.kube_context).tools():
            if tool.name in topic.tools:
                tools.register(tool)
    if "search_docs" in topic.tools:
        tools.register(search_docs_tool(retriever))
    if cfg.agent_impl not in ("loop", "graph"):
        raise ValueError(f"agent_impl must be 'loop' or 'graph', got {cfg.agent_impl!r}")
    if cfg.agent_impl == "graph":
        from sre_agent.agent.graph import GraphAgent  # optional dependency

        runner_class = GraphAgent
    else:
        runner_class = LoopAgent
    open_policy = topic.ungrounded == "label"
    base = SYSTEM_OPEN if open_policy else SYSTEM
    loop = runner_class(
        llm,
        ScreenedTools(TracedTools(tools, tracer) if tracer else tools),
        budget=Budget(max_steps=6, max_tokens=20_000),
        # Topic first, core rules last: a 7B model follows the last instructions most closely.
        system=f"{topic.prompt}\n\n{base}" if topic.prompt else base,
        nudge=OPEN_NUDGE if open_policy else LOOKUP_NUDGE,
    )
    guarded = GuardedAgent(
        loop,
        require_citations=True,
        require_evidence=not open_policy,
        ungrounded=topic.ungrounded,
        no_evidence_answer=topic.no_evidence_message,
        no_evidence_answer_zh=topic.no_evidence_message_zh or None,
        about=topic.about or None,
        about_zh=topic.about_zh or None,
    )
    return TracedAgent(guarded, tracer) if tracer else guarded
