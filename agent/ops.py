"""Operations: run statistics with the design's alert thresholds, and snapshot retention.

Phase 1 has no pager; `python -m agent runs stats` is the alert check, read from the
manifests every run writes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Optional

from agent.config import settings
from agent.contracts.manifest import ManifestV1
from agent.data import snapshot_store

INGESTION_FAILURE_ALERT = 0.10  # design: ingestion failure rate above 10% in a day
VALIDATOR_FAILURE_ALERT = 0.05  # design: validator failure rate above 5%
LATENCY_ALERT_MULTIPLE = 2.0  # design: model latency above twice the baseline
LATENCY_TARGET_S = 180  # design goal 1: under 3 minutes per ticker


def load_manifests(runs_dir: Optional[Path] = None) -> list[ManifestV1]:
    root = Path(runs_dir or settings.runs_dir)
    out = []
    for path in sorted(root.glob("*/manifest.json")):
        try:
            out.append(ManifestV1.model_validate_json(path.read_text(encoding="utf-8")))
        except Exception:
            continue
    return out


def _started(m: ManifestV1) -> datetime:
    return datetime.fromisoformat(m.started_at)


def _total_seconds(m: ManifestV1) -> float:
    return sum(s.seconds for s in m.stages)


def _narrate_seconds(m: ManifestV1) -> Optional[float]:
    return next((s.seconds for s in m.stages if s.name == "narrate"), None)


@dataclass
class RunStats:
    window_hours: float
    runs: int = 0
    ok: int = 0
    held: int = 0
    failed: int = 0
    stale: int = 0
    ingestion_failure_rate: float = 0.0
    validator_failure_rate: float = 0.0
    median_total_seconds: Optional[float] = None
    median_narrate_seconds: Optional[float] = None
    baseline_narrate_seconds: Optional[float] = None
    figures_checked: int = 0
    figures_failed: int = 0
    alerts: list[str] = field(default_factory=list)


def stats(since_hours: float = 24, runs_dir: Optional[Path] = None, now: Optional[datetime] = None) -> RunStats:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=since_hours)
    manifests = load_manifests(runs_dir)
    window = [m for m in manifests if _started(m) >= cutoff]
    before = [m for m in manifests if _started(m) < cutoff]
    s = RunStats(window_hours=since_hours, runs=len(window))
    if not window:
        return s
    s.ok = sum(m.status == "ok" for m in window)
    s.held = sum(m.status == "held" for m in window)
    s.failed = sum(m.status == "failed" for m in window)
    s.stale = sum(m.stale for m in window)
    ingest_failed = sum(m.status == "failed" and (m.status_reason or "").startswith("ingestion") for m in window)
    s.ingestion_failure_rate = round(ingest_failed / len(window), 3)
    narrated = [m for m in window if m.narration == "llm" and m.validator and m.validator.sections]
    if narrated:
        s.validator_failure_rate = round(sum(not m.validator.passed for m in narrated) / len(narrated), 3)
        s.figures_checked = sum(m.validator.figures_checked for m in narrated)
        s.figures_failed = sum(m.validator.figures_failed for m in narrated)
    s.median_total_seconds = round(median(_total_seconds(m) for m in window), 1)
    narr = [t for t in (_narrate_seconds(m) for m in window) if t is not None]
    base = [t for t in (_narrate_seconds(m) for m in before) if t is not None]
    if narr:
        s.median_narrate_seconds = round(median(narr), 1)
    if base:
        s.baseline_narrate_seconds = round(median(base), 1)

    if s.ingestion_failure_rate > INGESTION_FAILURE_ALERT:
        s.alerts.append(f"Ingestion failure rate {s.ingestion_failure_rate:.0%} is above {INGESTION_FAILURE_ALERT:.0%}.")
    if s.validator_failure_rate > VALIDATOR_FAILURE_ALERT:
        s.alerts.append(f"Validator failure rate {s.validator_failure_rate:.0%} is above {VALIDATOR_FAILURE_ALERT:.0%}.")
    if s.median_narrate_seconds and s.baseline_narrate_seconds and \
            s.median_narrate_seconds > LATENCY_ALERT_MULTIPLE * s.baseline_narrate_seconds:
        s.alerts.append(f"Model latency {s.median_narrate_seconds}s is above {LATENCY_ALERT_MULTIPLE:g}x the "
                        f"baseline of {s.baseline_narrate_seconds}s.")
    if s.median_total_seconds > LATENCY_TARGET_S:
        s.alerts.append(f"Median end-to-end time {s.median_total_seconds}s misses the {LATENCY_TARGET_S}s target.")
    return s


def prune(older_than_days: Optional[int] = None, include_referenced: bool = False, dry_run: bool = False,
          snapshots_dir: Optional[Path] = None, runs_dir: Optional[Path] = None,
          now: Optional[datetime] = None) -> list[Path]:
    """Delete snapshots past retention. Snapshots a kept run manifest points to are kept
    unless include_referenced, since deleting them makes that run unreproducible."""
    days = older_than_days if older_than_days is not None else settings.snapshot_retention_days
    now = now or datetime.now(timezone.utc)
    root = Path(snapshots_dir or settings.snapshots_dir)
    referenced = set() if include_referenced else {m.snapshot_sha256 for m in load_manifests(runs_dir) if m.snapshot_sha256}
    removed = []
    for path in sorted(root.glob("*/*.json")):
        try:
            snap = snapshot_store.read(path)
        except Exception:
            continue
        if snapshot_store.age_hours(snap, now) / 24 <= days or snap.sha256 in referenced:
            continue
        removed.append(path)
        if not dry_run:
            path.unlink()
    return removed
