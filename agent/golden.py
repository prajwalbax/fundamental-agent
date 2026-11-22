"""Golden-set regression (design quality gate 2).

tests/golden/<TICKER>/ holds a frozen snapshot and the approved analysis record built
from it. tests/test_golden.py rebuilds every record offline and fails on any figure
change; an intended change is accepted with `python -m agent golden approve <TICKER>`.
Narrative drift is a human call: `golden review` re-narrates and writes review.md next
to the approved narratives for side-by-side reading.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from agent.analysis.record import build_record
from agent.contracts.record import AnalysisRecordV1
from agent.contracts.snapshot import SnapshotV1

GOLDEN_DIR = Path(__file__).resolve().parents[1] / "tests" / "golden"


def _dir(ticker: str, root: Optional[Path] = None) -> Path:
    return Path(root or GOLDEN_DIR) / ticker.upper()


def tickers(root: Optional[Path] = None) -> list[str]:
    base = Path(root or GOLDEN_DIR)
    return sorted(p.name for p in base.iterdir() if (p / "snapshot.json").exists()) if base.exists() else []


def load_snapshot(ticker: str, root: Optional[Path] = None) -> SnapshotV1:
    snap = SnapshotV1.model_validate_json((_dir(ticker, root) / "snapshot.json").read_text(encoding="utf-8"))
    if not snap.verify():
        raise ValueError(f"golden snapshot for {ticker} does not match its sha256")
    return snap


def load_approved(ticker: str, root: Optional[Path] = None) -> AnalysisRecordV1:
    return AnalysisRecordV1.model_validate_json((_dir(ticker, root) / "record.approved.json").read_text(encoding="utf-8"))


def _write_record(ticker: str, record: AnalysisRecordV1, root: Optional[Path]) -> None:
    (_dir(ticker, root) / "record.approved.json").write_text(record.model_dump_json(indent=1), encoding="utf-8")


def capture(ticker: str, root: Optional[Path] = None, refresh: bool = False) -> Path:
    """Freeze a snapshot (a cached one within SNAPSHOT_TTL_HOURS, else a network fetch)
    together with its record as approved."""
    from agent.data.ingest import ingest

    snap = ingest(ticker, refresh=refresh).snapshot
    d = _dir(ticker, root)
    d.mkdir(parents=True, exist_ok=True)
    (d / "snapshot.json").write_text(snap.model_dump_json(indent=1), encoding="utf-8")
    _write_record(ticker, build_record(snap), root)
    return d


def approve(ticker: str, root: Optional[Path] = None) -> AnalysisRecordV1:
    record = build_record(load_snapshot(ticker, root))
    _write_record(ticker, record, root)
    return record


def diff(ticker: str, root: Optional[Path] = None) -> list[str]:
    """Figure-level differences between the approved record and a fresh rebuild."""
    approved = load_approved(ticker, root)
    rebuilt = build_record(load_snapshot(ticker, root))
    if rebuilt.sha256 == approved.sha256:
        return []
    a, b = approved.figure_map(), rebuilt.figure_map()
    out = [f"{fid}: {a[fid].value if fid in a else 'absent'} -> {b[fid].value if fid in b else 'absent'}"
           for fid in sorted(set(a) | set(b))
           if fid not in a or fid not in b or a[fid].value != b[fid].value or a[fid].formula_id != b[fid].formula_id]
    return out or ["record hash changed with no figure change (a label, flag text or section structure changed)"]


def review(ticker: str, model: Optional[str] = None, interpretive_model: Optional[str] = None,
           allow_unpinned: bool = False, root: Optional[Path] = None) -> Path:
    """Re-narrate the golden record and write review.md beside narratives.approved.json."""
    from agent.llm import narrate
    from agent.llm.models import resolve

    d = _dir(ticker, root)
    record = build_record(load_snapshot(ticker, root))
    models = resolve(model, interpretive_model, allow_unpinned=allow_unpinned)
    sections = narrate.narrate_all(record, models.base, models.interpretive)
    approved_path = d / "narratives.approved.json"
    approved = json.loads(approved_path.read_text(encoding="utf-8")) if approved_path.exists() else {}
    candidate = {name: {"text": r.text, "passed": r.passed, "violations": r.violations}
                 for name, (_, r) in sections.items()}
    (d / "narratives.candidate.json").write_text(json.dumps(candidate, indent=1), encoding="utf-8")

    lines = [f"# Golden narrative review: {ticker.upper()}",
             f"_Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} with {models.base} / {models.interpretive}._",
             "", "Accept by copying narratives.candidate.json over narratives.approved.json.", ""]
    for name in narrate.SECTIONS:
        c = candidate[name]
        lines += [f"## {name}", "", f"**Grounding:** {'passed' if c['passed'] else 'FAILED'}", ""]
        lines += ["**Approved:**", "", approved.get(name, {}).get("text", "_(none approved yet)_"), ""]
        lines += ["**Candidate:**", "", c["text"] or "_(no output)_", ""]
        if c["violations"]:
            lines += ["**Violations:**", ""] + [f"- {v}" for v in c["violations"]] + [""]
    out = d / "review.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
