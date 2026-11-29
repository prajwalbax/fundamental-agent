"""Render one finished run in every report theme, to compare looks side by side.

Nothing is re-fetched or re-narrated: the report is rebuilt from the run's stored
record.json, narratives.json and manifest.json exactly as the orchestrator built it, so
every theme shows identical content. The PDFs go to their own folder
(settings.theme_previews_dir, default theme-previews/) as <TICKER>_<theme>.pdf, with the
HTML versions in its html/ subfolder. They may be overwritten; they are not released reports.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from agent.config import settings
from agent.contracts.manifest import ManifestV1
from agent.contracts.record import AnalysisRecordV1
from agent.report.builder import SKIPPED, assemble_report
from agent.report.themes import THEMES, get_theme


@dataclass
class Preview:
    theme: str
    html: Path
    pdf: Optional[Path] = None
    pages: Optional[int] = None
    raster: Optional[int] = None  # image patterns, images and soft masks; should be 0
    error: Optional[str] = None


def newest_run(runs_dir: Optional[Path] = None, ticker: Optional[str] = None) -> Path:
    """The most recent run with status ok that has a stored record (optionally for one ticker)."""
    root = Path(runs_dir or settings.runs_dir)
    for d in sorted((p for p in root.glob("*/") if p.is_dir()), key=lambda p: p.name.split("_", 1)[-1], reverse=True):
        if ticker and not d.name.upper().startswith(ticker.upper() + "_"):
            continue
        m = d / "manifest.json"
        if m.exists() and (d / "record.json").exists() and json.loads(m.read_text(encoding="utf-8")).get("status") == "ok":
            return d
    raise FileNotFoundError(f"no finished run{' for ' + ticker.upper() if ticker else ''} under {root}")


def report_from_run(run_dir: Path) -> dict:
    from agent.llm.narrate import NON_BLOCKING

    manifest = ManifestV1.model_validate_json((run_dir / "manifest.json").read_text(encoding="utf-8"))
    record = AnalysisRecordV1.model_validate_json((run_dir / "record.json").read_text(encoding="utf-8"))
    stored = {}
    path = run_dir / "narratives.json"
    if path.exists():
        stored = json.loads(path.read_text(encoding="utf-8"))
    if stored:
        # Same rule as the orchestrator: a failed non-blocking section is dropped.
        narratives = {name: (s["text"] if s.get("passed") or name not in NON_BLOCKING else "")
                      for name, s in stored.items()}
        audit = {name: s["first_draft_violations"] for name, s in stored.items()
                 if s.get("passed") and s.get("first_draft_violations")}
    else:
        from agent.llm.narrate import SECTIONS

        narratives, audit = {s: SKIPPED for s in SECTIONS}, {}
    return assemble_report(record, narratives, manifest, audit)


def raster_objects(pdf_path: Path) -> int:
    """Image tiling patterns, images and soft masks in a PDF. Chromium writes these when CSS
    it cannot express as vectors reaches print (gradients in clipped boxes, gradient text,
    blurred shadows, translucent gradient layers); some viewers draw them with hairlines and
    they bloat the file. Every theme's print CSS keeps this at 0."""
    data = Path(pdf_path).read_bytes()
    return sum(len(re.findall(p, data)) for p in (rb"/PatternType\s*1\b", rb"/Subtype\s*/Image\b", rb"/SMask\b"))


def count_pages(pdf_path: Path) -> int:
    """Page objects in a Chromium-written PDF (no PDF library needed)."""
    return len(re.findall(rb"/Type\s*/Page(?![s\w])", pdf_path.read_bytes()))


def render_previews(run_dir: Path, out_dir: Optional[Path] = None, themes: Optional[list[str]] = None,
                    pdf: bool = True) -> list[Preview]:
    from agent.report.render_html import render_html

    names = themes or list(THEMES)
    for name in names:
        get_theme(name)  # fail before rendering anything on an unknown name
    report = report_from_run(run_dir)
    out = Path(out_dir or settings.theme_previews_dir)
    (out / "html").mkdir(parents=True, exist_ok=True)
    prof = report["profile"]
    results = []
    for name in names:
        stem = f"{prof.ticker}_{name}"
        html_path = out / "html" / f"{stem}.html"
        html_path.write_text(render_html(report, name), encoding="utf-8")
        preview = Preview(theme=name, html=html_path)
        if pdf:
            try:
                from agent.report.render_pdf import labels, render_pdf

                pdf_path = out / f"{stem}.pdf"
                render_pdf(html_path, pdf_path, **labels(report), theme=name)
                preview.pdf, preview.pages = pdf_path, count_pages(pdf_path)
                preview.raster = raster_objects(pdf_path)
            except Exception as e:
                preview.error = f"{type(e).__name__}: {e}"
        results.append(preview)
    return results
