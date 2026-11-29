"""Pulls raw company financials from yfinance and normalizes them into CompanyData.

yfinance's row labels drift slightly between versions, so every lookup tries a
short list of known aliases and falls back to None rather than raising, so one
missing line item never kills the whole report.
"""
from __future__ import annotations

import math
from typing import Optional

import yfinance as yf

from agent.data.schemas import (
    CompanyData,
    CompanyProfile,
    HoldersInfo,
    ValuationInfo,
    YearFinancials,
)

MAX_PEER_CANDIDATES = 10  # some candidates have no usable P/E, so look at more than we need

# Flow items are summed across the four quarters of a TTM window; the rest are
# point-in-time balances and come from the most recent quarter.
_FLOW_FIELDS = (
    "revenue", "gross_profit", "operating_income", "net_income", "ebit",
    "interest_expense", "stock_based_comp", "operating_cash_flow", "capex",
    "buybacks", "dividends", "eps_diluted",
    "net_common_stock_issuance", "ebitda", "pretax_income", "tax_provision",
)
_BALANCE_FIELDS = (
    "total_debt", "cash", "cash_and_investments", "long_term_marketable_securities", "current_assets",
    "current_liabilities", "total_assets", "total_liabilities", "retained_earnings",
    "stockholders_equity", "diluted_average_shares",
)


class TickerNotFoundError(Exception):
    pass


def _clean(value):
    if value is None:
        return None
    try:
        if isinstance(value, float) and math.isnan(value):
            return None
    except TypeError:
        return None
    return float(value)


def _row(df, *names: str):
    """Return the row (a pandas Series indexed by period) for the first matching alias, or None."""
    if df is None or df.empty:
        return None
    for name in names:
        if name in df.index:
            return df.loc[name]
    return None


def _value_at(series, col) -> Optional[float]:
    if series is None:
        return None
    try:
        return _clean(series.get(col))
    except Exception:
        return None


def _extract_rows(income, balance, cashflow) -> dict:
    return {
        "revenue": _row(income, "Total Revenue", "TotalRevenue"),
        "gross_profit": _row(income, "Gross Profit", "GrossProfit"),
        "operating_income": _row(income, "Operating Income", "OperatingIncome"),
        "net_income": _row(income, "Net Income", "NetIncome", "Net Income Common Stockholders"),
        "ebit": _row(income, "EBIT"),
        "interest_expense": _row(income, "Interest Expense", "InterestExpense"),
        "eps_diluted": _row(income, "Diluted EPS", "DilutedEPS"),
        "stock_based_comp": _row(cashflow, "Stock Based Compensation", "StockBasedCompensation"),
        "operating_cash_flow": _row(cashflow, "Operating Cash Flow", "Total Cash From Operating Activities", "CashFlowFromContinuingOperatingActivities"),
        "capex": _row(cashflow, "Capital Expenditure", "CapitalExpenditure"),
        "buybacks": _row(cashflow, "Repurchase Of Capital Stock", "RepurchaseOfCapitalStock", "Common Stock Payments"),
        "dividends": _row(cashflow, "Cash Dividends Paid", "CashDividendsPaid", "Common Stock Dividend Paid"),
        "total_debt": _row(balance, "Total Debt", "TotalDebt"),
        "cash": _row(balance, "Cash And Cash Equivalents", "CashAndCashEquivalents"),
        "cash_and_investments": _row(balance, "Cash Cash Equivalents And Short Term Investments", "CashCashEquivalentsAndShortTermInvestments"),
        # Non-current marketable securities (Yahoo files these under "Investments And
        # Advances"). Deliberately not "Investments And Advances" itself, which can
        # include illiquid equity-method stakes that aren't cash-like.
        "long_term_marketable_securities": _row(balance, "Available For Sale Securities", "AvailableForSaleSecurities", "Held To Maturity Securities", "HeldToMaturitySecurities"),
        "current_assets": _row(balance, "Current Assets", "CurrentAssets", "Total Current Assets"),
        "current_liabilities": _row(balance, "Current Liabilities", "CurrentLiabilities", "Total Current Liabilities"),
        "total_assets": _row(balance, "Total Assets", "TotalAssets"),
        "total_liabilities": _row(balance, "Total Liabilities Net Minority Interest", "TotalLiabilitiesNetMinorityInterest", "Total Liab"),
        "retained_earnings": _row(balance, "Retained Earnings", "RetainedEarnings"),
        "stockholders_equity": _row(balance, "Stockholders Equity", "StockholdersEquity", "Common Stock Equity", "CommonStockEquity"),
        # Weighted diluted share count for the period (an income-statement line, but a level,
        # not a flow: the TTM takes the latest quarter's figure rather than summing four).
        "diluted_average_shares": _row(income, "Diluted Average Shares", "DilutedAverageShares"),
        "net_common_stock_issuance": _row(cashflow, "Net Common Stock Issuance", "NetCommonStockIssuance"),
        "ebitda": _row(income, "EBITDA", "Normalized EBITDA"),
        "pretax_income": _row(income, "Pretax Income", "PretaxIncome"),
        "tax_provision": _row(income, "Tax Provision", "TaxProvision"),
    }


def _period_columns(rows: dict, income, limit: int) -> list:
    revenue_row = rows["revenue"]
    columns = list(revenue_row.index) if revenue_row is not None else list(income.columns if income is not None else [])
    columns = sorted(columns, reverse=True)[:limit]
    return list(reversed(columns))  # oldest first, matching the Lab's left-to-right order


def _build_period(rows: dict, col, label: str) -> YearFinancials:
    values = {field: _value_at(series, col) for field, series in rows.items()}
    period_end = col.strftime("%Y-%m-%d") if hasattr(col, "strftime") else str(col)
    return YearFinancials(label=label, period_end=period_end, **values)


def _quarter_label(col) -> str:
    if hasattr(col, "month"):
        return f"Q{(col.month - 1) // 3 + 1} {col.year}"
    return str(col)


def _build_ttm(quarters: list[YearFinancials]) -> Optional[YearFinancials]:
    if len(quarters) < 4:
        return None
    window = quarters[-4:]
    if any(q.revenue is None for q in window):
        return None
    values: dict = {}
    for field in _FLOW_FIELDS:
        parts = [getattr(q, field) for q in window]
        values[field] = None if any(p is None for p in parts) else sum(parts)
    latest = window[-1]
    for field in _BALANCE_FIELDS:
        values[field] = getattr(latest, field)
    return YearFinancials(label=f"TTM to {latest.label}", period_end=latest.period_end, **values)


def _historical_pes(t, years: list[YearFinancials]) -> dict[str, float]:
    """P/E at each fiscal year end: split-adjusted close on/before period end divided by that year's diluted EPS."""
    dated = [y for y in years if y.period_end and y.eps_diluted and y.eps_diluted > 0]
    if not dated:
        return {}
    try:
        import pandas as pd

        hist = t.history(period="10y", auto_adjust=False)["Close"]
        if hist.empty:
            return {}
        hist.index = hist.index.tz_localize(None) if hist.index.tz is not None else hist.index
    except Exception:
        return {}
    out: dict[str, float] = {}
    for y in dated:
        try:
            end = pd.Timestamp(y.period_end)
            prior_closes = hist[hist.index <= end]
            if prior_closes.empty:
                continue
            out[y.label] = round(float(prior_closes.iloc[-1]) / y.eps_diluted, 1)
        except Exception:
            continue
    return out


def _peer_pes(info: dict, own_ticker: str) -> dict[str, float]:
    """Trailing P/E for the largest companies in the same Yahoo industry. Best effort; {} on any failure."""
    key = info.get("industryKey")
    if not key:
        return {}
    try:
        top = yf.Industry(key).top_companies
        symbols = [s for s in list(top.index) if str(s).upper() != own_ticker.upper()][:MAX_PEER_CANDIDATES]
    except Exception:
        return {}
    out: dict[str, float] = {}
    for sym in symbols:
        try:
            pe = _clean(yf.Ticker(str(sym)).info.get("trailingPE"))
        except Exception:
            continue
        if pe is not None and pe > 0:
            out[str(sym)] = round(pe, 1)
    return out


def _corporate_actions(t, years: list[YearFinancials]) -> tuple[dict[str, float], dict[str, float]]:
    """Splits and per-share dividends from about a year before the first fiscal year to now.
    Best effort; empty on any failure."""
    starts = [y.period_end for y in years if y.period_end]
    if not starts:
        return {}, {}
    try:
        import pandas as pd

        window_start = pd.Timestamp(min(starts)) - pd.Timedelta(days=366)
        splits: dict[str, float] = {}
        s = t.splits
        if s is not None and not s.empty:
            idx = s.index.tz_localize(None) if s.index.tz is not None else s.index
            for when, ratio in zip(idx, s.values):
                if when >= window_start and ratio and float(ratio) != 1.0:
                    splits[when.strftime("%Y-%m-%d")] = round(float(ratio), 4)
        dps: dict[str, float] = {}
        d = t.dividends
        if d is not None and not d.empty:
            idx = d.index.tz_localize(None) if d.index.tz is not None else d.index
            for when, amount in zip(idx, d.values):
                if when >= window_start:
                    year = str(when.year)
                    dps[year] = round(dps.get(year, 0.0) + float(amount), 4)
        return splits, dps
    except Exception:
        return {}, {}


def fetch_company(ticker: str, include_filing: bool = True) -> CompanyData:
    t = yf.Ticker(ticker)
    info = t.info or {}
    if not info or info.get("regularMarketPrice") is None and not info.get("longName"):
        raise TickerNotFoundError(
            f"yfinance returned no usable data for '{ticker}'. Check the symbol is correct and listed."
        )

    profile = CompanyProfile(
        ticker=ticker.upper(),
        name=info.get("longName") or info.get("shortName") or ticker.upper(),
        sector=info.get("sector"),
        industry=info.get("industry"),
        summary=info.get("longBusinessSummary"),
        market_cap=_clean(info.get("marketCap")),
        shares_outstanding=_clean(info.get("sharesOutstanding")),
        current_price=_clean(info.get("currentPrice") or info.get("regularMarketPrice")),
    )

    income, balance, cashflow = t.income_stmt, t.balance_sheet, t.cashflow
    rows = _extract_rows(income, balance, cashflow)
    years = [
        _build_period(rows, col, col.strftime("FY%Y") if hasattr(col, "strftime") else str(col))
        for col in _period_columns(rows, income, 4)  # most recent 4 fiscal years
    ]

    q_income, q_balance, q_cashflow = t.quarterly_income_stmt, t.quarterly_balance_sheet, t.quarterly_cashflow
    q_rows = _extract_rows(q_income, q_balance, q_cashflow)
    quarters = [
        _build_period(q_rows, col, _quarter_label(col))
        for col in _period_columns(q_rows, q_income, 5)
    ]
    ttm = _build_ttm(quarters)

    holders = HoldersInfo(
        insider_pct=_clean(info.get("heldPercentInsiders")),
        institutions_pct=_clean(info.get("heldPercentInstitutions")),
    )

    valuation = ValuationInfo(
        trailing_pe=_clean(info.get("trailingPE")),
        forward_pe=_clean(info.get("forwardPE")),
        ev_to_ebitda=_clean(info.get("enterpriseToEbitda")),
        peg_ratio=_clean(info.get("pegRatio") or info.get("trailingPegRatio")),
        price_to_book=_clean(info.get("priceToBook")),
    )

    filing = None
    if include_filing:
        from agent.data.segments import fetch_filing_facts

        filing = fetch_filing_facts(ticker)

    splits, dividends_per_share = _corporate_actions(t, years)

    return CompanyData(
        profile=profile,
        years=years,
        holders=holders,
        valuation=valuation,
        ttm=ttm,
        quarters=quarters,
        filing=filing,
        peer_pes=_peer_pes(info, ticker),
        historical_pes=_historical_pes(t, years),
        splits=splits,
        dividends_per_share=dividends_per_share,
    )
