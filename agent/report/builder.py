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

BRAND = "fundanalyst.in"
# Printed on the cover and in the footer of every PDF page.
WATERMARK = ("This report is for education only and is not investment advice, so check the "
             "company's own filings before you act on anything in it.")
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

# Dividends, buybacks and the share count are charted beside this table, with values.
OWNERSHIP_ROWS = (
    ("Return on equity", "roe_pct", "pct"),
    ("Shareholders' equity", "stockholders_equity", "money"),
    ("FCF per share", "fcf_per_share", "eps"),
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


# The report is eleven questions, one per printed page, told as a story with a clean start
# and a climax: the setup (what is this business?), the evidence (are its numbers healthy?),
# the tension (what does the price ask?) and the climax (is it worth owning at this price?).
# Every page opens with the question, why it matters and a short answer computed from the
# record, so a reader can follow the whole story from the openers alone.
# (key, phase, question, why it matters). "{name}" is the company name.
QUESTIONS = (
    ("sells", "The setup", "What does {name} actually sell?",
     "Before judging a company, know who pays it, for what, and which product lines bring in the money."),
    ("moat", "The setup", "What stops rivals from taking its profits?",
     "High profits attract competitors. Profits only last if there is something rivals cannot copy."),
    ("growth", "The evidence", "Is it growing, and is the growth real?",
     "Growth is what lets profits compound. Growth that comes from one strong year is not the same thing."),
    ("cash", "The evidence", "Do the profits arrive as real cash?",
     "Accounting profit is an estimate; cash is a fact. Only cash pays dividends, buys back shares and repays debt."),
    ("safety", "The evidence", "Could it survive a bad year?",
     "Every business meets a downturn eventually. The balance sheet decides whether it bends or breaks."),
    ("owners", "The evidence", "Is each share becoming worth more?",
     "What management does with the cash decides whether a growing company also grows your slice of it."),
    ("flags", "The evidence", "What do the warning lights say?",
     "Rule-based checks surface strengths and worries, scored by how lasting and how important each one is."),
    ("price", "The tension", "What is today's price betting on?",
     "A great business can still be a poor investment at the wrong price. First, work out what the price already assumes."),
    ("worth", "The tension", "What is one share actually worth?",
     "Value is a range, not a point: worse, as expected, or better."),
    ("risks", "The tension", "What would change the story?",
     "Every thesis can break. Name the warning signs now, and the level at which to look again."),
    ("verdict", "The climax", "So, is it worth owning at this price?",
     "Ten answers, one judgement: the business, its numbers and its price, weighed together."),
)
# Which scorecard check (assessment.scorecard name) answers a question. All six checks are
# phrased so that "pass" means "yes".
QUESTION_CHECKS = {
    "moat": "Profitable", "growth": "Growing", "cash": "Cash-backed",
    "safety": "Safe balance sheet", "owners": "Owner-friendly", "worth": "Sensibly priced",
}
# How a check reads in the climax recap: (when it passes, when it fails).
CHECK_PHRASES = {
    "Growing": ("Sales are growing", "Sales are not growing"),
    "Profitable": ("Solidly profitable", "Profits are thin"),
    "Cash-backed": ("Profits arrive as cash", "Profits are not turning into cash"),
    "Safe balance sheet": ("Could survive a bad year", "Balance sheet is stretched"),
    "Owner-friendly": ("Each share's slice is growing", "Shares are being diluted"),
    "Sensibly priced": ("Price is below its value", "Price is above its value"),
}
ANSWER_WORDS = {"pass": "Yes", "fail": "No", "mixed": "Partly", "n/a": "Can't tell"}
RATING_STATUS = {"Within entry zone": "pass", "Below base value": "pass",
                 "Watchlist: above base value": "mixed", "Priced above bull case": "fail"}
WORDS_PER_MINUTE = 200


def _pct(v) -> str:
    return "n/a" if v is None else f"{v:g}%"


def _phrase(check: dict) -> str:
    yes, no = CHECK_PHRASES.get(check["name"], (check["question"], check["question"]))
    if check["status"] in ("pass", "fail"):
        return yes if check["status"] == "pass" else no
    return f"{yes}?" if check["status"] == "n/a" else f"Partly: {yes.lower()}"


def questions(record: AnalysisRecordV1, narratives: dict[str, str]) -> dict:
    """Deterministic storyline from the record: the eleven questions, each with a short
    answer, a status for the progress tracker and a one-line recap for the climax page.
    No model text, and every number shown is a record figure."""
    metrics, valuation = record.metrics or {}, record.valuation or {}
    checks = {c["name"]: dict(c, answer=ANSWER_WORDS.get(c["status"], "Can't tell"), phrase=_phrase(c))
              for c in (record.assessment or {}).get("scorecard", [])}
    answers: dict[str, dict] = {}

    for key, check_name in QUESTION_CHECKS.items():
        if check_name in checks:
            c = checks[check_name]
            answers[key] = {"kind": "checks", "checks": [c], "status": c["status"], "recap": c["phrase"]}

    segments = record.segments or {}
    gm = [v for v in metrics.get("gross_margin_pct") or [] if v is not None]
    if segments.get("lines"):
        top = max(segments["lines"], key=lambda l: l.get("pct_of_revenue_latest") or 0)
        answers["sells"] = {"kind": "segments", "status": "info", "top": top["name"],
                            "top_pct": top.get("pct_of_revenue_latest"), "lines": len(segments["lines"]),
                            "gross_margin": gm[-1] if gm else None,
                            "recap": f"{top['name']} brings in {_pct(top.get('pct_of_revenue_latest'))} of revenue"}
    elif gm:
        answers["sells"] = {"kind": "segments", "status": "info", "top": None, "top_pct": None, "lines": 0,
                            "gross_margin": gm[-1], "recap": f"Keeps {_pct(gm[-1])} of sales after direct costs"}

    flags = record.flags or []
    green = sum(1 for f in flags if f.get("tag") == "green")
    red = len(flags) - green
    answers["flags"] = {"kind": "flags", "green": green, "red": red,
                        "status": "pass" if red == 0 else ("mixed" if green >= red else "fail"),
                        "recap": f"{green} green and {red} red flag{'' if red == 1 else 's'}"}

    implied = (valuation.get("reverse_dcf") or {}).get("implied_growth_pct")
    cagr = metrics.get("revenue_cagr_pct")
    if implied is not None:
        # The price asks for no more growth than the company delivered (pass), up to half as
        # much again (mixed), or more than that (fail).
        status = "n/a" if cagr is None else ("pass" if implied <= cagr else ("mixed" if implied <= cagr * 1.5 else "fail"))
        labels = metrics.get("labels") or []
        answers["price"] = {"kind": "implied", "implied": implied, "cagr": cagr, "status": status,
                            "span": f"{labels[0]}–{labels[-1]}" if len(labels) >= 2 else "",
                            "recap": f"Price assumes {_pct(implied)} yearly cash-flow growth"}

    risk_rows = (record.assessment or {}).get("risk_monitor", [])
    if risk_rows:
        watching = [r["name"] for r in risk_rows if r.get("status") == "watch"]
        answers["risks"] = {"kind": "risks", "watch": len(watching), "total": len(risk_rows), "names": watching,
                            "status": "pass" if not watching else ("mixed" if len(watching) <= 2 else "fail"),
                            "recap": f"{len(watching)} of {len(risk_rows)} warning signs flashing"}

    fv = valuation.get("fair_value") or {}
    if fv.get("rating"):
        answers["verdict"] = {"kind": "fair_value", "rating": fv["rating"], "base": fv.get("base_value"),
                              "bear": fv.get("bear_value"), "bull": fv.get("bull_value"), "price": fv.get("price"),
                              "status": RATING_STATUS.get(fv["rating"], "n/a"), "recap": fv["rating"]}

    name = record.profile.name if record.profile else "the company"
    items = [{"key": k, "number": i + 1, "phase": phase, "question": q.format(name=name), "why": why,
              "status": (answers.get(k) or {}).get("status", "n/a"), "recap": (answers.get(k) or {}).get("recap")}
             for i, (k, phase, q, why) in enumerate(QUESTIONS)]
    words = sum(len(str(t).split()) for t in (narratives or {}).values() if t and t != SKIPPED)
    return {
        "questions": items,
        "by_key": {it["key"]: it for it in items},
        "answers": answers,
        "read_minutes": max(5, round((words + 1500) / WORDS_PER_MINUTE)),  # +1500: tables and chart notes
    }


def glossary(narratives: dict[str, str]) -> list[dict]:
    from agent.llm.narrate import parse_glossary

    return parse_glossary(narratives.get("glossary") or "")


def assemble_report(record: AnalysisRecordV1, narratives: dict[str, str], manifest: ManifestV1,
                    narration_audit: Optional[dict[str, list[str]]] = None) -> dict:
    metrics = record.metrics
    return {
        "story": questions(record, narratives),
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
        "assessment": record.assessment or {"scorecard": [], "risk_monitor": []},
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
        "brand": BRAND,
        "methodology": methodology(),
        "analysis_sha256": record.sha256,
        "snapshot_sha256": record.snapshot_sha256,
    }
