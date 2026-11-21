from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class CompanyProfile(BaseModel):
    ticker: str
    name: str
    sector: Optional[str] = None
    industry: Optional[str] = None
    summary: Optional[str] = None
    market_cap: Optional[float] = None
    shares_outstanding: Optional[float] = None
    current_price: Optional[float] = None
    sector_pe: Optional[float] = None


class YearFinancials(BaseModel):
    """One fiscal year's worth of statement line items. None means yfinance didn't report it."""

    label: str  # e.g. "FY2024" or the raw period end date string
    period_end: Optional[str] = None
    revenue: Optional[float] = None
    gross_profit: Optional[float] = None
    operating_income: Optional[float] = None
    net_income: Optional[float] = None
    ebit: Optional[float] = None
    interest_expense: Optional[float] = None
    stock_based_comp: Optional[float] = None
    operating_cash_flow: Optional[float] = None
    capex: Optional[float] = None
    total_debt: Optional[float] = None
    cash: Optional[float] = None
    cash_and_investments: Optional[float] = None
    eps_diluted: Optional[float] = None
    buybacks: Optional[float] = None
    dividends: Optional[float] = None
    current_assets: Optional[float] = None
    current_liabilities: Optional[float] = None
    total_assets: Optional[float] = None
    total_liabilities: Optional[float] = None
    retained_earnings: Optional[float] = None


class HoldersInfo(BaseModel):
    insider_pct: Optional[float] = None
    institutions_pct: Optional[float] = None


class ValuationInfo(BaseModel):
    trailing_pe: Optional[float] = None
    forward_pe: Optional[float] = None
    ev_to_ebitda: Optional[float] = None
    peg_ratio: Optional[float] = None
    price_to_book: Optional[float] = None


class SegmentLine(BaseModel):
    name: str
    axis: str  # e.g. "ProductOrService" or "BusinessSegment"
    revenue: dict[str, float] = {}  # fiscal-year label -> revenue
    cost_of_revenue: dict[str, float] = {}
    pct_of_revenue_latest: Optional[float] = None


class SegmentData(BaseModel):
    source: str
    fiscal_year_label: str
    lines: list[SegmentLine]


class CompanyData(BaseModel):
    """Everything fetched for one ticker, before any analysis is run on it."""

    profile: CompanyProfile
    years: list[YearFinancials]  # oldest first
    holders: HoldersInfo
    valuation: ValuationInfo
    ttm: Optional[YearFinancials] = None  # trailing four quarters; None if <4 quarters available
    quarters: list[YearFinancials] = []  # oldest first
    segments: Optional[SegmentData] = None
    peer_pes: dict[str, float] = {}  # peer ticker -> trailing P/E
    historical_pes: dict[str, float] = {}  # fiscal-year label -> P/E at fiscal year end
