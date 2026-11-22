"""Immutable, content-hashed snapshot store on local disk.

Layout: <SNAPSHOTS_DIR>/<TICKER>/<UTC timestamp>_<first 12 hex of sha256>.json.
A snapshot file is never overwritten; a re-fetch writes a new file. Phase 2 can swap
this for object storage behind the same four functions.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from agent.config import settings
from agent.contracts.snapshot import SnapshotV1

_HASH_PREFIX = 12


class SnapshotIntegrityError(Exception):
    pass


def _root(root: Optional[Path] = None) -> Path:
    return Path(root) if root is not None else Path(settings.snapshots_dir)


def _stamp(fetched_at: str) -> str:
    dt = datetime.fromisoformat(fetched_at)
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def path_for(snapshot: SnapshotV1, root: Optional[Path] = None) -> Path:
    return _root(root) / snapshot.ticker / f"{_stamp(snapshot.fetched_at)}_{snapshot.sha256[:_HASH_PREFIX]}.json"


def save(snapshot: SnapshotV1, root: Optional[Path] = None) -> Path:
    if not snapshot.verify():
        raise SnapshotIntegrityError("snapshot payload does not match its sha256")
    path = path_for(snapshot, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    # "x" mode: fail rather than overwrite an existing snapshot.
    with open(path, "x", encoding="utf-8") as f:
        f.write(snapshot.model_dump_json(indent=1))
    return path


def read(path: Path) -> SnapshotV1:
    snap = SnapshotV1.model_validate_json(Path(path).read_text(encoding="utf-8"))
    if not snap.verify():
        raise SnapshotIntegrityError(f"{path}: payload does not match its recorded sha256")
    return snap


def list_snapshots(ticker: str, root: Optional[Path] = None) -> list[Path]:
    """Newest first."""
    d = _root(root) / ticker.upper()
    if not d.exists():
        return []
    return sorted(d.glob("*.json"), reverse=True)


def age_hours(snapshot: SnapshotV1, now: Optional[datetime] = None) -> float:
    now = now or datetime.now(timezone.utc)
    return (now - datetime.fromisoformat(snapshot.fetched_at)).total_seconds() / 3600


def latest(ticker: str, max_age_hours: Optional[float] = None, root: Optional[Path] = None) -> Optional[SnapshotV1]:
    for path in list_snapshots(ticker, root):
        try:
            snap = read(path)
        except Exception:
            continue  # a corrupt file never blocks the next-newest one
        if max_age_hours is None or age_hours(snap) <= max_age_hours:
            return snap
        return None  # newest readable one is too old; older ones are older still
    return None


def load(sha256: str, ticker: Optional[str] = None, root: Optional[Path] = None) -> SnapshotV1:
    pattern = f"*_{sha256[:_HASH_PREFIX]}.json"
    base = _root(root)
    candidates = list((base / ticker.upper()).glob(pattern)) if ticker else list(base.glob(f"*/{pattern}"))
    for path in candidates:
        snap = read(path)
        if snap.sha256 == sha256:
            return snap
    raise FileNotFoundError(f"no snapshot with sha256 {sha256} under {base}")
