"""Reproducibility (design goal 3): rebuild a past run from its stored inputs and versions.

Numbers must match exactly: the rebuilt analysis record's hash is compared to the one
in the run's manifest. With narration, the same model digests and prompt template
hashes are required first; the narrative may differ but must pass grounding again.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from agent.analysis.record import build_record
from agent.config import settings
from agent.contracts.manifest import ManifestV1
from agent.data import snapshot_store
from agent.llm import client, narrate


@dataclass
class RegenerateResult:
    run_id: str
    record_match: bool
    original_sha256: Optional[str]
    rebuilt_sha256: str
    changed_figures: list[str] = field(default_factory=list)
    version_problems: list[str] = field(default_factory=list)
    new_run: Optional[object] = None  # orchestrator.RunResult when narration was re-run


def load_manifest(run_id: str, runs_dir: Optional[Path] = None) -> ManifestV1:
    path = Path(runs_dir or settings.runs_dir) / run_id / "manifest.json"
    if not path.exists():
        raise FileNotFoundError(f"no manifest at {path}")
    return ManifestV1.model_validate_json(path.read_text(encoding="utf-8"))


def _changed_figures(run_id: str, rebuilt, runs_dir: Optional[Path]) -> list[str]:
    from agent.contracts.record import AnalysisRecordV1

    path = Path(runs_dir or settings.runs_dir) / run_id / "record.json"
    if not path.exists():
        return []
    original = AnalysisRecordV1.model_validate_json(path.read_text(encoding="utf-8")).figure_map()
    new = rebuilt.figure_map()
    out = []
    for fid in sorted(set(original) | set(new)):
        a, b = original.get(fid), new.get(fid)
        if a is None or b is None or a.value != b.value:
            out.append(f"{fid}: {a.value if a else 'absent'} -> {b.value if b else 'absent'}")
    return out


def version_problems(manifest: ManifestV1) -> list[str]:
    problems = []
    current_prompts = narrate.prompt_versions()
    for name, h in manifest.prompt_versions.items():
        if current_prompts.get(name) != h:
            problems.append(f"prompt '{name}' changed ({h} -> {current_prompts.get(name)})")
    installed = client.installed_models()
    for pin in manifest.models:
        if client.is_groq(pin.tag):
            continue  # a hosted model has no local digest to compare
        now = installed.get(pin.tag)
        if now is None:
            problems.append(f"model '{pin.tag}' is no longer pulled")
        elif pin.digest and now != pin.digest:
            problems.append(f"model '{pin.tag}' digest changed ({pin.digest[:12]} -> {now[:12]})")
    return problems


def regenerate(run_id: str, renarrate: bool = False, pdf: bool = False,
               runs_dir: Optional[Path] = None, snapshots_dir: Optional[Path] = None,
               reports_dir: Optional[Path] = None) -> RegenerateResult:
    manifest = load_manifest(run_id, runs_dir)
    if not manifest.snapshot_sha256:
        raise ValueError(f"run {run_id} has no snapshot (it failed at ingestion), so it can't be regenerated")
    snap = snapshot_store.load(manifest.snapshot_sha256, manifest.ticker, root=snapshots_dir)
    record = build_record(snap)
    result = RegenerateResult(
        run_id=run_id,
        record_match=record.sha256 == manifest.analysis_sha256,
        original_sha256=manifest.analysis_sha256,
        rebuilt_sha256=record.sha256,
    )
    if not result.record_match:
        result.changed_figures = _changed_figures(run_id, record, runs_dir)

    if renarrate and manifest.narration == "llm":
        result.version_problems = version_problems(manifest)
        if not result.version_problems:
            from agent.orchestrator import RunOptions, run

            base = next((m.tag for m in manifest.models if m.role == "base"), None)
            interp = next((m.tag for m in manifest.models if m.role == "interpretive"), None)
            result.new_run = run(RunOptions(
                ticker=manifest.ticker, snapshot_sha256=manifest.snapshot_sha256,
                model=base, interpretive_model=interp, pdf=pdf,
                allow_model_fallback=False,  # re-narrate with exactly the recorded models
                allow_unpinned=any(m.pinned_digest is None for m in manifest.models),
                theme=manifest.report_theme,
                runs_dir=runs_dir, snapshots_dir=snapshots_dir, reports_dir=reports_dir,
            ))
    return result
