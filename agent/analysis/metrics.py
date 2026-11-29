"""Pure, deterministic financial calculations. No LLM involved anywhere in this file.

Every function here takes already-fetched numbers and returns already-computed
numbers — this is the layer the Lab's charts map onto, and the only layer
whose output the LLM is allowed to narrate.
"""
from __future__ import annotations

from typing import Optional

from agent.data.schemas import CompanyData, YearFinancials

PIOTROSKI_MAX_CRITERIA = 9  # "no new shares issued" is never evaluable (see piotroski_f_score)
ALTMAN_MARKET_CAP_CEILING = 1e11  # above this, the market-cap term dominates and the score becomes circular


def cagr(first: Optional[float], last: Optional[float], periods: int) -> Optional[float]:
    """Annualized growth rate from `first` to `last` over `periods` years. None if undefined."""
    if first is None or last is None or periods <= 0 or first <= 0 or last <= 0:
        return None
    return round(((last / first) ** (1 / periods) - 1) * 100, 1)


def pct(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return round(100 * numerator / denominator, 1)


def yoy_growth_series(values: list[Optional[float]]) -> list[Optional[float]]:
    out: list[Optional[float]] = [None]
    for prev, cur in zip(values, values[1:]):
        out.append(pct(cur - prev, prev) if prev else None)
    return out


def series(years: list[YearFinancials], field: str) -> list[Optional[float]]:
    return [getattr(y, field) for y in years]


def margin_series(years: list[YearFinancials], numerator_field: str, denom_field: str = "revenue") -> list[Optional[float]]:
    out = []
    for y in years:
        out.append(pct(getattr(y, numerator_field), getattr(y, denom_field)))
    return out


def fcf_series(years: list[YearFinancials]) -> list[Optional[float]]:
    """Free cash flow = operating cash flow + capex (yfinance reports capex as a negative number)."""
    out = []
    for y in years:
        if y.operating_cash_flow is None or y.capex is None:
            out.append(None)
        else:
            out.append(round(y.operating_cash_flow + y.capex, 1))
    return out


def operating_income_before_sbc_series(years: list[YearFinancials]) -> list[Optional[float]]:
    out = []
    for y in years:
        if y.operating_income is None:
            out.append(None)
        else:
            out.append(round(y.operating_income + (y.stock_based_comp or 0), 1))
    return out


def sbc_pct_of_operating_income(latest: YearFinancials) -> Optional[float]:
    if latest.stock_based_comp is None or not latest.operating_income:
        return None
    if latest.operating_income <= 0:
        return None
    return round(100 * latest.stock_based_comp / latest.operating_income, 1)


def sbc_pct_of_operating_income_series(years: list[YearFinancials]) -> list[Optional[float]]:
    return [sbc_pct_of_operating_income(y) for y in years]


def current_ratio(y: YearFinancials) -> Optional[float]:
    if y.current_assets is None or not y.current_liabilities:
        return None
    return round(y.current_assets / y.current_liabilities, 2)


def net_debt(y: YearFinancials) -> Optional[float]:
    """Total debt minus cash, short-term investments and long-term marketable securities.
    Negative means net cash. Leaving out long-term securities makes cash-rich companies
    that hold most of their liquidity in multi-year bonds (Apple) look indebted."""
    if y.total_debt is None:
        return None
    cash_like = y.cash_and_investments if y.cash_and_investments is not None else y.cash
    if cash_like is None:
        return None
    return round(y.total_debt - cash_like - (y.long_term_marketable_securities or 0), 1)


def net_debt_to_ebit(y: YearFinancials) -> Optional[float]:
    nd = net_debt(y)
    if nd is None or y.ebit is None or y.ebit <= 0:
        return None
    return round(nd / y.ebit, 2)


def interest_coverage(y: YearFinancials) -> Optional[float]:
    if y.ebit is None or not y.interest_expense:
        return None
    if y.interest_expense == 0:
        return None
    return round(y.ebit / abs(y.interest_expense), 2)


def altman_z(latest: YearFinancials, market_cap: Optional[float], sector: Optional[str] = None) -> Optional[float]:
    """Standard Altman Z-score (public manufacturer formula). Lower = higher bankruptcy risk.
    Z > 2.99 safe zone, 1.81-2.99 grey zone, < 1.81 distress zone.

    Deliberately returns None for financial-sector companies (the formula assumes a
    manufacturer's balance sheet) and for mega-caps above ALTMAN_MARKET_CAP_CEILING,
    where the market-cap/liabilities term dominates the score and it stops measuring
    distress risk and starts just measuring "does the market like this stock" — see
    altman_z_note() for the caveat text surfaced alongside the None.
    """
    if sector and "financ" in sector.lower():
        return None
    if market_cap is not None and market_cap > ALTMAN_MARKET_CAP_CEILING:
        return None
    if latest.total_assets is None or not latest.total_assets:
        return None
    required = [latest.current_assets, latest.current_liabilities, latest.retained_earnings,
                latest.ebit, latest.total_liabilities, latest.revenue, market_cap]
    if any(v is None for v in required):
        return None
    working_capital = latest.current_assets - latest.current_liabilities
    a = working_capital / latest.total_assets
    b = latest.retained_earnings / latest.total_assets
    c = latest.ebit / latest.total_assets
    d = market_cap / latest.total_liabilities if latest.total_liabilities else None
    e = latest.revenue / latest.total_assets
    if d is None:
        return None
    z = 1.2 * a + 1.4 * b + 3.3 * c + 0.6 * d + 1.0 * e
    return round(z, 2)


def altman_z_note(market_cap: Optional[float], sector: Optional[str]) -> Optional[str]:
    """Why altman_z() returned None, when it did, so the report can say why rather than just "n/a"."""
    if sector and "financ" in sector.lower():
        return "Not computed: the Altman Z formula assumes a manufacturer's balance sheet and isn't meaningful for financial-sector companies."
    if market_cap is not None and market_cap > ALTMAN_MARKET_CAP_CEILING:
        return (
            "Not computed: above this market cap, the formula's market-cap/liabilities term dominates "
            "the score, so it mostly reflects how richly the market values the stock rather than "
            "bankruptcy risk — showing it as a green flag would be circular."
        )
    return None


def piotroski_f_score(prior: YearFinancials, latest: YearFinancials) -> dict:
    """Best-effort quality score out of the 9 standard Piotroski criteria.
    Returns {score, evaluable, not_evaluable, max_possible, criteria: [...]}.

    One criterion (no new shares issued) is always skipped — yfinance's `.info`
    only exposes a single current shares-outstanding figure, not history, so
    that check can't be computed from the data this agent fetches. The score is
    reported out of the criteria that could actually be evaluated, and the
    count that couldn't is reported alongside it — never padded into a false
    "perfect" score.
    """
    criteria = []

    def roa(y: YearFinancials) -> Optional[float]:
        if y.net_income is None or not y.total_assets:
            return None
        return y.net_income / y.total_assets

    prior_roa, latest_roa = roa(prior), roa(latest)

    def add(name: str, condition: Optional[bool]):
        criteria.append({"name": name, "met": condition})

    add("Positive net income this year", None if latest.net_income is None else latest.net_income > 0)
    add("Positive operating cash flow this year", None if latest.operating_cash_flow is None else latest.operating_cash_flow > 0)
    add("Return on assets improved vs last year", None if prior_roa is None or latest_roa is None else latest_roa > prior_roa)
    add("Operating cash flow exceeds net income (earnings quality)",
        None if latest.operating_cash_flow is None or latest.net_income is None else latest.operating_cash_flow > latest.net_income)

    prior_leverage = (prior.total_debt / prior.total_assets) if prior.total_debt is not None and prior.total_assets else None
    latest_leverage = (latest.total_debt / latest.total_assets) if latest.total_debt is not None and latest.total_assets else None
    add("Leverage (debt/assets) decreased vs last year",
        None if prior_leverage is None or latest_leverage is None else latest_leverage < prior_leverage)

    prior_cr = current_ratio(prior)
    latest_cr = current_ratio(latest)
    add("Current ratio improved vs last year", None if prior_cr is None or latest_cr is None else latest_cr > prior_cr)

    prior_gm = pct(prior.gross_profit, prior.revenue)
    latest_gm = pct(latest.gross_profit, latest.revenue)
    add("Gross margin improved vs last year", None if prior_gm is None or latest_gm is None else latest_gm > prior_gm)

    prior_turnover = (prior.revenue / prior.total_assets) if prior.revenue is not None and prior.total_assets else None
    latest_turnover = (latest.revenue / latest.total_assets) if latest.revenue is not None and latest.total_assets else None
    add("Asset turnover improved vs last year", None if prior_turnover is None or latest_turnover is None else latest_turnover > prior_turnover)

    add("No new shares issued vs last year", None)  # never evaluable from this data source — see docstring

    evaluated = [c for c in criteria if c["met"] is not None]
    score = sum(1 for c in evaluated if c["met"])
    evaluable = len(evaluated)
    return {
        "score": score,
        "evaluable": evaluable,
        "not_evaluable": PIOTROSKI_MAX_CRITERIA - evaluable,
        "max_possible": PIOTROSKI_MAX_CRITERIA,
        "criteria": criteria,
    }


def fmt_money(v: float) -> str:
    return f"${v / 1e9:.1f}B" if abs(v) >= 1e9 else f"${v / 1e6:.1f}M"


def filing_checks(data: CompanyData) -> tuple[list[str], list[str]]:
    """Cross-check yfinance against the company's own 10-K. Returns (verified, warnings)."""
    verified: list[str] = []
    warnings: list[str] = []
    filing = data.filing
    if filing is None:
        return verified, warnings
    year = next((y for y in data.years if y.label == filing.fiscal_year_label), None)

    if filing.capex is not None and year is not None and year.capex is not None:
        yf_capex = abs(year.capex)
        if abs(yf_capex - filing.capex) <= 0.02 * filing.capex:
            verified.append(f"{year.label} capex of {fmt_money(filing.capex)} matches the 10-K.")
        else:
            warnings.append(
                f"{year.label} capex differs between Yahoo ({fmt_money(yf_capex)}) and the 10-K "
                f"({fmt_money(filing.capex)}) — free cash flow uses Yahoo's figure."
            )

    seg = filing.segments
    if seg is not None and seg.total_revenue:
        if seg.reconciles:
            verified.append(
                f"Segments sum to {fmt_money(seg.segment_sum)}, matching {seg.fiscal_year_label} "
                f"reported revenue of {fmt_money(seg.total_revenue)}."
            )
        else:
            warnings.append(
                f"Segments sum to {fmt_money(seg.segment_sum)} but {seg.fiscal_year_label} reported revenue is "
                f"{fmt_money(seg.total_revenue)} — the filing's segment members overlap or are incomplete, "
                "so treat the split as approximate."
            )
    return verified, warnings


def data_quality_notes(years: list[YearFinancials]) -> list[str]:
    """Deterministic sanity checks on the fetched data, surfaced so a reader knows what to
    double-check against the 10-K rather than taking a possibly-off figure at face value."""
    notes: list[str] = []
    if len(years) >= 2:
        latest, prior_years = years[-1], years[:-1]
        prior_capex = [abs(y.capex) for y in prior_years if y.capex]
        if prior_capex and latest.capex is not None:
            avg_prior = sum(prior_capex) / len(prior_capex)
            if avg_prior > 0 and abs(latest.capex) < 0.5 * avg_prior:
                notes.append(
                    f"{latest.label} capex ({latest.capex}) is less than half the prior-years' average "
                    f"({round(avg_prior, 1)}) — unusually low capex inflates free cash flow; verify against the 10-K."
                )
    return notes


_BALANCE_SHEET_LENDER_INDUSTRIES = ("banks", "insurance", "capital markets", "mortgage finance", "asset management")


def is_balance_sheet_lender(sector: Optional[str], industry: Optional[str]) -> bool:
    """Banks, insurers, brokers: their "debt" is customer deposits and funding, the raw
    material of the business, so net debt and "net cash" don't mean what they mean for an
    operating company. Payment networks (Visa, "Credit Services") are deliberately not
    included: they are financial-sector but have an ordinary operating balance sheet."""
    ind = (industry or "").lower()
    return bool(sector and "financ" in sector.lower()) and any(ind.startswith(p) for p in _BALANCE_SHEET_LENDER_INDUSTRIES)


def _abs(v: Optional[float]) -> Optional[float]:
    return None if v is None else abs(v)


def _div(a: Optional[float], b: Optional[float], digits: int = 2) -> Optional[float]:
    if a is None or b is None or b == 0:
        return None
    return round(a / b, digits)


def owner_cash(y: YearFinancials) -> Optional[float]:
    """Free cash flow minus stock-based compensation: the cash left for owners if paying
    staff in shares is treated as the real cost it is (it dilutes owners instead of using cash)."""
    fcf = fcf_series([y])[0]
    if fcf is None or y.stock_based_comp is None:
        return None
    return round(fcf - y.stock_based_comp, 1)


def fcf_conversion_pct(y: YearFinancials) -> Optional[float]:
    """Free cash flow ÷ net income × 100. Only meaningful when net income is positive."""
    fcf = fcf_series([y])[0]
    if fcf is None or y.net_income is None or y.net_income <= 0:
        return None
    return pct(fcf, y.net_income)


def roe_series(years: list[YearFinancials]) -> list[Optional[float]]:
    """Net income ÷ average shareholders' equity (opening and closing), × 100. The first
    year has no opening balance, so it uses closing equity. None when closing or average
    equity is not positive (a negative-equity company's ROE is not a return, it's an artifact)."""
    out: list[Optional[float]] = []
    for i, y in enumerate(years):
        eq = y.stockholders_equity
        prev = years[i - 1].stockholders_equity if i > 0 else None
        avg = (eq + prev) / 2 if eq is not None and prev is not None else eq
        if y.net_income is None or avg is None or avg <= 0 or eq is None or eq <= 0:
            out.append(None)
        else:
            out.append(pct(y.net_income, avg))
    return out


def owner_cash_bridge(y: Optional[YearFinancials]) -> Optional[dict]:
    """Operating cash flow → minus capex → free cash flow → minus SBC → owner cash."""
    if y is None or y.operating_cash_flow is None or y.capex is None:
        return None
    fcf = fcf_series([y])[0]
    return {
        "label": y.label,
        "operating_cash_flow": y.operating_cash_flow,
        "capex": abs(y.capex),
        "free_cash_flow": fcf,
        "stock_based_comp": y.stock_based_comp,
        "owner_cash": owner_cash(y),
    }


def capital_returns(latest: YearFinancials, market_cap: Optional[float]) -> dict:
    dividends = _abs(latest.dividends)
    buybacks = _abs(latest.buybacks)
    return {
        "label": latest.label,
        "dividends_paid": dividends,
        "buybacks": buybacks,
        "dividend_yield_pct": pct(dividends, market_cap) if dividends else None,
        "buyback_yield_pct": pct(buybacks, market_cap) if buybacks else None,
        "payout_ratio_pct": pct(dividends, latest.net_income) if dividends and latest.net_income and latest.net_income > 0 else None,
        "fcf_payout_pct": (
            pct((dividends or 0) + (buybacks or 0), fcf_series([latest])[0])
            if (dividends or buybacks) and (fcf_series([latest])[0] or 0) > 0 else None
        ),
    }


def teaching_figures(latest: YearFinancials, market_cap: Optional[float], pe: Optional[float]) -> dict:
    """Per-dollar versions of figures computed elsewhere, so a beginner explanation can say
    "each $1 of revenue left $0.33 of operating profit" and every number still traces to the
    record. Computed here rather than by the model, like every other number."""
    fcf = fcf_series([latest])[0]
    return {
        "gross_profit_per_revenue_dollar": _div(latest.gross_profit, latest.revenue),
        "operating_profit_per_revenue_dollar": _div(latest.operating_income, latest.revenue),
        "net_income_per_revenue_dollar": _div(latest.net_income, latest.revenue),
        "fcf_per_revenue_dollar": _div(fcf, latest.revenue),
        "earnings_per_price_dollar": round(1 / pe, 3) if pe and pe > 0 else None,
        "fcf_per_price_dollar": _div(fcf, market_cap, 3) if fcf and market_cap else None,
        "price_to_fcf": _div(market_cap, fcf, 1) if fcf and fcf > 0 and market_cap else None,
    }


def sales_breakdown_per_100(y: YearFinancials) -> Optional[dict]:
    """Where each $100 of sales went in year `y`: direct costs, the costs of running the
    business, interest/tax/other, and what was left as net profit. Built from the rounded
    margins so it adds up to the margins shown elsewhere. None if any piece is negative
    (e.g. a big one-off gain), where a stacked "where it went" picture would mislead."""
    gm, om, nm = pct(y.gross_profit, y.revenue), pct(y.operating_income, y.revenue), pct(y.net_income, y.revenue)
    if gm is None or om is None or nm is None:
        return None
    parts = {
        "cost_of_sales": round(100 - gm, 1),
        "operating_costs": round(gm - om, 1),
        "interest_tax_other": round(om - nm, 1),
        "net_profit": nm,
    }
    if any(v < 0 for v in parts.values()):
        return None
    return {"label": y.label, **parts}


def balance_sheet_snapshot(y: YearFinancials) -> Optional[dict]:
    """Cash and investments (including long-term marketable securities) against total debt."""
    cash_like = y.cash_and_investments if y.cash_and_investments is not None else y.cash
    if y.total_debt is None or cash_like is None:
        return None
    return {"label": y.label, "cash_and_investments": round(cash_like + (y.long_term_marketable_securities or 0), 1),
            "total_debt": y.total_debt}


def _share_count_change(years: list[YearFinancials]) -> Optional[float]:
    """Change in diluted share count from the first to the latest year, × 100. Negative
    means the company shrank its share count (each share owns more of the business)."""
    shares = [y.diluted_average_shares for y in years if y.diluted_average_shares]
    if len(shares) < 2:
        return None
    return pct(shares[-1] - shares[0], shares[0])


def build_metrics(data: CompanyData) -> dict:
    """Assemble every computed number the report/LLM layers need, in one dict."""
    years = data.years
    labels = [y.label for y in years]
    latest = years[-1]
    prior = years[-2] if len(years) >= 2 else None

    revenue_vals = series(years, "revenue")
    n_periods = len(years) - 1

    profile = data.profile
    lender = is_balance_sheet_lender(profile.sector, profile.industry)
    market_cap = profile.market_cap

    ttm = data.ttm
    ttm_block = None
    if ttm is not None:
        ttm_fcf = fcf_series([ttm])[0]
        ttm_block = {
            "label": ttm.label,
            "revenue": ttm.revenue,
            "gross_margin_pct": pct(ttm.gross_profit, ttm.revenue),
            "operating_margin_pct": pct(ttm.operating_income, ttm.revenue),
            "free_cash_flow": ttm_fcf,
            "sbc_pct_of_operating_income": sbc_pct_of_operating_income(ttm),
            "net_debt": None if lender else net_debt(ttm),
            "net_income": ttm.net_income,
            "eps_diluted": round(ttm.eps_diluted, 2) if ttm.eps_diluted is not None else None,
            "operating_cash_flow": ttm.operating_cash_flow,
            "capex": _abs(ttm.capex),
            "owner_cash": owner_cash(ttm),
            "fcf_yield_pct": pct(ttm_fcf, market_cap) if ttm_fcf is not None else None,
        }

    quarterly_operating_margin = [
        {"label": q.label, "operating_margin_pct": pct(q.operating_income, q.revenue)}
        for q in data.quarters
    ]

    revenue_growth_pct = yoy_growth_series(revenue_vals)
    latest_growth = revenue_growth_pct[-1] if revenue_growth_pct else None
    cagr_ex_latest = cagr(revenue_vals[0], revenue_vals[-2], n_periods - 1) if n_periods >= 2 and len(revenue_vals) >= 2 else None
    verified, filing_warnings = filing_checks(data)

    metrics = {
        "labels": labels,
        "revenue": revenue_vals,
        "revenue_growth_pct": revenue_growth_pct,
        "gross_profit": series(years, "gross_profit"),
        "operating_income": series(years, "operating_income"),
        "net_income": series(years, "net_income"),
        "gross_margin_pct": margin_series(years, "gross_profit"),
        "operating_margin_pct": margin_series(years, "operating_income"),
        "operating_income_before_sbc": operating_income_before_sbc_series(years),
        "free_cash_flow": fcf_series(years),
        "revenue_cagr_pct": cagr(revenue_vals[0] if revenue_vals else None, revenue_vals[-1] if revenue_vals else None, n_periods),
        "revenue_cagr_ex_latest_year_pct": cagr_ex_latest,
        "sbc_pct_of_operating_income": sbc_pct_of_operating_income(latest),
        "sbc_pct_of_operating_income_series": sbc_pct_of_operating_income_series(years),
        "current_ratio": current_ratio(latest),
        "net_debt": None if lender else net_debt(latest),
        "net_debt_to_ebit": None if lender else net_debt_to_ebit(latest),
        "net_debt_note": (
            "Not computed for a bank, insurer or broker: its borrowings and deposits are the raw "
            "material of the business, so 'net debt' and 'net cash' don't measure financial risk."
        ) if lender else None,
        "balance_sheet_lender": lender,
        "interest_coverage": interest_coverage(latest),
        "altman_z": altman_z(latest, data.profile.market_cap, data.profile.sector),
        "altman_z_note": altman_z_note(data.profile.market_cap, data.profile.sector),
        "piotroski": piotroski_f_score(prior, latest) if prior else None,
        "ttm": ttm_block,
        # --- report v2: earnings quality, returns, per-share, capital allocation
        "eps_diluted": [round(v, 2) if v is not None else None for v in series(years, "eps_diluted")],
        "net_margin_pct": margin_series(years, "net_income"),
        "operating_cash_flow": series(years, "operating_cash_flow"),
        "capex": [_abs(v) for v in series(years, "capex")],
        "stock_based_comp": series(years, "stock_based_comp"),
        "owner_cash": [owner_cash(y) for y in years],
        "fcf_conversion_pct": [fcf_conversion_pct(y) for y in years],
        "capex_pct_of_revenue": [pct(_abs(y.capex), y.revenue) for y in years],
        "roe_pct": roe_series(years),
        "stockholders_equity": series(years, "stockholders_equity"),
        "diluted_shares": series(years, "diluted_average_shares"),
        "fcf_per_share": [_div(f, y.diluted_average_shares) for f, y in zip(fcf_series(years), years)],
        "dividends_paid": [_abs(v) for v in series(years, "dividends")],
        "buybacks": [_abs(v) for v in series(years, "buybacks")],
        "returned_to_owners": [
            None if y.dividends is None and y.buybacks is None else round(abs(y.dividends or 0) + abs(y.buybacks or 0), 1)
            for y in years
        ],
        "share_count_change_pct": _share_count_change(years),
        "owner_cash_bridge": owner_cash_bridge(ttm if ttm is not None and ttm.operating_cash_flow is not None else latest),
        "capital_returns": capital_returns(latest, market_cap),
        "fcf_yield_pct": pct(fcf_series([latest])[0], market_cap) if fcf_series([latest])[0] is not None else None,
        "teach": teaching_figures(latest, market_cap, data.valuation.trailing_pe),
        "sales_breakdown_per_100": sales_breakdown_per_100(latest),
        "balance_sheet": None if lender else balance_sheet_snapshot(latest),
        "quarterly_operating_margin": quarterly_operating_margin,
        "data_quality_notes": data_quality_notes(years) + filing_warnings,
        "verified_against_filing": verified,
        "growth_concentrated_in_latest_year": (
            latest_growth is not None and cagr_ex_latest is not None
            and latest_growth > 0 and cagr_ex_latest >= 0
            and latest_growth > 2 * max(cagr_ex_latest, 1)
        ),
    }
    return metrics
