from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./querywise.db"
    # Local stand-in for KMS: 32 bytes, base64. Generate with:
    #   python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"
    master_key: str = "ZGV2LW9ubHktbWFzdGVyLWtleS1kby1ub3QtdXNlLSE="
    cors_origins: str = "http://localhost:5173"

    llm_provider: str = "fake"  # fake | ollama | anthropic
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5-coder:7b"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"

    default_row_limit: int = 1000
    default_timeout_s: int = 30

    seed_demo: bool = True
    seed_sync_attempts: int = 10  # tries (3 s apart) while the sample database is starting
    sampledb_host: str = "localhost"
    sampledb_port: int = 5432
    sampledb_name: str = "sampledb"


@lru_cache
def get_settings() -> Settings:
    return Settings()
