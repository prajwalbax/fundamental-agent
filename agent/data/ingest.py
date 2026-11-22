"""Ingestion stage: fetch (or reuse) a snapshot for one ticker.

- A snapshot younger than SNAPSHOT_TTL_HOURS is reused, so reruns don't hit Yahoo/SEC.
- On a fetch failure the newest cached snapshot is used instead and the run is marked
  stale (design runbook: "Yahoo data outage"). An unknown ticker with no cache still fails.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from agent.config import settings
from agent.contracts.snapshot import SnapshotV1, make_snapshot
from agent.data import snapshot_store
from agent.data.sources import DataSource, default_source


@dataclass
class IngestResult:
    snapshot: SnapshotV1
    path: Optional[Path]
    reused: bool = False
    stale: bool = False
    fetch_error: Optional[str] = None


def ingest(ticker: str, refresh: bool = False, source: Optional[DataSource] = None,
           root: Optional[Path] = None) -> IngestResult:
    ticker = ticker.upper()
    if not refresh:
        cached = snapshot_store.latest(ticker, max_age_hours=settings.snapshot_ttl_hours, root=root)
        if cached is not None:
            return IngestResult(snapshot=cached, path=snapshot_store.path_for(cached, root), reused=True)

    source = source or default_source()
    try:
        data = source.fetch(ticker)
    except Exception as e:
        fallback = snapshot_store.latest(ticker, max_age_hours=None, root=root)
        if fallback is None:
            raise
        return IngestResult(snapshot=fallback, path=snapshot_store.path_for(fallback, root),
                            reused=True, stale=True, fetch_error=f"{type(e).__name__}: {e}")

    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    snap = make_snapshot(ticker, fetched_at, source.describe(data), data)
    path = snapshot_store.path_for(snap, root)
    if not path.exists():
        path = snapshot_store.save(snap, root)
    return IngestResult(snapshot=snap, path=path)
