from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    ollama_host: str = "http://127.0.0.1:11434"
    # Narration models are named "groq:<id>" for the Groq API or by a plain Ollama tag.
    # The primary model writes all five sections. If it can't be used (no key, Groq
    # unreachable, model missing, or it stops answering mid-run) the whole report is
    # re-narrated with the local fallback model, and the manifest records that it happened.
    # A model passed with --model / --interpretive-model never falls back.
    primary_model: str = "groq:qwen/qwen3.8-27b"
    primary_interpretive_model: str = ""  # empty: the primary model writes every section
    # Hosted models tried in order when the primary can't be used (no key, Groq down, its
    # daily token quota used up), before the local FALLBACK_MODEL. Each Groq model has its own
    # daily quota, so the next one still has its full allowance. Comma-separated; empty means
    # only the local fallback.
    fallback_models: str = "groq:openai/gpt-oss-120b,groq:openai/gpt-oss-20b"
    fallback_model: str = "gemma3:4b"  # an Ollama tag, pulled locally; last in the chain
    # Digest of the fallback model (from `python -m agent models`). A mismatch aborts before
    # narration; empty is refused unless --allow-unpinned. Cloud models can't be pinned.
    fallback_model_digest: str = ""
    # Groq API. The key is read from .env and never logged or written to a manifest.
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    # A rate-limit wait longer than this means a daily quota, so the call fails instead.
    groq_max_rate_wait_s: int = 120
    # Longest a call may wait in the shared token-budget queue when narration runs in parallel
    # (our own queue, not a quota). On an 8,000 tokens/min key a report needs about 2-3 minutes
    # of budget, so the last call in line can legitimately wait that long.
    groq_max_queue_wait_s: int = 600
    ollama_seed: int = 42
    # Context window per call. Ollama's default (4,096) is too small for the verdict prompt
    # once it carries the earlier narratives. Larger values use more GPU memory.
    ollama_num_ctx: int = 8192
    # How many narration calls may hit Ollama at once across a batch. Match the server's
    # OLLAMA_NUM_PARALLEL.
    ollama_num_parallel: int = 1
    # Output cap per narration call (Groq max_tokens / Ollama num_predict): a guard against a
    # runaway answer, set well above the longest section (the glossary, about 1,000 words).
    narration_max_tokens: int = 2500
    # Narration calls in flight at once. Only the verdict waits for other sections. On Groq
    # the shared token-budget pacer keeps parallel calls inside the per-minute token limit,
    # so on a low-limit key the limit, not this number, sets the pace.
    narration_concurrency: int = 4
    # Write the six "Learn the concept" boxes in one call (shared instructions sent once);
    # each box is still checked, and re-prompted, on its own.
    narration_group_concepts: bool = True

    reports_dir: str = "reports"
    # Look of the HTML/PDF report: one of agent/report/themes.py THEMES. Override per run
    # with --theme; `python -m agent themes` renders a run in every theme to compare.
    report_theme: str = "research-dark"
    # Where `python -m agent themes` writes its comparison PDFs (one per theme, named
    # <TICKER>_<theme>.pdf). Separate from reports/, which holds released reports only.
    theme_previews_dir: str = "theme-previews"
    runs_dir: str = "runs"
    snapshots_dir: str = "snapshots"
    snapshot_ttl_hours: float = 24.0
    snapshot_retention_days: int = 400

    # Web front end (`python -m agent serve`). The resolver model turns a free-text request
    # ("a report on Tesla") into a company and ticker; its answer is always checked against
    # Yahoo Finance's search before a run starts, never used as given.
    resolver_model: str = "groq:allam-2-7b"
    web_host: str = "127.0.0.1"
    web_port: int = 8000

    sec_user_agent: str ="fundamentals-agent research-tool contact@example.com"
    sec_cache_dir: str = ".cache/sec"

    # extra="ignore": .env may hold keys for other tools; an unknown key must not stop the app.
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
