"""Shared known-input fixtures: one realistic CompanyData and its snapshot. No network."""
from __future__ import annotations

from agent.contracts.snapshot import SourceInfo, make_snapshot
from agent.data.schemas import (
    CompanyData,
    CompanyProfile,
    FilingFacts,
    GrossProfitSplit,
    HoldersInfo,
    SegmentData,
    SegmentLine,
    ValuationInfo,
    YearFinancials,
)

FETCHED_AT = "2026-11-20T14:00:00+00:00"


def _year(label, end, revenue, gp, oi, ni, sbc, ocf, capex, **extra):
    base = dict(
        label=label, period_end=end, revenue=revenue, gross_profit=gp, operating_income=oi,
        net_income=ni, ebit=oi, interest_expense=2.0e9, stock_based_comp=sbc,
        operating_cash_flow=ocf, capex=capex, total_debt=100e9, cash=30e9,
        cash_and_investments=60e9, long_term_marketable_securities=90e9, eps_diluted=ni / 15e9,
        buybacks=-80e9, dividends=-15e9, current_assets=140e9, current_liabilities=150e9,
        total_assets=360e9, total_liabilities=290e9, retained_earnings=1e9,
    )
    base.update(extra)
    return YearFinancials(**base)


def company() -> CompanyData:
    years = [
        _year("FY2022", "2022-09-30", 394e9, 170e9, 119e9, 99.8e9, 9.0e9, 122e9, -10.7e9),
        _year("FY2023", "2023-09-30", 383e9, 169e9, 114e9, 97.0e9, 10.8e9, 110e9, -11.0e9),
        _year("FY2024", "2024-09-30", 391e9, 180e9, 123e9, 93.7e9, 11.7e9, 118e9, -9.4e9),
        _year("FY2025", "2025-09-30", 416e9, 195e9, 133e9, 112e9, 12.9e9, 111e9, -12.7e9),
    ]
    quarters = [
        _year(f"Q{q} 2025", f"2025-{3 * q:02d}-28", 100e9, 47e9, 32e9, 26e9, 3.2e9, 28e9, -3.0e9)
        for q in (1, 2, 3, 4)
    ]
    segments = SegmentData(
        source="10-K inline XBRL",
        fiscal_year_label="FY2025",
        lines=[
            SegmentLine(name="iPhone", axis="ProductOrServiceAxis", revenue={"FY2025": 209.6e9}, pct_of_revenue_latest=50.4),
            SegmentLine(name="Services", axis="ProductOrServiceAxis", revenue={"FY2025": 109.2e9}, pct_of_revenue_latest=26.2),
            SegmentLine(name="Other", axis="ProductOrServiceAxis", revenue={"FY2025": 97.2e9}, pct_of_revenue_latest=23.4),
        ],
        total_revenue=416e9,
        segment_sum=416e9,
        reconciles=True,
        gross_split=[
            GrossProfitSplit(name="Products", revenue=306.8e9, cost_of_revenue=195.2e9, gross_margin_pct=36.4,
                             pct_of_revenue=73.8, pct_of_gross_profit=57.2),
            GrossProfitSplit(name="Services", revenue=109.2e9, cost_of_revenue=25.8e9, gross_margin_pct=76.4,
                             pct_of_revenue=26.2, pct_of_gross_profit=42.8),
        ],
    )
    return CompanyData(
        profile=CompanyProfile(
            ticker="TEST", name="Test Corp", sector="Technology", industry="Consumer Electronics",
            summary="Test Corp designs phones and sells services. It has {braces} and 164,000 employees.",
            market_cap=3.6e12, shares_outstanding=14.8e9, current_price=243.0,
        ),
        years=years,
        holders=HoldersInfo(insider_pct=0.02, institutions_pct=0.62),
        valuation=ValuationInfo(trailing_pe=36.5, forward_pe=31.2, ev_to_ebitda=26.0, peg_ratio=2.4, price_to_book=55.0),
        ttm=None,
        quarters=quarters,
        filing=FilingFacts(fiscal_year_label="FY2025", segments=segments, capex=12.7e9, marketable_securities_noncurrent=90e9),
        peer_pes={"AAA": 20.0, "BBB": 25.0, "CCC": 30.0, "DDD": 35.0},
        historical_pes={"FY2022": 24.4, "FY2023": 29.2, "FY2024": 37.0, "FY2025": 33.0},
        splits={"2024-06-10": 4.0},
        dividends_per_share={"2025": 1.02},
    )


def snapshot(data=None):
    data = data or company()
    return make_snapshot("TEST", FETCHED_AT, [SourceInfo(name="fixture")], data)
