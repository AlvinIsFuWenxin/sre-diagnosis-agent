from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SRE_AGENT_", env_file=".env", extra="ignore")

    database_url: str = "postgresql://sre_agent:sre_agent@127.0.0.1:5432/sre_agent"
    redis_url: str = "redis://127.0.0.1:6379/0"
    cache_ttl_seconds: int = 60
    idempotency_ttl_seconds: int = 86400
