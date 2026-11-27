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
    embedding_model: str = "nomic-embed-text"
    embedding_dim: int = 768
    # The API builds its agent from these; an empty table keeps /v1/ask off (503).
    agent_table: str = ""
    session_ttl_seconds: int = 86400
    memory_summarize_after: int = 10  # turns kept verbatim before older ones are summarised
    memory_keep_last: int = 4
    # Relevance gate: no results when the best vector hit is below this cosine score. 0.67 was
    # calibrated on a small draft set for nomic-embed-text only; recalibrate for another model.
    agent_min_vector_score: float | None = 0.67
