"""Assembles the one report object every renderer reads (Markdown, HTML, PDF).

The single source of a report is this object: the analysis record, the narratives and
a summary of the run manifest. The pipeline that produces it lives in
agent/orchestrator.py.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from agent.analysis.formulas import methodology
from agent.contracts.manifest import ManifestV1
from agent.contracts.record import AnalysisRecordV1
from agent.data.schemas import SegmentData

WATERMARK = "Internal research draft. Not investment advice."
SKIPPED = "(LLM narration skipped — raw facts only.)"


def _utc_label(iso: Optional[str]) -> Optional[str]:
    if not iso:
        return None
    return datetime.fromisoformat(iso).strftime("%Y-%m-%d %H:%M UTC")


def model_label(manifest: ManifestV1) -> str:
    if manifest.narration == "skipped" or not manifest.models:
        return "none (LLM narration skipped)"
    base = next((m.tag for m in manifest.models if m.role == "base"), None)
    interp = next((m.tag for m in manifest.models if m.role == "interpretive"), None)
    return base if interp in (None, base) else f"{base} (business, moat & verdict: {interp})"


def assemble_report(record: AnalysisRecordV1, narratives: dict[str, str], manifest: ManifestV1,
                    narration_audit: Optional[dict[str, list[str]]] = None) -> dict:
    return {
        "profile": record.profile,
        "metrics": record.metrics,
        "flags": record.flags,
        "valuation": record.valuation,
        "segments": SegmentData.model_validate(record.segments) if record.segments else None,
        "data_sources": record.data_sources,
        "narratives": narratives,
        "narration_audit": narration_audit or {},
        "generated_at": _utc_label(manifest.started_at),
        "as_of": _utc_label(manifest.snapshot_fetched_at),
        "stale": manifest.stale,
        "status": manifest.status,
        "run_id": manifest.run_id,
        "model_name": model_label(manifest),
        "watermark": WATERMARK,
        "methodology": methodology(),
        "analysis_sha256": record.sha256,
        "snapshot_sha256": record.snapshot_sha256,
    }
