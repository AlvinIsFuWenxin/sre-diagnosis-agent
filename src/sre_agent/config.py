from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SRE_AGENT_", env_file=".env", extra="ignore")

    database_url: str = "postgresql://sre_agent:sre_agent@127.0.0.1:5432/sre_agent"
    redis_url: str = "redis://127.0.0.1:6379/0"
    cache_ttl_seconds: int = 60
    idempotency_ttl_seconds: int = 86400
    # Changing the model means re-embedding and resizing the pgvector column.
    ollama_url: str = "http://127.0.0.1:11434"
    llm_model: str = "qwen2.5:7b-instruct"  # local chat model served by Ollama
    llm_num_ctx: int = (
        8192  # context window asked of Ollama; its default (32k) holds a lot of memory
    )
    max_concurrent_requests: int = 2  # LLM-bound requests running at once; the rest wait in line
    embedding_model: str = "nomic-embed-text"
    embedding_dim: int = 768
    table_suffix: str = (
        ""  # added to every topic table, e.g. "_bge" for tables built with another embedding model
    )
    # The API builds its agent from these; an empty table keeps /v1/ask off (503).
    agent_table: str = (
        ""  # non-empty switches the agent on; for the default topic it also overrides the table
    )
    agent_impl: str = "loop"  # "loop" (LoopAgent) or "graph" (LangGraph, needs --extra langgraph)
    # Read-only cluster tools turn on when both are set (see scripts/kind_up.sh).
    kube_kubeconfig: str = ""
    kube_context: str = ""
    log_interactions: bool = False  # record questions and answers locally (see interactions.py)
    log_dir: str = ".data"
    topic: str = "sre"  # default topic: topics/<name>.toml
    session_ttl_seconds: int = 86400
    # Langfuse tracing is on when a public key is set (needs `uv sync --extra langfuse`).
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = ""
    memory_summarize_after: int = 10  # turns kept verbatim before older ones are summarised
    memory_keep_last: int = 4
    # Overrides the topic's relevance gate (cosine score of the best vector hit); None keeps the topic's.
    agent_min_vector_score: float | None = None
