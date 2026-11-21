from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    ollama_host: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3.5:4b"
    # Larger model for the stages that interpret numbers (business, moat, verdict); the
    # small model couldn't pass the fact-check on these reliably. Falls back to ollama_model
    # if this one isn't pulled.
    ollama_interpretive_model: str = "llama3.1:8b-instruct-q4_K_M"
    reports_dir: str = "reports"
    sec_user_agent: str = "fundamentals-agent research-tool contact@example.com"
    sec_cache_dir: str = ".cache/sec"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
