"""Valuation: reverse DCF (with its assumptions and a sensitivity grid shown, not hidden),
the company's own historical P/E range, a peer P/E comparison when there are enough real
peers to mean something, and the Lab's "years to earn it back" framing as a fallback when
a DCF doesn't apply (no positive free cash flow).
"""
from __future__ import annotations

from statistics import median
from typing import Optional

from agent.analysis.metrics import net_debt
from agent.data.schemas import CompanyData

GAUGE_MAX = 60
GAUGE_ZONES = [
    {"from": 0, "to": 15, "label": "Cheap"},
    {"from": 15, "to": 25, "label": "Fair"},
    {"from": 25, "to": GAUGE_MAX, "label": "Priced for growth"},
]

MIN_PEERS = 4  # below this a "peer median" looks rigorous but is one or two arbitrary companies

DISCOUNT_RATE = 0.09
TERMINAL_GROWTH = 0.03
DCF_YEARS = 10
SENSITIVITY_DISCOUNT_RATES = (0.08, 0.09, 0.10)
SENSITIVITY_TERMINAL_GROWTH = (0.02, 0.025, 0.03)
IMPLAUSIBLE_GROWTH_PCT = 25.0
_GROWTH_SEARCH_RANGE = (-20.0, 60.0)


def _r(x, digits=1):
    return round(x, digits) if x is not None else None


def _dcf_components(fcf0: float, growth_pct: float, discount: float = DISCOUNT_RATE,
                    terminal_growth: float = TERMINAL_GROWTH, years: int = DCF_YEARS) -> tuple[float, float]:
    """(present value of the explicit-forecast years, present value of the terminal value)."""
    g = growth_pct / 100
    explicit = sum(fcf0 * (1 + g) ** year / (1 + discount) ** year for year in range(1, years + 1))
    terminal_fcf = fcf0 * (1 + g) ** years * (1 + terminal_growth)
    terminal = terminal_fcf / (discount - terminal_growth) / (1 + discount) ** years
    return explicit, terminal


def _dcf_present_value(fcf0: float, growth_pct: float, discount: float = DISCOUNT_RATE,
                       terminal_growth: float = TERMINAL_GROWTH, years: int = DCF_YEARS) -> float:
    explicit, terminal = _dcf_components(fcf0, growth_pct, discount, terminal_growth, years)
    return explicit + terminal


def _solve_growth(fcf0: float, target: float, discount: float, terminal_growth: float) -> Optional[float]:
    lo, hi = _GROWTH_SEARCH_RANGE
    if _dcf_present_value(fcf0, hi, discount, terminal_growth) < target:
        return None  # beyond the search range: effectively unbounded
    if _dcf_present_value(fcf0, lo, discount, terminal_growth) > target:
        return lo
    for _ in range(60):
        mid = (lo + hi) / 2
        if _dcf_present_value(fcf0, mid, discount, terminal_growth) < target:
            lo = mid
        else:
            hi = mid
    return round((lo + hi) / 2, 1)


def reverse_dcf_implied_growth(fcf0: Optional[float], target_value: Optional[float],
                               discount: float = DISCOUNT_RATE,
                               terminal_growth: float = TERMINAL_GROWTH) -> Optional[dict]:
    """Solve for the constant annual FCF growth rate over DCF_YEARS that makes the DCF value
    equal `target_value` (enterprise value). None if FCF isn't positive — "what growth
    justifies this price" has no sensible answer starting from a cash loss.
    """
    if fcf0 is None or fcf0 <= 0 or target_value is None or target_value <= 0:
        return None

    implied = _solve_growth(fcf0, target_value, discount, terminal_growth)
    if implied is None:
        return {
            "implied_growth_pct": None,
            "note": f"Implied growth exceeds {_GROWTH_SEARCH_RANGE[1]}%/yr for {DCF_YEARS} years — effectively unbounded by this model.",
        }
    explicit, terminal = _dcf_components(fcf0, implied, discount, terminal_growth)
    result = {
        "implied_growth_pct": implied,
        "terminal_value_share_pct": round(100 * terminal / (explicit + terminal), 1),
    }
    if implied > IMPLAUSIBLE_GROWTH_PCT:
        result["note"] = (
            f"An implied growth rate this high ({implied}%/yr for {DCF_YEARS} years) usually means the "
            "market is pricing in something beyond the core business as currently classified "
            "(e.g. a new product line, optionality, or a platform bet) — a single-business DCF "
            "can't value that part, so treat this number as a sign the framework has reached its limit, "
            "not as a growth target the core business must hit."
        )
    return result


def sensitivity_grid(fcf0: Optional[float], target_value: Optional[float]) -> Optional[dict]:
    """Implied growth at each (discount rate, terminal growth) pair, so the answer's dependence
    on two assumptions nobody can know precisely is visible rather than buried in one number."""
    if fcf0 is None or fcf0 <= 0 or target_value is None or target_value <= 0:
        return None
    return {
        "discount_rates_pct": [round(d * 100, 1) for d in SENSITIVITY_DISCOUNT_RATES],
        "terminal_growth_pct": [round(t * 100, 1) for t in SENSITIVITY_TERMINAL_GROWTH],
        "implied_growth_pct": [
            [_solve_growth(fcf0, target_value, d, t) for t in SENSITIVITY_TERMINAL_GROWTH]
            for d in SENSITIVITY_DISCOUNT_RATES
        ],
    }


def build_valuation(data: CompanyData) -> dict:
    v = data.valuation
    years = data.years
    latest = years[-1] if years else None

    pe, pe_basis = (v.trailing_pe, "trailing") if v.trailing_pe else (v.forward_pe, "forward")
    is_profitable = pe is not None and pe > 0

    all_peer_pes = data.peer_pes or {}
    enough_peers = len(all_peer_pes) >= MIN_PEERS
    peer_pes = all_peer_pes if enough_peers else {}
    peer_median_pe = round(median(peer_pes.values()), 1) if enough_peers else None
    peer_note = None
    if not enough_peers:
        peer_note = (
            f"Peer comparison omitted: only {len(all_peer_pes)} company(ies) in Yahoo's industry list "
            f"had a usable P/E (at least {MIN_PEERS} needed for a median to mean anything)."
        )

    zones = GAUGE_ZONES
    gauge_max = GAUGE_MAX
    if peer_median_pe:
        low, high = round(peer_median_pe * 0.75, 1), round(peer_median_pe * 1.25, 1)
        gauge_max = max(GAUGE_MAX, round(peer_median_pe * 2, 1))
        zones = [
            {"from": 0, "to": low, "label": "Below peers"},
            {"from": low, "to": high, "label": "In line"},
            {"from": high, "to": gauge_max, "label": "Above peers"},
        ]

    zone = None
    if is_profitable:
        zone = next((z["label"] for z in zones if z["from"] <= pe < z["to"]), zones[-1]["label"])

    if is_profitable:
        payback_note = (
            f"At a {pe_basis} P/E of {_r(pe)}, today's price assumes roughly {round(pe)} years of the "
            f"current profit level to earn back your purchase price if it never grew again."
        )
    elif pe is not None:
        payback_note = (
            f"The {pe_basis} P/E is negative ({_r(pe)}) because the company is currently unprofitable — "
            "the 'years to earn it back' framing doesn't apply until earnings turn positive. "
            "EV/EBITDA or a revenue multiple is a more usable comparison point here."
        )
    else:
        payback_note = "No trailing or forward P/E available from this data source — valuation commentary will be limited."

    hist_pes = data.historical_pes or {}
    hist_values = list(hist_pes.values())
    historical_pe_range = (
        {"min": min(hist_values), "median": round(median(hist_values), 1), "max": max(hist_values), "by_year": hist_pes}
        if hist_values else None
    )

    fcf0 = None
    if latest and latest.operating_cash_flow is not None and latest.capex is not None:
        fcf0 = latest.operating_cash_flow + latest.capex
    market_cap = data.profile.market_cap
    nd = net_debt(latest) if latest else None
    enterprise_value = market_cap + nd if market_cap is not None and nd is not None else market_cap
    reverse_dcf = reverse_dcf_implied_growth(fcf0, enterprise_value)

    earnings_yield_pct = _r(100 / pe, 1) if is_profitable else None
    shareholder_yield_pct = None
    if latest and market_cap:
        returned = (latest.buybacks or 0) + (latest.dividends or 0)
        if returned:
            shareholder_yield_pct = _r(100 * abs(returned) / market_cap, 1)

    has_dcf = bool(reverse_dcf and reverse_dcf.get("implied_growth_pct") is not None)
    return {
        "trailing_pe": _r(v.trailing_pe),
        "forward_pe": _r(v.forward_pe),
        "ev_to_ebitda": _r(v.ev_to_ebitda),
        "peg_ratio": _r(v.peg_ratio),
        "price_to_book": _r(v.price_to_book),
        "gauge_value": _r(pe) if is_profitable else None,
        "gauge_max": gauge_max,
        "gauge_zones": zones,
        "zone_label": zone,
        # Shown only when there's no DCF: the reverse DCF answers the same question properly.
        "payback_years_note": None if has_dcf else payback_note,
        "is_heuristic_not_sector_adjusted": peer_median_pe is None,
        "peer_pes": peer_pes,
        "peer_median_pe": peer_median_pe,
        "peer_note": peer_note,
        "historical_pe_range": historical_pe_range,
        "reverse_dcf": reverse_dcf,
        "dcf_sensitivity": sensitivity_grid(fcf0, enterprise_value),
        "earnings_yield_pct": earnings_yield_pct,
        "shareholder_yield_pct": shareholder_yield_pct,
        "dcf_assumptions": {
            "discount_rate_pct": round(DISCOUNT_RATE * 100, 1),
            "terminal_growth_pct": round(TERMINAL_GROWTH * 100, 1),
            "years": DCF_YEARS,
            "starting_fcf": fcf0,
            "valued_against": "enterprise value (market cap + net debt)" if nd is not None else "market cap",
        },
    }
