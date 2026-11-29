"""analysis.v1: the single structured source of truth for every figure in a report.

The metrics/flags/valuation/segments sections keep exactly the shape the analysis
module has always produced (so renderers and prompts don't change); `figures` is a
flat index of every number in those sections, each with a formula ID and the snapshot
fields it was computed from, so the grounding check can trace a figure in prose back
to where it came from.
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class FigureInputs(BaseModel):
    snapshot_sha256: str
    fields: list[str] = Field(default_factory=list)


class Figure(BaseModel):
    id: str  # dotted path into the record, e.g. "metrics.gross_margin_pct.FY2024"
    value: float
    unit: str  # "usd", "pct", "ratio", "x", "score", "years", "count", "usd_per_share", "as_stated"
    formula_id: str
    inputs: FigureInputs


class ProfileFacts(BaseModel):
    """Company labels and point-in-time figures. Fixed labels, not free text."""

    ticker: str
    name: str
    sector: Optional[str] = None
    industry: Optional[str] = None
    market_cap: Optional[float] = None
    shares_outstanding: Optional[float] = None
    current_price: Optional[float] = None


class SourceText(BaseModel):
    """The only free text that reaches narration: Yahoo's business summary, kept for the
    business and moat stages and always passed to the model fenced as untrusted data
    (agent/llm/untrusted.py). Numbers inside it are never indexed as figures, so the
    model cannot cite them. A documented deviation from the design's "no web text" rule."""

    business_summary: Optional[str] = None
    sha256: Optional[str] = None


class AnalysisRecordV1(BaseModel):
    schema_version: Literal["analysis.v1"] = "analysis.v1"
    snapshot_sha256: str
    profile: ProfileFacts
    source_text: SourceText
    metrics: dict[str, Any]
    flags: list[dict[str, Any]]
    valuation: dict[str, Any]
    segments: Optional[dict[str, Any]] = None
    # The beginner scorecard and the risk monitor (agent/analysis/assessment.py). Optional so
    # records written before it existed still load.
    assessment: Optional[dict[str, Any]] = None
    data_sources: str
    figures: list[Figure]
    sha256: str = ""  # canonical hash of everything above; set by agent.analysis.record

    def figure_map(self) -> dict[str, Figure]:
        return {f.id: f for f in self.figures}

    def labels(self) -> list[str]:
        """Names the narrative may quote verbatim, digits included (e.g. "Microsoft 365
        Commercial Products and Cloud Services"). A number inside one is a name, not a figure."""
        out = [self.profile.name]
        seg = self.segments or {}
        out += [item["name"] for item in seg.get("lines", []) + seg.get("gross_split", [])]
        return [n for n in out if n]
