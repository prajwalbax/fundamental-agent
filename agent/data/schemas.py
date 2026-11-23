from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, model_serializer


class CompanyProfile(BaseModel):
    ticker: str
    name: str
    sector: Optional[str] = None
    industry: Optional[str] = None
    summary: Optional[str] = None
    market_cap: Optional[float] = None
    shares_outstanding: Optional[float] = None
    current_price: Optional[float] = None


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
    long_term_marketable_securities: Optional[float] = None
    eps_diluted: Optional[float] = None
    buybacks: Optional[float] = None
    dividends: Optional[float] = None
    current_assets: Optional[float] = None
    current_liabilities: Optional[float] = None
    total_assets: Optional[float] = None
    total_liabilities: Optional[float] = None
    retained_earnings: Optional[float] = None
    # Added for report v2 (ROE, dilution, tax). Left out of the serialized form while None
    # (see _drop_unset_v2_fields) so snapshots fetched before they existed keep their hash.
    stockholders_equity: Optional[float] = None
    diluted_average_shares: Optional[float] = None
    net_common_stock_issuance: Optional[float] = None  # negative = net buyback
    ebitda: Optional[float] = None
    pretax_income: Optional[float] = None
    tax_provision: Optional[float] = None

    @model_serializer(mode="wrap")
    def _drop_unset_v2_fields(self, handler):
        data = handler(self)
        for key in V2_FIELDS:
            if data.get(key, 0) is None:
                data.pop(key, None)
        return data


# Fields added after snapshot.v1 shipped. A None value is omitted when serialized, so the
# canonical hash of an older snapshot (which never had them) doesn't change.
V2_FIELDS = (
    "stockholders_equity", "diluted_average_shares", "net_common_stock_issuance",
    "ebitda", "pretax_income", "tax_provision",
)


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
    axis: str  # e.g. "ProductOrServiceAxis" or "StatementBusinessSegmentsAxis"
    revenue: dict[str, float] = {}  # fiscal-year label -> revenue
    cost_of_revenue: dict[str, float] = {}
    pct_of_revenue_latest: Optional[float] = None


class GrossProfitSplit(BaseModel):
    """Revenue/cost for a member the filing reports cost of sales for (e.g. Apple's Products vs Services)."""

    name: str
    revenue: float
    cost_of_revenue: float
    gross_margin_pct: float
    pct_of_revenue: Optional[float] = None
    pct_of_gross_profit: Optional[float] = None


class SegmentData(BaseModel):
    source: str
    fiscal_year_label: str
    lines: list[SegmentLine]
    total_revenue: Optional[float] = None  # the filing's own consolidated revenue for the same year
    segment_sum: Optional[float] = None
    reconciles: Optional[bool] = None  # segment_sum within tolerance of total_revenue
    gross_split: list[GrossProfitSplit] = []


class FilingFacts(BaseModel):
    """Figures read straight from the latest 10-K, used both for segments and to cross-check yfinance."""

    fiscal_year_label: str
    segments: Optional[SegmentData] = None
    capex: Optional[float] = None  # PaymentsToAcquirePropertyPlantAndEquipment, positive
    marketable_securities_noncurrent: Optional[float] = None


class CompanyData(BaseModel):
    """Everything fetched for one ticker, before any analysis is run on it."""

    profile: CompanyProfile
    years: list[YearFinancials]  # oldest first
    holders: HoldersInfo
    valuation: ValuationInfo
    ttm: Optional[YearFinancials] = None  # trailing four quarters; None if <4 quarters available
    quarters: list[YearFinancials] = []  # oldest first
    filing: Optional[FilingFacts] = None
    peer_pes: dict[str, float] = {}  # peer ticker -> trailing P/E
    historical_pes: dict[str, float] = {}  # fiscal-year label -> P/E at fiscal year end
    # Corporate actions over the analysis window, so the record can flag them.
    splits: dict[str, float] = {}  # ISO date -> split ratio (e.g. 4.0 for 4-for-1)
    dividends_per_share: dict[str, float] = {}  # calendar year -> total cash dividends per share

    @property
    def segments(self) -> Optional[SegmentData]:
        return self.filing.segments if self.filing else None
