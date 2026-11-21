"""Valuation translation — turns raw multiples into the Lab's "years to earn it back" framing,
plus a reverse DCF, historical P/E range, and peer P/E, so the single fixed-zone gauge isn't the
only lens on price.

yfinance does not reliably expose a sector-median P/E, so the gauge below uses fixed, broad-market
heuristic zones as a fallback, surfaced to the LLM as exactly that: a heuristic, not a
sector-adjusted benchmark, unless real peer data narrowed it (see build_valuation).
"""
from __future__ import annotations

from statistics import median
from typing import Optional

from agent.data.schemas import CompanyData

GAUGE_MAX = 60
GAUGE_ZONES = [
    {"from": 0, "to": 15, "label": "Cheap"},
    {"from": 15, "to": 25, "label": "Fair for average quality"},
    {"from": 25, "to": GAUGE_MAX, "label": "Priced for strong continued growth"},
]

DISCOUNT_RATE = 0.10
TERMINAL_GROWTH = 0.03
DCF_YEARS = 10
IMPLAUSIBLE_GROWTH_PCT = 25.0


def _r(x, digits=1):
    return round(x, digits) if x is not None else None


def _dcf_present_value(fcf0: float, growth_pct: float, discount: float = DISCOUNT_RATE,
                        terminal_growth: float = TERMINAL_GROWTH, years: int = DCF_YEARS) -> float:
    g = growth_pct / 100
    pv = 0.0
    fcf = fcf0
    for year in range(1, years + 1):
        fcf = fcf0 * (1 + g) ** year
        pv += fcf / (1 + discount) ** year
    terminal_fcf = fcf0 * (1 + g) ** years * (1 + terminal_growth)
    terminal_value = terminal_fcf / (discount - terminal_growth)
    pv += terminal_value / (1 + discount) ** years
    return pv


def reverse_dcf_implied_growth(fcf0: Optional[float], market_cap: Optional[float]) -> Optional[dict]:
    """Solve by bisection for the constant annual FCF growth rate over DCF_YEARS that makes the
    DCF value equal market cap at DISCOUNT_RATE. None if FCF isn't positive (the question
    "what growth justifies this price" doesn't have a sensible answer starting from a loss).
    """
    if fcf0 is None or fcf0 <= 0 or market_cap is None or market_cap <= 0:
        return None

    lo, hi = -20.0, 60.0
    if _dcf_present_value(fcf0, hi) < market_cap:
        return {
            "implied_growth_pct": None,
            "note": f"Implied growth exceeds {hi}%/yr for {DCF_YEARS} years — effectively unbounded by this model.",
        }
    for _ in range(60):
        mid = (lo + hi) / 2
        if _dcf_present_value(fcf0, mid) < market_cap:
            lo = mid
        else:
            hi = mid
    implied = round((lo + hi) / 2, 1)
    result = {"implied_growth_pct": implied}
    if implied > IMPLAUSIBLE_GROWTH_PCT:
        result["note"] = (
            f"An implied growth rate this high ({implied}%/yr for {DCF_YEARS} years) usually means the "
            "market is pricing in something beyond the core business as currently classified "
            "(e.g. a new product line, optionality, or a platform bet) — a single-business DCF "
            "can't value that part, so treat this number as a sign the framework has reached its limit, "
            "not as a growth target the core business must hit."
        )
    return result


def build_valuation(data: CompanyData) -> dict:
    v = data.valuation
    years = data.years
    latest = years[-1] if years else None

    pe, pe_basis = (v.trailing_pe, "trailing") if v.trailing_pe else (v.forward_pe, "forward")
    is_profitable = pe is not None and pe > 0

    peer_pes = data.peer_pes or {}
    peer_median_pe = round(median(peer_pes.values()), 1) if peer_pes else None
    zones = GAUGE_ZONES
    is_heuristic = True
    if peer_median_pe:
        zones = [
            {"from": 0, "to": round(peer_median_pe * 0.75, 1), "label": "Cheap vs. peers"},
            {"from": round(peer_median_pe * 0.75, 1), "to": round(peer_median_pe * 1.25, 1), "label": "In line with peers"},
            {"from": round(peer_median_pe * 1.25, 1), "to": max(GAUGE_MAX, round(peer_median_pe * 2, 1)), "label": "Priced above peer median"},
        ]
        is_heuristic = False

    zone = None
    if is_profitable:
        for z in zones:
            if z["from"] <= pe < z["to"]:
                zone = z["label"]
                break
        else:
            zone = zones[-1]["label"]

    if is_profitable:
        note = (
            f"At a {pe_basis} P/E of {_r(pe)}, today's price assumes roughly {round(pe)} years of the "
            f"current profit level to earn back your purchase price if it never grew again."
        )
    elif pe is not None:
        note = (
            f"The {pe_basis} P/E is negative ({_r(pe)}) because the company is currently unprofitable — "
            "the 'years to earn it back' framing doesn't apply until earnings turn positive. "
            "EV/EBITDA or a revenue multiple is a more usable comparison point here."
        )
    else:
        note = "No trailing or forward P/E available from this data source — valuation commentary will be limited."

    hist_pes = data.historical_pes or {}
    hist_values = list(hist_pes.values())
    historical_pe_range = (
        {"min": min(hist_values), "median": round(median(hist_values), 1), "max": max(hist_values), "by_year": hist_pes}
        if hist_values else None
    )

    fcf0 = None
    if latest and latest.operating_cash_flow is not None and latest.capex is not None:
        fcf0 = latest.operating_cash_flow + latest.capex
    reverse_dcf = reverse_dcf_implied_growth(fcf0, data.profile.market_cap)

    earnings_yield_pct = _r(100 / pe, 1) if is_profitable else None
    shareholder_yield_pct = None
    if latest and data.profile.market_cap:
        returned = (latest.buybacks or 0) + (latest.dividends or 0)
        if returned:
            shareholder_yield_pct = _r(100 * abs(returned) / data.profile.market_cap, 1)

    return {
        "trailing_pe": _r(v.trailing_pe),
        "forward_pe": _r(v.forward_pe),
        "ev_to_ebitda": _r(v.ev_to_ebitda),
        "peg_ratio": _r(v.peg_ratio),
        "price_to_book": _r(v.price_to_book),
        "gauge_value": _r(pe) if is_profitable else None,
        "gauge_max": zones[-1]["to"] if zones else GAUGE_MAX,
        "gauge_zones": zones,
        "zone_label": zone,
        "payback_years_note": note,
        "is_heuristic_not_sector_adjusted": is_heuristic,
        "peer_pes": peer_pes,
        "peer_median_pe": peer_median_pe,
        "historical_pe_range": historical_pe_range,
        "reverse_dcf": reverse_dcf,
        "earnings_yield_pct": earnings_yield_pct,
        "shareholder_yield_pct": shareholder_yield_pct,
        "dcf_assumptions": {
            "discount_rate_pct": DISCOUNT_RATE * 100,
            "terminal_growth_pct": TERMINAL_GROWTH * 100,
            "years": DCF_YEARS,
        },
    }
