"""Fair value (bear / base / bull), an entry level, where today's price sits against them,
and five-year return scenarios. Pure Python: the narration only explains these numbers.

Operating companies: a 10-year DCF on owner cash (free cash flow minus stock-based pay),
with growth fading in a straight line from a starting rate to the terminal rate, plus net
cash, divided by shares. Banks, insurers and brokers (metrics.is_balance_sheet_lender) get
a justified price-to-book instead, (ROE - g) / (cost of equity - g) x book value per share,
because their cash flows mix customers' deposits with the firm's own profit.

Every assumption is a constant below and is printed in the report next to the result.
A case that can't be computed honestly (no positive cash flow, no equity) returns None
with a note; a number is never forced.
"""
from __future__ import annotations

from typing import Optional

from agent.data.schemas import CompanyData

DCF_YEARS = 10
GROWTH_FLOOR_PCT, GROWTH_CAP_PCT = 0.0, 15.0
DEFAULT_BASE_GROWTH_PCT = 3.0

# (case, starting-growth shift in points, discount rate %, terminal growth %)
DCF_CASES = (("bear", -5.0, 10.0, 2.5), ("base", 0.0, 9.0, 3.0), ("bull", 4.0, 8.5, 3.5))
# (case, ROE shift in points, cost of equity %, long-run growth %)
BOOK_CASES = (("bear", -3.0, 11.0, 2.5), ("base", 0.0, 10.0, 3.0), ("bull", 2.0, 9.5, 3.5))
SENSITIVITY_DISCOUNT_PCT = (8.0, 9.0, 10.0)
SENSITIVITY_TERMINAL_PCT = (2.0, 2.5, 3.0)

MARGIN_OF_SAFETY_PCT = {"higher": 15.0, "standard": 25.0}
HIGH_IMPACT_RED_FLAG = 70
PIOTROSKI_STRONG = 6

SCENARIO_YEARS = 5
EXIT_PE_CLAMP = (8.0, 40.0)
FALLBACK_EXIT_PE = (12.0, 16.0, 20.0)  # broad-market multiples when there's no P/E history

RATINGS = ("Within entry zone", "Below base value", "Watchlist: above base value", "Priced above bull case")


def _r(x: Optional[float], digits: int = 1) -> Optional[float]:
    return None if x is None else round(x, digits)


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def fade_dcf(cash0: float, start_growth_pct: float, discount_pct: float, terminal_pct: float,
             years: int = DCF_YEARS) -> tuple[float, float]:
    """(present value of the forecast years, present value of the terminal value). Growth
    starts at `start_growth_pct` in year 1 and falls in a straight line to `terminal_pct`
    in the final year, so a fast grower isn't assumed to stay fast for a decade."""
    r, g_end, g0 = discount_pct / 100, terminal_pct / 100, start_growth_pct / 100
    cash, explicit = cash0, 0.0
    for t in range(1, years + 1):
        g = g0 + (g_end - g0) * (t - 1) / max(years - 1, 1)
        cash *= 1 + g
        explicit += cash / (1 + r) ** t
    terminal = cash * (1 + g_end) / (r - g_end) / (1 + r) ** years
    return explicit, terminal


def base_growth(metrics: dict) -> tuple[float, str]:
    """The lower of the full-period revenue CAGR and the CAGR excluding the latest year, so
    one strong year doesn't set a ten-year forecast; clamped to 0-15%."""
    candidates = [c for c in (metrics.get("revenue_cagr_pct"), metrics.get("revenue_cagr_ex_latest_year_pct")) if c is not None]
    if not candidates:
        return DEFAULT_BASE_GROWTH_PCT, "default"
    return _clamp(min(candidates), GROWTH_FLOOR_PCT, GROWTH_CAP_PCT), "revenue_cagr"


def quality_tier(metrics: dict, flags: list[dict]) -> str:
    """"higher" earns the smaller margin of safety: a strong Piotroski score, an operating
    margin no lower than at the start of the window, and no high-impact red flag."""
    pz = metrics.get("piotroski") or {}
    margins = [m for m in metrics.get("operating_margin_pct") or [] if m is not None]
    strong = (pz.get("score") or 0) >= PIOTROSKI_STRONG
    steady = len(margins) >= 2 and margins[-1] >= margins[0]
    clean = not any(f.get("tag") == "red" and (f.get("impact") or 0) >= HIGH_IMPACT_RED_FLAG for f in flags)
    return "higher" if strong and steady and clean else "standard"


def rating(price: float, entry: float, base: float, bull: float) -> str:
    if price <= entry:
        return RATINGS[0]
    if price <= base:
        return RATINGS[1]
    if price <= bull:
        return RATINGS[2]
    return RATINGS[3]


def _shares(data: CompanyData) -> Optional[float]:
    if data.profile.shares_outstanding:
        return data.profile.shares_outstanding
    latest = data.years[-1] if data.years else None
    return latest.diluted_average_shares if latest else None


def _starting_cash(metrics: dict) -> tuple[Optional[float], Optional[str], str]:
    """(owner cash, period label, basis). TTM when available, else the latest fiscal year;
    plain free cash flow only when stock-based pay isn't reported."""
    ttm = metrics.get("ttm") or {}
    labels = metrics.get("labels") or []
    if ttm.get("owner_cash") is not None:
        return ttm["owner_cash"], ttm.get("label"), "owner_cash"
    owner = metrics.get("owner_cash") or []
    if owner and owner[-1] is not None:
        return owner[-1], labels[-1] if labels else None, "owner_cash"
    fcf = metrics.get("free_cash_flow") or []
    if fcf and fcf[-1] is not None:
        return fcf[-1], labels[-1] if labels else None, "free_cash_flow"
    return None, None, "none"


def _net_cash(metrics: dict) -> Optional[float]:
    ttm = metrics.get("ttm") or {}
    nd = ttm.get("net_debt") if ttm.get("net_debt") is not None else metrics.get("net_debt")
    return None if nd is None else -nd


def _dcf_value(metrics: dict, shares: float) -> Optional[dict]:
    cash0, label, basis = _starting_cash(metrics)
    if cash0 is None or cash0 <= 0:
        return {"method": "dcf", "note": "A cash-flow valuation needs positive owner cash or free cash flow, which isn't available here, so no fair value is computed."}
    g0, growth_basis = base_growth(metrics)
    net_cash = _net_cash(metrics)
    cash_adj = net_cash or 0.0

    def per_share(start_growth: float, discount: float, terminal: float) -> tuple[float, float]:
        explicit, tv = fade_dcf(cash0, start_growth, discount, terminal)
        return (explicit + tv + cash_adj) / shares, 100 * tv / (explicit + tv)

    cases = []
    for name, shift, discount, terminal in DCF_CASES:
        growth = _r(g0 + shift)
        value, tv_share = per_share(growth, discount, terminal)
        cases.append({"name": name, "growth_pct": growth, "discount_rate_pct": discount, "terminal_growth_pct": terminal,
                      "value_per_share": _r(value, 2), "terminal_value_share_pct": _r(tv_share)})
    grid = [[_r(per_share(g0, d, t)[0], 2) for t in SENSITIVITY_TERMINAL_PCT] for d in SENSITIVITY_DISCOUNT_PCT]
    out = {
        "method": "dcf",
        "label": label,
        "starting_cash_flow": cash0,
        "starting_cash_basis": basis,
        "base_growth_pct": _r(g0),
        "growth_basis": growth_basis,
        "net_cash": net_cash,
        "shares": shares,
        "years": DCF_YEARS,
        "cases": cases,
        "sensitivity": {"discount_rates_pct": list(SENSITIVITY_DISCOUNT_PCT), "terminal_growth_pct": list(SENSITIVITY_TERMINAL_PCT),
                        "value_per_share": grid},
    }
    if net_cash is None:
        out["note"] = "Net debt isn't available, so the value per share leaves out debt and cash."
    return out


def _book_value(data: CompanyData, metrics: dict, shares: float) -> Optional[dict]:
    latest = data.years[-1]
    roes = [r for r in metrics.get("roe_pct") or [] if r is not None]
    equity = latest.stockholders_equity
    if not equity or equity <= 0 or not roes:
        return {"method": "justified_pb", "note": "A bank-style valuation needs shareholders' equity and return on equity, which this data snapshot doesn't include, so no fair value is computed."}
    bvps = equity / shares
    roe = roes[-1]

    def per_share(roe_pct: float, coe: float, g: float) -> Optional[float]:
        if roe_pct <= g or coe <= g:
            return None
        return bvps * (roe_pct - g) / (coe - g)

    cases = []
    for name, shift, coe, g in BOOK_CASES:
        roe_c = _r(roe + shift)
        cases.append({"name": name, "roe_pct": roe_c, "discount_rate_pct": coe, "terminal_growth_pct": g,
                      "value_per_share": _r(per_share(roe_c, coe, g), 2)})
    if any(c["value_per_share"] is None for c in cases):
        return {"method": "justified_pb", "note": "Return on equity is too low against the growth assumption for a justified price-to-book to mean anything, so no fair value is computed."}
    grid = [[_r(per_share(roe, d, t), 2) for t in SENSITIVITY_TERMINAL_PCT] for d in (9.0, 10.0, 11.0)]
    return {
        "method": "justified_pb",
        "label": latest.label,
        "book_value_per_share": _r(bvps, 2),
        "roe_pct": _r(roe),
        "shares": shares,
        "cases": cases,
        "sensitivity": {"discount_rates_pct": [9.0, 10.0, 11.0], "terminal_growth_pct": list(SENSITIVITY_TERMINAL_PCT),
                        "value_per_share": grid},
    }


def _eps_start(metrics: dict) -> tuple[Optional[float], Optional[str]]:
    ttm = metrics.get("ttm") or {}
    if ttm.get("eps_diluted") is not None:
        return ttm["eps_diluted"], ttm.get("label")
    eps = metrics.get("eps_diluted") or []
    labels = metrics.get("labels") or []
    if eps and eps[-1] is not None:
        return eps[-1], labels[-1] if labels else None
    return None, None


def _exit_pes(valuation: dict) -> tuple[tuple[float, float, float], str]:
    hist = valuation.get("historical_pe_range")
    if not hist:
        return FALLBACK_EXIT_PE, "broad_market"
    lo, hi = EXIT_PE_CLAMP
    return (_clamp(hist["min"], lo, hi), _clamp(hist["median"], lo, hi), _clamp(hist["max"], lo, hi)), "own_history"


def build_fair_value(data: CompanyData, metrics: dict, flags: list[dict], valuation: dict) -> Optional[dict]:
    price = data.profile.current_price
    shares = _shares(data)
    if not price or not shares or not data.years:
        return None
    lender = bool(metrics.get("balance_sheet_lender"))
    fv = _book_value(data, metrics, shares) if lender else _dcf_value(metrics, shares)
    if fv is None or "cases" not in fv:
        return fv
    values = {c["name"]: c["value_per_share"] for c in fv["cases"]}
    tier = quality_tier(metrics, flags)
    mos = MARGIN_OF_SAFETY_PCT[tier]
    entry = _r(values["base"] * (1 - mos / 100), 2)
    fv.update({
        "bear_value": values["bear"], "base_value": values["base"], "bull_value": values["bull"],
        "price": price,
        "price_above_base_pct": _r(100 * (price / values["base"] - 1)) if values["base"] > 0 else None,
        "quality_tier": tier,
        "margin_of_safety_pct": mos,
        "entry_price": entry,
        "rating": rating(price, entry, values["base"], values["bull"]) if values["base"] > 0 else None,
    })
    eps, eps_label = _eps_start(metrics)
    hist = valuation.get("historical_pe_range")
    if eps and eps > 0 and hist:
        fv["earnings_check"] = {
            "label": eps_label, "eps": eps,
            "pe_low": hist["min"], "pe_mid": hist["median"], "pe_high": hist["max"],
            "value_low": _r(eps * hist["min"], 2), "value_mid": _r(eps * hist["median"], 2), "value_high": _r(eps * hist["max"], 2),
        }
    return fv


def irr(price: float, cash_flows: list[float]) -> Optional[float]:
    """Yearly return that makes the present value of `cash_flows` (years 1..n) equal `price`."""
    def npv(r: float) -> float:
        return sum(cf / (1 + r) ** t for t, cf in enumerate(cash_flows, start=1)) - price

    lo, hi = -0.95, 1.0
    if npv(lo) < 0 or npv(hi) > 0:
        return None
    for _ in range(100):
        mid = (lo + hi) / 2
        if npv(mid) > 0:
            lo = mid
        else:
            hi = mid
    return round(100 * (lo + hi) / 2, 1)


def build_scenarios(data: CompanyData, metrics: dict, valuation: dict) -> Optional[dict]:
    """Five-year paths: earnings per share grows at the case's rate, the stock ends the
    period at the case's P/E, and dividends grow with earnings. The yearly return (IRR)
    is what a buyer at today's price would earn on each path."""
    price = data.profile.current_price
    eps, eps_label = _eps_start(metrics)
    if not price:
        return None
    if eps is None or eps <= 0:
        return {"note": "Five-year scenarios need positive earnings per share, which isn't available here."}
    g0, _ = base_growth(metrics)
    shares = _shares(data)
    dividends = (metrics.get("capital_returns") or {}).get("dividends_paid")
    dps0 = round(dividends / shares, 2) if dividends and shares else 0.0
    pes, pe_basis = _exit_pes(valuation)
    cases = []
    for (name, shift, _, _), exit_pe in zip(DCF_CASES, pes):
        g = _r(g0 + shift)
        eps_end = eps * (1 + g / 100) ** SCENARIO_YEARS
        price_end = eps_end * exit_pe
        divs = [dps0 * (1 + g / 100) ** t for t in range(1, SCENARIO_YEARS + 1)]
        flows = divs[:-1] + [divs[-1] + price_end]
        cases.append({
            "name": name, "eps_growth_pct": g, "exit_pe": _r(exit_pe), "eps_end": _r(eps_end, 2),
            "price_end": _r(price_end, 2), "dividends_total": _r(sum(divs), 2), "irr_pct": irr(price, flows),
        })
    out = {
        "years": SCENARIO_YEARS, "price": price, "label": eps_label, "eps_start": eps,
        "dividend_per_share_start": dps0, "exit_pe_basis": pe_basis,
        "hurdle_rate_pct": next(d for n, _, d, _ in DCF_CASES if n == "base"),
        "cases": cases,
    }
    hist = valuation.get("historical_pe_range")
    if hist and hist["max"] > EXIT_PE_CLAMP[1]:
        out["note"] = (
            "The company's own P/E history runs above the cap these scenarios use, so the paths show what "
            "happens if the stock comes to be valued like a mature company. The price today depends on "
            "investors continuing to pay far more than that for each dollar of profit."
        )
    elif pe_basis == "broad_market":
        out["note"] = "No P/E history is available, so the paths end at broad-market multiples instead."
    return out
