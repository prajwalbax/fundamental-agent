from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    ollama_host: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3.5:4b"
    # Larger model for the stages that interpret numbers (business, moat, verdict); the
    # small model couldn't pass the fact-check on these reliably. If it isn't pulled the
    # run aborts, unless --allow-model-fallback is passed (recorded in the manifest).
    ollama_interpretive_model: str = "llama3.1:8b-instruct-q4_K_M"
    # Model digests (from `python -m agent models`). A mismatch aborts before narration;
    # leaving them empty is refused unless --allow-unpinned is passed.
    ollama_model_digest: str = ""
    ollama_interpretive_model_digest: str = ""
    ollama_seed: int = 42
    # Context window per call. Ollama's default (4,096) is too small for the verdict prompt
    # once it carries the earlier narratives. Larger values use more GPU memory.
    ollama_num_ctx: int = 8192
    # How many narration calls may hit Ollama at once across a batch. Match the server's
    # OLLAMA_NUM_PARALLEL.
    ollama_num_parallel: int = 1

    reports_dir: str = "reports"
    runs_dir: str = "runs"
    snapshots_dir: str = "snapshots"
    snapshot_ttl_hours: float = 24.0
    snapshot_retention_days: int = 400

    sec_user_agent: str = "fundamentals-agent research-tool contact@example.com"
    sec_cache_dir: str = ".cache/sec"

    # extra="ignore": .env may hold keys for other tools; an unknown key must not stop the app.
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
