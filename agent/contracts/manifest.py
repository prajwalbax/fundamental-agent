"""manifest.v1: one run, end to end. Written for every run, including failed and held ones."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class ModelPin(BaseModel):
    role: str  # "base" or "interpretive"
    tag: str
    digest: Optional[str] = None
    pinned_digest: Optional[str] = None  # what .env expected; None means unpinned


class StageTiming(BaseModel):
    name: str
    seconds: float
    ok: bool = True
    error: Optional[str] = None


class SectionResult(BaseModel):
    section: str
    model: Optional[str] = None
    passed: bool
    attempts: int = 0
    figures_checked: int = 0
    figures_unmatched: int = 0
    violations: list[str] = Field(default_factory=list)
    tokens_per_second: Optional[float] = None
    # Narration cost, summed over attempts. Sections written by one grouped call
    # (call_group) carry that call's usage on the first of them only.
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    reasoning_tokens: Optional[int] = None
    rate_limit_wait_s: Optional[float] = None
    seconds: Optional[float] = None
    call_group: Optional[str] = None


class ValidatorResult(BaseModel):
    passed: bool
    figures_checked: int = 0
    figures_failed: int = 0
    sections: list[SectionResult] = Field(default_factory=list)


class ManifestV1(BaseModel):
    schema_version: Literal["manifest.v1"] = "manifest.v1"
    run_id: str
    ticker: str
    status: Literal["ok", "held", "failed"]
    status_reason: Optional[str] = None
    started_at: str
    finished_at: Optional[str] = None
    stale: bool = False  # true when ingestion fell back to a cached snapshot after a fetch failure
    snapshot_sha256: Optional[str] = None
    snapshot_fetched_at: Optional[str] = None
    snapshot_age_hours: Optional[float] = None
    analysis_sha256: Optional[str] = None
    narration: Literal["llm", "skipped"] = "llm"
    models: list[ModelPin] = Field(default_factory=list)
    model_fallback_used: bool = False
    model_fallback_reason: Optional[str] = None  # why the primary model wasn't used
    # Every narration model this run used or rejected, in order (primary first, then the
    # fallback chain as far as it went).
    models_tried: list[str] = Field(default_factory=list)
    prompt_versions: dict[str, str] = Field(default_factory=dict)
    validator: Optional[ValidatorResult] = None
    renderer_version: Optional[str] = None
    report_theme: Optional[str] = None  # visual theme of the HTML/PDF (agent/report/themes.py)
    outputs: dict[str, str] = Field(default_factory=dict)  # file path -> sha256
    stages: list[StageTiming] = Field(default_factory=list)
    retries: int = 0
    peak_memory_mb: Optional[float] = None
    tool_version: Optional[str] = None
