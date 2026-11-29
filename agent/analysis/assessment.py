"""The beginner's scorecard (six yes/no-style questions on the cover) and the risk monitor
(what to watch, and the level at which to reassess). Rule-based and deterministic, like
the flags: every threshold is a constant here and is printed next to its result.

Text fields carry no figures; every number is a separate field, so the record indexes it
and the narration can only cite it as computed.
"""
from __future__ import annotations

from typing import Optional

# (pass at, fail beyond) per scorecard check; direction says which way is good.
GROWTH_PASS, GROWTH_FAIL = 5.0, 0.0
MARGIN_PASS, MARGIN_FAIL = 15.0, 5.0
LENDER_ROE_PASS, LENDER_ROE_FAIL = 12.0, 8.0
CONVERSION_PASS, CONVERSION_FAIL = 80.0, 50.0
LEVERAGE_PASS, LEVERAGE_FAIL = 1.0, 3.0
DILUTION_PASS, DILUTION_FAIL = 0.0, 5.0

CONVERSION_TRIGGER = 80.0
MARGIN_TRIGGER_DROP = 3.0
LENDER_ROE_TRIGGER_DROP = 3.0
SBC_TRIGGER_RISE = 5.0
LEVERAGE_TRIGGER = 3.0
COVERAGE_TRIGGER = 5.0
CONCENTRATION_SHOWN_FROM = 40.0
CONCENTRATION_TRIGGER_RISE = 5.0


def _last(values) -> Optional[float]:
    clean = [v for v in values or [] if v is not None]
    return clean[-1] if clean else None


def _status(value: Optional[float], pass_at: float, fail_at: float, higher_is_better: bool) -> str:
    if value is None:
        return "n/a"
    if higher_is_better:
        return "pass" if value >= pass_at else ("fail" if value < fail_at else "mixed")
    return "pass" if value <= pass_at else ("fail" if value > fail_at else "mixed")


def _check(name, question, measure, value, kind, pass_at, fail_at, higher_is_better, note=None, status=None) -> dict:
    return {
        "name": name, "question": question, "measure": measure, "value": value, "kind": kind,
        "pass_at": pass_at, "fail_at": fail_at, "higher_is_better": higher_is_better,
        "status": status or _status(value, pass_at, fail_at, higher_is_better), "note": note,
    }


def scorecard(metrics: dict, valuation: dict) -> list[dict]:
    labels = metrics.get("labels") or []
    span = f"{labels[0]}–{labels[-1]}" if len(labels) >= 2 else ""
    ttm = metrics.get("ttm") or {}
    lender = bool(metrics.get("balance_sheet_lender"))
    margin = ttm.get("operating_margin_pct") if ttm.get("operating_margin_pct") is not None else _last(metrics.get("operating_margin_pct"))
    rows = [
        _check("Growing", "Are sales growing?", f"Revenue CAGR {span}", metrics.get("revenue_cagr_pct"), "pct",
               GROWTH_PASS, GROWTH_FAIL, True),
    ]
    if lender:  # a lender has no operating margin in the usual sense; return on equity is its yardstick
        rows.append(_check("Profitable", "Is it profitable?", "Return on equity, latest year", _last(metrics.get("roe_pct")),
                           "pct", LENDER_ROE_PASS, LENDER_ROE_FAIL, True))
    else:
        rows.append(_check("Profitable", "Is it profitable?", "Operating margin, latest", margin, "pct", MARGIN_PASS, MARGIN_FAIL, True))
    if lender:
        rows.append(_check("Cash-backed", "Do profits arrive as cash?", "FCF conversion", None, "pct",
                           CONVERSION_PASS, CONVERSION_FAIL, True, note="Not meaningful for a lender, whose cash flows include customers' deposits."))
        rows.append(_check("Safe balance sheet", "Could it survive a bad year?", "Net debt ÷ EBIT", None, "x",
                           LEVERAGE_PASS, LEVERAGE_FAIL, False, note="Not meaningful for a lender; see the capital ratios in its filings."))
    else:
        rows.append(_check("Cash-backed", "Do profits arrive as cash?", "FCF conversion, latest year",
                           _last(metrics.get("fcf_conversion_pct")), "pct", CONVERSION_PASS, CONVERSION_FAIL, True))
        nd, nd_ebit = metrics.get("net_debt"), metrics.get("net_debt_to_ebit")
        if nd is not None and nd < 0:
            rows.append(_check("Safe balance sheet", "Could it survive a bad year?", "Net debt ÷ EBIT", nd_ebit, "x",
                               LEVERAGE_PASS, LEVERAGE_FAIL, False, note="Net cash: more cash and investments than debt.", status="pass"))
        else:
            rows.append(_check("Safe balance sheet", "Could it survive a bad year?", "Net debt ÷ EBIT", nd_ebit, "x",
                               LEVERAGE_PASS, LEVERAGE_FAIL, False))
    rows.append(_check("Owner-friendly", "Is each share's slice growing?", f"Share count change {span}",
                       metrics.get("share_count_change_pct"), "pct", DILUTION_PASS, DILUTION_FAIL, False))
    fv = valuation.get("fair_value") or {}
    price_status = {"Within entry zone": "pass", "Below base value": "pass",
                    "Watchlist: above base value": "mixed", "Priced above bull case": "fail"}.get(fv.get("rating"), "n/a")
    rows.append(_check("Sensibly priced", "Is the price below its value?", "Price above (+) or below (−) base value",
                       fv.get("price_above_base_pct"), "pct", 0.0, None, False,
                       note=fv.get("rating") or "No fair value could be computed.", status=price_status))
    return rows


def _risk(name, measure, value, kind, direction, trigger, why) -> dict:
    breached = value is not None and trigger is not None and (value < trigger if direction == "below" else value > trigger)
    return {"name": name, "measure": measure, "value": value, "kind": kind, "direction": direction,
            "trigger": trigger, "status": "watch" if breached else "ok", "why": why}


def risk_monitor(metrics: dict, valuation: dict, segments: Optional[dict]) -> list[dict]:
    rows = []
    lender = bool(metrics.get("balance_sheet_lender"))
    ttm = metrics.get("ttm") or {}

    growth = _last(metrics.get("revenue_growth_pct"))
    if growth is not None:
        rows.append(_risk("Demand fades", "Revenue growth, latest year", growth, "pct", "below", 0.0,
                          "Falling sales are usually the first sign that customers are going elsewhere."))
    margin = ttm.get("operating_margin_pct") if ttm.get("operating_margin_pct") is not None else _last(metrics.get("operating_margin_pct"))
    if margin is not None:
        rows.append(_risk("Margins get competed away", "Operating margin", margin, "pct", "below",
                          round(margin - MARGIN_TRIGGER_DROP, 1),
                          "A shrinking margin can mean rivals are forcing prices down or costs are rising."))
    roe = _last(metrics.get("roe_pct"))
    if lender and roe is not None:  # a lender's yardstick in place of a margin
        rows.append(_risk("Returns on equity slip", "Return on equity", roe, "pct", "below", round(roe - LENDER_ROE_TRIGGER_DROP, 1),
                          "For a lender, falling returns usually mean rising loan losses or thinner lending margins."))
    conversion = _last(metrics.get("fcf_conversion_pct"))
    if conversion is not None and not lender:
        rows.append(_risk("Profits stop turning into cash", "FCF conversion", conversion, "pct", "below", CONVERSION_TRIGGER,
                          "Profit that doesn't arrive as cash can't pay dividends, buy back shares or repay debt."))
    sbc = metrics.get("sbc_pct_of_operating_income")
    if sbc is not None:
        rows.append(_risk("Stock pay dilutes owners", "Stock-based pay as % of operating income", sbc, "pct", "above",
                          round(sbc + SBC_TRIGGER_RISE, 1),
                          "Paying staff in new shares shrinks every existing owner's slice."))
    if not lender:
        nd = metrics.get("net_debt")
        if nd is not None and nd < 0:
            rows.append(_risk("Net cash turns into debt", "Net cash", -nd, "money", "below", 0.0,
                              "A cash cushion lets a company keep investing through a bad year."))
        elif metrics.get("net_debt_to_ebit") is not None:
            rows.append(_risk("Debt becomes a burden", "Net debt ÷ EBIT", metrics["net_debt_to_ebit"], "x", "above", LEVERAGE_TRIGGER,
                              "Above this, a downturn could force the company to cut investment or raise money."))
        coverage = metrics.get("interest_coverage")
        if coverage is not None and (nd or 0) > 0:
            rows.append(_risk("Interest bills bite", "Interest coverage", coverage, "x", "below", COVERAGE_TRIGGER,
                              "Thin coverage leaves little room if profits dip or rates rise."))
    shares = metrics.get("share_count_change_pct")
    if shares is not None:
        rows.append(_risk("Share count starts rising", "Diluted share count change", shares, "pct", "above", 0.0,
                          "More shares means each existing share owns less of the profit."))
    if segments and segments.get("lines"):
        top = max(segments["lines"], key=lambda l: l.get("pct_of_revenue_latest") or 0)
        share = top.get("pct_of_revenue_latest")
        if share is not None and share >= CONCENTRATION_SHOWN_FROM:
            rows.append(_risk(f"Too much rests on {top['name']}", f"{top['name']} share of revenue", share, "pct", "above",
                              round(share + CONCENTRATION_TRIGGER_RISE, 1),
                              "The more one product carries the business, the harder one bad cycle hits."))
    fv = valuation.get("fair_value") or {}
    if fv.get("price_above_base_pct") is not None and fv.get("bull_value") and fv.get("base_value"):
        bull_gap = round(100 * (fv["bull_value"] / fv["base_value"] - 1), 1)
        rows.append(_risk("Price runs ahead of value", "Price above (+) or below (−) base value", fv["price_above_base_pct"], "pct", "above", bull_gap,
                          "Above the bull-case value, the price needs better-than-hoped results to pay off."))
    return rows


def build_assessment(metrics: dict, valuation: dict, segments: Optional[dict]) -> dict:
    return {"scorecard": scorecard(metrics, valuation), "risk_monitor": risk_monitor(metrics, valuation, segments)}
