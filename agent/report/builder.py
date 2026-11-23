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


# (row label, metrics key, display kind, TTM key or None). Values come straight from the
# record; the renderer only formats them.
FINANCIAL_ROWS = (
    ("Revenue", "revenue", "money", "revenue"),
    ("Revenue growth", "revenue_growth_pct", "pct", None),
    ("Gross margin", "gross_margin_pct", "pct", "gross_margin_pct"),
    ("Operating income", "operating_income", "money", None),
    ("Operating margin", "operating_margin_pct", "pct", "operating_margin_pct"),
    ("Net income", "net_income", "money", "net_income"),
    ("Net margin", "net_margin_pct", "pct", None),
    ("Diluted EPS", "eps_diluted", "eps", "eps_diluted"),
    ("Operating cash flow", "operating_cash_flow", "money", "operating_cash_flow"),
    ("Capital expenditure", "capex", "money", "capex"),
    ("Free cash flow", "free_cash_flow", "money", "free_cash_flow"),
    ("FCF conversion (FCF ÷ net income)", "fcf_conversion_pct", "pct", None),
    ("Capex as % of revenue", "capex_pct_of_revenue", "pct", None),
    ("Stock-based compensation", "stock_based_comp", "money", None),
    ("Owner cash (FCF − SBC)", "owner_cash", "money", "owner_cash"),
)

OWNERSHIP_ROWS = (
    ("Return on equity", "roe_pct", "pct"),
    ("Shareholders' equity", "stockholders_equity", "money"),
    ("Diluted shares", "diluted_shares", "count"),
    ("FCF per share", "fcf_per_share", "eps"),
    ("Dividends paid", "dividends_paid", "money"),
    ("Share buybacks", "buybacks", "money"),
)

CHAPTERS = (
    ("read", "How to read this report"),
    ("business", "The business"),
    ("moat", "Competitive position"),
    ("financials", "Financial record and earnings quality"),
    ("strength", "Financial strength and capital allocation"),
    ("flags", "Red and green flags"),
    ("valuation", "Valuation: what is the price asking?"),
    ("verdict", "Verdict"),
    ("glossary", "Glossary"),
    ("method", "Methodology and sources"),
)


def _rows(metrics: dict, spec) -> list[dict]:
    out = []
    for item in spec:
        label, key, kind = item[0], item[1], item[2]
        values = metrics.get(key) or []
        if not any(v is not None for v in values):
            continue  # e.g. no equity data in an older snapshot: drop the row, don't print dashes
        row = {"label": label, "kind": kind, "values": values}
        if len(item) > 3:
            ttm = metrics.get("ttm") or {}
            row["ttm"] = ttm.get(item[3]) if item[3] else None
        out.append(row)
    return out


def _first_last(values: list) -> tuple:
    clean = [v for v in values or [] if v is not None]
    return (clean[0], clean[-1]) if len(clean) >= 2 else (None, None)


def moat_evidence(metrics: dict, segments: Optional[dict]) -> list[dict]:
    """The numbers a moat argument leans on, first year vs latest, with what each shows."""
    labels = metrics.get("labels") or []
    span = f"{labels[0]} → {labels[-1]}" if len(labels) >= 2 else ""
    rows = []
    for name, key, meaning in (
        ("Gross margin", "gross_margin_pct", "Pricing power: what customers pay above the direct cost of the product."),
        ("Operating margin", "operating_margin_pct", "Scale and efficiency: profit left after running the whole business."),
        ("SBC as % of operating income", "sbc_pct_of_operating_income_series", "How much of the profit is paid to staff in shares."),
    ):
        first, last = _first_last(metrics.get(key))
        if first is not None:
            rows.append({"name": name, "span": span, "first": first, "last": last, "kind": "pct", "meaning": meaning})
    if metrics.get("revenue_cagr_pct") is not None:
        rows.append({"name": "Revenue CAGR", "span": span, "first": metrics.get("revenue_cagr_ex_latest_year_pct"),
                     "last": metrics["revenue_cagr_pct"], "kind": "pct", "first_label": "excl. latest year",
                     "meaning": "Demand: whether customers keep buying more each year."})
    if segments and segments.get("lines"):
        top = max(segments["lines"], key=lambda l: l.get("pct_of_revenue_latest") or 0)
        rows.append({"name": f"Largest segment: {top['name']}", "span": segments["fiscal_year_label"], "first": None,
                     "last": top.get("pct_of_revenue_latest"), "kind": "pct",
                     "meaning": "Concentration: how much of the business depends on one product line."})
    return rows


def glossary(narratives: dict[str, str]) -> list[dict]:
    from agent.llm.narrate import parse_glossary

    return parse_glossary(narratives.get("glossary") or "")


def assemble_report(record: AnalysisRecordV1, narratives: dict[str, str], manifest: ManifestV1,
                    narration_audit: Optional[dict[str, list[str]]] = None) -> dict:
    metrics = record.metrics
    return {
        "chapters": CHAPTERS,
        "financial_rows": _rows(metrics, FINANCIAL_ROWS),
        "ownership_rows": _rows(metrics, OWNERSHIP_ROWS),
        "moat_evidence": moat_evidence(metrics, record.segments),
        "glossary": glossary(narratives),
        "skipped_text": SKIPPED,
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
