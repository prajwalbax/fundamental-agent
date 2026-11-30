"""Runs one report end to end and records it in a run manifest.

Stages, in order: ingest -> analyze -> narrate (with grounding) -> render. Every stage is
timed and written to runs/<run_id>/manifest.json, whatever the outcome:

- ok:     every narrated section passed the grounding check; MD, HTML and PDF are
          written to reports/<run_id>.*
- held:   a section failed grounding twice. Nothing goes to reports/; a review bundle
          goes to reports/held/<run_id>/ (design runbook: "hold report, route to reviewer").
- failed: ingestion failed with no cached snapshot, or the model wasn't usable
          (design runbook: "do not fall back to a different model silently").

`run()` takes plain options and returns a plain result, so a Phase 2 API worker can call
it directly.
"""
from __future__ import annotations

import json
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from agent import __version__
from agent.analysis.record import build_record
from agent.config import settings
from agent.contracts.hashing import file_hash
from agent.contracts.manifest import ManifestV1, SectionResult, StageTiming, ValidatorResult
from agent.contracts.record import AnalysisRecordV1
from agent.data import snapshot_store
from agent.data.ingest import IngestResult, ingest
from agent.data.sources import DataSource
from agent.llm import narrate
from agent.llm.client import CheckedResult
from agent.llm import client
from agent.llm.models import ModelError, fallback, resolve
from agent.report import RENDERER_VERSION
from agent.report.builder import SKIPPED, assemble_report


@dataclass
class RunOptions:
    ticker: str
    use_llm: bool = True
    model: Optional[str] = None
    interpretive_model: Optional[str] = None
    pdf: bool = True
    refresh: bool = False
    allow_model_fallback: bool = True  # False: never switch to settings.fallback_model
    allow_unpinned: bool = False
    theme: Optional[str] = None  # report theme; None = settings.report_theme
    snapshot_sha256: Optional[str] = None  # regenerate from this exact snapshot instead of ingesting
    source: Optional[DataSource] = None  # injected in tests; defaults to yfinance
    reports_dir: Optional[Path] = None
    runs_dir: Optional[Path] = None
    snapshots_dir: Optional[Path] = None
    # Called with each stage name as it starts (the web UI shows progress). Must not raise.
    on_stage: Optional[Callable[[str], None]] = None
    # Called as narration sections finish, with (sections done, total). Must not raise.
    on_section: Optional[Callable[[int, int], None]] = None


@dataclass
class RunResult:
    manifest: ManifestV1
    run_dir: Optional[Path] = None
    record: Optional[AnalysisRecordV1] = None
    report: Optional[dict] = None
    outputs: dict[str, Path] = field(default_factory=dict)
    held_dir: Optional[Path] = None

    @property
    def status(self) -> str:
        return self.manifest.status


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _peak_memory_mb() -> Optional[float]:
    try:
        import psutil

        info = psutil.Process().memory_info()
        peak = getattr(info, "peak_wset", None) or getattr(info, "rss", None)
        return round(peak / 1e6, 1) if peak else None
    except Exception:
        return None


class _Stages:
    def __init__(self, manifest: ManifestV1, on_stage: Optional[Callable[[str], None]] = None):
        self.manifest = manifest
        self.on_stage = on_stage

    @contextmanager
    def stage(self, name: str):
        if self.on_stage is not None:
            try:
                self.on_stage(name)
            except Exception:
                pass  # a progress display must never break a run
        start = time.perf_counter()
        timing = StageTiming(name=name, seconds=0.0)
        try:
            yield timing
        except Exception as e:
            timing.ok = False
            timing.error = f"{type(e).__name__}: {e}"
            raise
        finally:
            timing.seconds = round(time.perf_counter() - start, 3)
            self.manifest.stages.append(timing)


def _run_id(ticker: str, started: datetime, record_hash: Optional[str]) -> str:
    stamp = started.strftime("%Y%m%dT%H%M%S") + f"{started.microsecond // 1000:03d}Z"
    return f"{ticker}_{stamp}_{(record_hash or 'nohash')[:8]}"


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = obj.model_dump_json(indent=2) if hasattr(obj, "model_dump_json") else json.dumps(obj, indent=2, default=str)
    path.write_text(text, encoding="utf-8")


def _section_result(section: str, model: str, r: CheckedResult) -> SectionResult:
    g = r.grounding
    return SectionResult(
        section=section, model=model, passed=r.passed, attempts=r.attempts,
        figures_checked=g.checked if g else 0, figures_unmatched=len(g.unmatched) if g else 0,
        violations=r.violations, tokens_per_second=r.tokens_per_second,
        prompt_tokens=r.prompt_tokens, completion_tokens=r.completion_tokens,
        reasoning_tokens=r.reasoning_tokens, rate_limit_wait_s=r.rate_limit_wait_s,
        seconds=r.seconds, call_group=r.call_group,
    )


def _finish(result: RunResult, runs_root: Path) -> RunResult:
    m = result.manifest
    m.finished_at = _now().isoformat(timespec="seconds")
    m.peak_memory_mb = _peak_memory_mb()
    run_dir = runs_root / m.run_id
    _write_json(run_dir / "manifest.json", m)
    result.run_dir = run_dir
    return result


def _stopped_reason(models) -> str:
    """Why the current narration models were abandoned mid-run, for the manifest."""
    for tag in dict.fromkeys([models.base, models.interpretive]):
        if client.is_groq(tag) and client.quota_exhausted_for(tag) is not None:
            return f"'{tag}' ran out of its daily token quota during the run"
    return f"'{models.base}' stopped answering during the run"


def _render_outputs(report: dict, base: Path, theme: Optional[str] = None) -> dict[str, Path]:
    from agent.report.render_html import render_html
    from agent.report.render_markdown import render_markdown

    base.parent.mkdir(parents=True, exist_ok=True)
    md_path, html_path = base.with_suffix(".md"), base.with_suffix(".html")
    for path in (md_path, html_path):
        if path.exists():
            raise FileExistsError(f"{path} already exists; rendered reports are immutable")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    html_path.write_text(render_html(report, theme), encoding="utf-8")
    return {"md": md_path, "html": html_path}


def run(opts: RunOptions) -> RunResult:
    ticker = opts.ticker.upper()
    runs_root = Path(opts.runs_dir or settings.runs_dir)
    reports_root = Path(opts.reports_dir or settings.reports_dir)
    started = _now()
    manifest = ManifestV1(
        run_id=_run_id(ticker, started, None), ticker=ticker, status="failed",
        started_at=started.isoformat(timespec="seconds"), tool_version=__version__,
        renderer_version=RENDERER_VERSION, narration="llm" if opts.use_llm else "skipped",
        report_theme=opts.theme or settings.report_theme,
    )
    result = RunResult(manifest=manifest)
    stages = _Stages(manifest, opts.on_stage)

    # --- ingest
    try:
        with stages.stage("ingest"):
            if opts.snapshot_sha256:
                snap = snapshot_store.load(opts.snapshot_sha256, ticker, root=opts.snapshots_dir)
                ing = IngestResult(snapshot=snap, path=None, reused=True)
            else:
                ing = ingest(ticker, refresh=opts.refresh, source=opts.source, root=opts.snapshots_dir)
    except Exception as e:
        manifest.status_reason = f"ingestion failed: {type(e).__name__}: {e}"
        return _finish(result, runs_root)
    snap = ing.snapshot
    manifest.stale = ing.stale
    manifest.snapshot_sha256 = snap.sha256
    manifest.snapshot_fetched_at = snap.fetched_at
    manifest.snapshot_age_hours = round(snapshot_store.age_hours(snap), 2)
    if ing.stale:
        manifest.status_reason = f"stale: fetch failed ({ing.fetch_error}); using cached snapshot"

    # --- analyze
    try:
        with stages.stage("analyze"):
            record = build_record(snap)
    except Exception as e:
        manifest.status_reason = f"analysis failed: {type(e).__name__}: {e}"
        return _finish(result, runs_root)
    result.record = record
    manifest.analysis_sha256 = record.sha256
    manifest.run_id = _run_id(ticker, started, record.sha256)
    run_dir = runs_root / manifest.run_id
    _write_json(run_dir / "record.json", record)

    # --- narrate + ground
    narratives = {s: SKIPPED for s in narrate.SECTIONS}
    audit: dict[str, list[str]] = {}
    held = False
    if opts.use_llm:
        manifest.prompt_versions = narrate.prompt_versions()
        try:
            with stages.stage("resolve_models"):
                models = resolve(opts.model, opts.interpretive_model,
                                 allow_fallback=opts.allow_model_fallback, allow_unpinned=opts.allow_unpinned)
        except ModelError as e:
            manifest.status_reason = f"model unavailable: {e}"
            manifest.models_tried = e.tried
            return _finish(result, runs_root)

        with stages.stage("narrate"):
            sections = narrate.narrate_all(record, models.base, models.interpretive, on_section=opts.on_section)
            # A model answered nothing for some section (outage, or its daily token quota ran
            # out mid-run). Redo the whole report with the next model in the fallback chain,
            # so a report never mixes two models, and keep going down the chain if that one
            # stops too.
            while models.can_fallback and any(client.transport_failed(r) for _, r in sections.values()):
                why = _stopped_reason(models)
                if models.fallback_reason:
                    why = f"{models.fallback_reason}; {why}"
                try:
                    models = fallback(why, allow_unpinned=opts.allow_unpinned, tried=models.tried)
                except ModelError as e:
                    manifest.status_reason = f"model unavailable: {e}"
                    manifest.models = models.pins
                    manifest.models_tried = e.tried or models.tried
                    return _finish(result, runs_root)
                sections = narrate.narrate_all(record, models.base, models.interpretive, on_section=opts.on_section)
        manifest.models = models.pins
        manifest.models_tried = models.tried
        manifest.model_fallback_used = models.fallback_used
        manifest.model_fallback_reason = models.fallback_reason
        if models.fallback_used:
            note = f"fallback model {models.base} used: {models.fallback_reason}"
            manifest.status_reason = f"{manifest.status_reason}; {note}" if manifest.status_reason else note
        section_results = [_section_result(name, model, r) for name, (model, r) in sections.items()]
        manifest.retries = sum(r.retries for _, r in sections.values())
        manifest.validator = ValidatorResult(
            passed=all(s.passed for s in section_results),
            figures_checked=sum(s.figures_checked for s in section_results),
            figures_failed=sum(s.figures_unmatched for s in section_results),
            sections=section_results,
        )
        # A failed non-blocking section (the glossary) is dropped, never shown, and the report
        # falls back to deterministic text for it; any other failed section holds the run.
        narratives = {name: (r.text if r.passed or name not in narrate.NON_BLOCKING else "")
                      for name, (_, r) in sections.items()}
        audit = {name: r.first_violations for name, (_, r) in sections.items() if r.passed and r.first_violations}
        held = any(not r.passed for name, (_, r) in sections.items() if name not in narrate.NON_BLOCKING)
        _write_json(run_dir / "narratives.json", {
            name: {"model": model, "passed": r.passed, "attempts": r.attempts, "text": r.text,
                   "violations": r.violations, "first_draft_violations": r.first_violations,
                   "grounded_figures": [vars(g) for g in (r.grounding.matched if r.grounding else [])]}
            for name, (model, r) in sections.items()
        })
    else:
        manifest.validator = ValidatorResult(passed=True)

    manifest.status = "held" if held else "ok"
    if held:
        failed = [s.section for s in manifest.validator.sections
                  if not s.passed and s.section not in narrate.NON_BLOCKING]
        manifest.status_reason = f"held: grounding check failed for {', '.join(failed)}"

    # --- render
    report = assemble_report(record, narratives, manifest, audit)
    result.report = report
    try:
        with stages.stage("render"):
            if held:
                held_dir = reports_root / "held" / manifest.run_id
                from agent.report.render_markdown import render_markdown

                held_dir.mkdir(parents=True, exist_ok=True)
                (held_dir / "draft.md").write_text(render_markdown(report), encoding="utf-8")
                _write_json(held_dir / "review.json", {
                    "run_id": manifest.run_id,
                    "reason": manifest.status_reason,
                    "sections": [s.model_dump() for s in manifest.validator.sections if not s.passed],
                })
                result.held_dir = held_dir
                outputs = {"draft_md": held_dir / "draft.md", "review": held_dir / "review.json"}
            else:
                outputs = _render_outputs(report, reports_root / manifest.run_id, manifest.report_theme)
    except Exception as e:
        manifest.status = "failed"
        manifest.status_reason = f"render failed: {type(e).__name__}: {e}"
        return _finish(result, runs_root)

    # PDF is its own stage: a missing browser costs the PDF, not the MD and HTML.
    if not held and opts.pdf:
        try:
            with stages.stage("render_pdf"):
                from agent.report.render_pdf import labels, render_pdf

                pdf_path = outputs["html"].with_suffix(".pdf")
                render_pdf(outputs["html"], pdf_path, **labels(report),
                           theme=manifest.report_theme)
                outputs["pdf"] = pdf_path
        except Exception as e:
            note = f"PDF export failed: {type(e).__name__}: {e}"
            manifest.status_reason = f"{manifest.status_reason}; {note}" if manifest.status_reason else note
    result.outputs = outputs
    manifest.outputs = {str(p): file_hash(p) for p in outputs.values()}
    return _finish(result, runs_root)
