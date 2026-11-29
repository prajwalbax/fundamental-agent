"""Formula registry: one entry per kind of figure the analysis record can contain.

Each figure in an analysis.v1 record carries a `formula_id` from here, the unit it is
expressed in, and the snapshot fields it was computed from. The descriptions also
generate the report's methodology appendix, so they are written for a reader.

Lookup is by the figure's key in the record, most specific first: "parent.key", then
"key". A new metric must be registered here; tests/test_record.py fails on any
unregistered figure.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class FormulaSpec:
    formula_id: str
    unit: str
    description: str
    inputs: tuple[str, ...] = field(default_factory=tuple)
    in_methodology: bool = True


def _f(formula_id, unit, description, *inputs, in_methodology=True):
    return FormulaSpec(formula_id, unit, description, tuple(inputs), in_methodology)


# Shared specs reused under several keys.
_REVENUE = _f("source.revenue.v1", "usd", "Total revenue as reported by the data source.", "revenue")
_PCT_SHARE = _f("segment.share.v1", "pct", "Segment revenue as a share of the 10-K's reported consolidated revenue (not forced to sum to 100%).", "filing.segments")
_PE = _f("source.pe.v1", "x", "Price-to-earnings multiple as reported by Yahoo.", "valuation.trailing_pe", "valuation.forward_pe")
_TEXT = _f("text.as_stated.v1", "as_stated", "A number quoted inside a computed note; it repeats a figure computed elsewhere in the record.", in_methodology=False)

REGISTRY: dict[str, FormulaSpec] = {
    # --- profile
    "profile.market_cap": _f("source.market_cap.v1", "usd", "Market capitalization from Yahoo at fetch time.", "profile.market_cap"),
    "profile.shares_outstanding": _f("source.shares_outstanding.v1", "count", "Shares outstanding from Yahoo at fetch time.", "profile.shares_outstanding"),
    "profile.current_price": _f("source.price.v1", "usd_per_share", "Last price from Yahoo at fetch time.", "profile.current_price"),

    # --- metrics: per-year series
    "metrics.revenue": _REVENUE,
    "ttm.revenue": _f("ttm.revenue.v1", "usd", "Sum of the last four reported quarters' revenue.", "quarters.revenue"),
    "revenue_growth_pct": _f("yoy_growth.v1", "pct", "Year-over-year revenue growth: (this year ÷ prior year − 1) × 100.", "revenue"),
    "gross_profit": _f("source.gross_profit.v1", "usd", "Gross profit as reported by the data source.", "gross_profit"),
    "operating_income": _f("source.operating_income.v1", "usd", "Operating income as reported by the data source.", "operating_income"),
    "net_income": _f("source.net_income.v1", "usd", "Net income as reported by the data source.", "net_income"),
    "gross_margin_pct": _f("gross_margin.v1", "pct", "Gross profit ÷ revenue × 100.", "gross_profit", "revenue"),
    "operating_margin_pct": _f("operating_margin.v1", "pct", "Operating income ÷ revenue × 100.", "operating_income", "revenue"),
    "operating_income_before_sbc": _f("operating_income_pre_sbc.v1", "usd", "Operating income plus stock-based compensation.", "operating_income", "stock_based_comp"),
    "free_cash_flow": _f("fcf.v1", "usd", "Free cash flow: operating cash flow minus capital expenditure.", "operating_cash_flow", "capex"),
    "sbc_pct_of_operating_income": _f("sbc_share.v1", "pct", "Stock-based compensation ÷ operating income × 100.", "stock_based_comp", "operating_income"),
    "sbc_pct_of_operating_income_series": _f("sbc_share.v1", "pct", "Stock-based compensation ÷ operating income × 100, per year.", "stock_based_comp", "operating_income", in_methodology=False),

    # --- metrics: scalars
    "revenue_cagr_pct": _f("cagr.v1", "pct", "Compound annual revenue growth from the first to the latest fiscal year.", "revenue"),
    "revenue_cagr_ex_latest_year_pct": _f("cagr_ex_latest.v1", "pct", "Compound annual revenue growth excluding the latest fiscal year, to show whether one strong year is pulling the CAGR up.", "revenue"),
    "current_ratio": _f("current_ratio.v1", "ratio", "Current assets ÷ current liabilities, latest year.", "current_assets", "current_liabilities"),
    "net_debt": _f("net_debt.v1", "usd", "Total debt minus cash, short-term investments and long-term marketable securities. Negative means net cash.", "total_debt", "cash_and_investments", "long_term_marketable_securities"),
    "net_debt_to_ebit": _f("net_debt_to_ebit.v1", "x", "Net debt ÷ EBIT, latest year.", "total_debt", "cash_and_investments", "ebit"),
    "interest_coverage": _f("interest_coverage.v1", "x", "EBIT ÷ interest expense, latest year.", "ebit", "interest_expense"),
    "altman_z": _f("altman_z.v1", "score", "Altman Z-score (original public-manufacturer weights). Not computed for financials or very large market caps, where the market-cap term dominates.", "current_assets", "current_liabilities", "total_assets", "retained_earnings", "ebit", "total_liabilities", "revenue", "profile.market_cap"),
    "piotroski.score": _f("piotroski.v1", "score", "Piotroski F-score: criteria met out of those evaluable on the fixed 9-criteria scale. 'No new shares issued' is never evaluable from this source.", "net_income", "operating_cash_flow", "total_assets", "total_debt", "current_assets", "current_liabilities", "gross_profit", "revenue"),
    "piotroski.evaluable": _f("piotroski.v1", "count", "Piotroski criteria that could be evaluated.", in_methodology=False),
    "piotroski.not_evaluable": _f("piotroski.v1", "count", "Piotroski criteria that could not be evaluated.", in_methodology=False),
    "piotroski.max_possible": _f("piotroski.v1", "count", "Size of the fixed Piotroski scale (9).", in_methodology=False),
    "quarterly_operating_margin.operating_margin_pct": _f("operating_margin.v1", "pct", "Operating income ÷ revenue × 100, per quarter.", "quarters.operating_income", "quarters.revenue", in_methodology=False),
    "ttm.gross_margin_pct": _f("ttm.gross_margin.v1", "pct", "Trailing-twelve-month gross margin from the last four quarters.", "quarters.gross_profit", "quarters.revenue"),
    "ttm.operating_margin_pct": _f("ttm.operating_margin.v1", "pct", "Trailing-twelve-month operating margin from the last four quarters.", "quarters.operating_income", "quarters.revenue", in_methodology=False),
    "ttm.free_cash_flow": _f("ttm.fcf.v1", "usd", "Trailing-twelve-month free cash flow from the last four quarters.", "quarters.operating_cash_flow", "quarters.capex", in_methodology=False),
    "ttm.sbc_pct_of_operating_income": _f("ttm.sbc_share.v1", "pct", "Trailing-twelve-month stock-based compensation ÷ operating income × 100.", "quarters.stock_based_comp", "quarters.operating_income", in_methodology=False),
    "ttm.net_debt": _f("net_debt.v1", "usd", "Net debt at the latest quarter end.", "quarters.total_debt", "quarters.cash_and_investments", in_methodology=False),
    # --- metrics: report v2 (earnings quality, returns, capital allocation)
    "eps_diluted": _f("source.eps.v1", "usd_per_share", "Diluted earnings per share as reported by the data source.", "eps_diluted"),
    "net_margin_pct": _f("net_margin.v1", "pct", "Net income ÷ revenue × 100.", "net_income", "revenue"),
    "operating_cash_flow": _f("source.ocf.v1", "usd", "Cash generated by operations, as reported in the cash-flow statement.", "operating_cash_flow"),
    "capex": _f("source.capex.v1", "usd", "Capital expenditure (cash spent on property and equipment), shown as a positive amount.", "capex"),
    "stock_based_comp": _f("source.sbc.v1", "usd", "Stock-based compensation as reported in the cash-flow statement.", "stock_based_comp"),
    "owner_cash": _f("owner_cash.v1", "usd", "Owner cash: free cash flow minus stock-based compensation, treating share-based pay as the real cost it is.", "operating_cash_flow", "capex", "stock_based_comp"),
    "fcf_conversion_pct": _f("fcf_conversion.v1", "pct", "Free cash flow ÷ net income × 100: how much of reported profit arrived as spendable cash. Only when net income is positive.", "operating_cash_flow", "capex", "net_income"),
    "capex_pct_of_revenue": _f("capex_intensity.v1", "pct", "Capital expenditure ÷ revenue × 100.", "capex", "revenue"),
    "roe_pct": _f("roe.v1", "pct", "Return on equity: net income ÷ average shareholders' equity (opening and closing) × 100; the first year uses closing equity. Not shown when equity is negative.", "net_income", "stockholders_equity"),
    "stockholders_equity": _f("source.equity.v1", "usd", "Total shareholders' equity (book value) at year end.", "stockholders_equity"),
    "diluted_shares": _f("source.diluted_shares.v1", "count", "Weighted-average diluted share count for the year.", "diluted_average_shares"),
    "fcf_per_share": _f("fcf_per_share.v1", "usd_per_share", "Free cash flow ÷ weighted-average diluted shares.", "operating_cash_flow", "capex", "diluted_average_shares"),
    "dividends_paid": _f("source.dividends_paid.v1", "usd", "Cash dividends paid in the year, shown as a positive amount.", "dividends"),
    "buybacks": _f("source.buybacks.v1", "usd", "Cash spent repurchasing shares in the year, shown as a positive amount.", "buybacks"),
    "returned_to_owners": _f("returned_to_owners.v1", "usd", "Cash dividends plus share buybacks in the year.", "dividends", "buybacks"),
    "share_count_change_pct": _f("share_count_change.v1", "pct", "Change in diluted share count from the first to the latest fiscal year × 100. Negative means fewer shares (each owns more of the company).", "diluted_average_shares"),
    "fcf_yield_pct": _f("fcf_yield.v1", "pct", "Free cash flow ÷ market cap × 100: the cash return a buyer of the whole company at today's price would get.", "operating_cash_flow", "capex", "profile.market_cap"),
    "capital_returns.dividend_yield_pct": _f("dividend_yield.v1", "pct", "Latest fiscal year's cash dividends ÷ market cap × 100.", "dividends", "profile.market_cap"),
    "capital_returns.buyback_yield_pct": _f("buyback_yield.v1", "pct", "Latest fiscal year's buybacks ÷ market cap × 100.", "buybacks", "profile.market_cap"),
    "capital_returns.payout_ratio_pct": _f("payout_ratio.v1", "pct", "Cash dividends ÷ net income × 100.", "dividends", "net_income"),
    "capital_returns.fcf_payout_pct": _f("fcf_payout.v1", "pct", "Dividends plus buybacks ÷ free cash flow × 100. Above 100 means returns exceeded the cash generated.", "dividends", "buybacks", "operating_cash_flow", "capex"),
    "teach.gross_profit_per_revenue_dollar": _f("teach.per_dollar.v1", "usd", "A ratio restated per $1 for plain-language examples: gross margin ÷ 100.", "gross_profit", "revenue", in_methodology=False),
    "teach.operating_profit_per_revenue_dollar": _f("teach.per_dollar.v1", "usd", "Operating margin ÷ 100.", "operating_income", "revenue", in_methodology=False),
    "teach.net_income_per_revenue_dollar": _f("teach.per_dollar.v1", "usd", "Net margin ÷ 100.", "net_income", "revenue", in_methodology=False),
    "teach.fcf_per_revenue_dollar": _f("teach.per_dollar.v1", "usd", "Free cash flow ÷ revenue.", "operating_cash_flow", "capex", "revenue", in_methodology=False),
    "teach.earnings_per_price_dollar": _f("teach.per_dollar.v1", "usd", "1 ÷ trailing P/E: earnings bought per $1 of share price.", "valuation.trailing_pe", in_methodology=False),
    "teach.fcf_per_price_dollar": _f("teach.per_dollar.v1", "usd", "Free cash flow ÷ market cap: cash flow bought per $1 of market value.", "operating_cash_flow", "capex", "profile.market_cap", in_methodology=False),
    "teach.price_to_fcf": _f("price_to_fcf.v1", "x", "Market cap ÷ latest fiscal year's free cash flow.", "profile.market_cap", "operating_cash_flow", "capex"),

    "sales_breakdown_per_100.cost_of_sales": _f("per_100.cost_of_sales.v1", "usd", "Where each $100 of sales went: 100 − gross margin went on direct costs (cost of sales).", "gross_profit", "revenue"),
    "sales_breakdown_per_100.operating_costs": _f("per_100.operating_costs.v1", "usd", "Gross margin − operating margin: the part of each $100 spent running the business (research, sales, administration).", "gross_profit", "operating_income", "revenue"),
    "sales_breakdown_per_100.interest_tax_other": _f("per_100.other.v1", "usd", "Operating margin − net margin: the part of each $100 that went on interest, tax and other items.", "operating_income", "net_income", "revenue"),
    "sales_breakdown_per_100.net_profit": _f("net_margin.v1", "usd", "Net margin: the part of each $100 of sales left as net profit.", "net_income", "revenue", in_methodology=False),
    "balance_sheet.cash_and_investments": _f("cash_like.v1", "usd", "Cash, short-term investments and long-term marketable securities at year end.", "cash_and_investments", "long_term_marketable_securities"),
    "balance_sheet.total_debt": _f("source.total_debt.v1", "usd", "Total debt at year end, as reported by the data source.", "total_debt"),

    "corporate_actions.splits": _f("source.splits.v1", "ratio", "Stock splits in the analysis window (ratio, e.g. 4 for 4-for-1).", "splits"),
    "corporate_actions.dividends_per_share": _f("source.dividends.v1", "usd_per_share", "Cash dividends per share, summed per calendar year.", "dividends"),

    # --- flags
    "durability": _f("flag.durability.v1", "score", "Rule-assigned 0-100 likelihood that a flag's underlying trend persists.", in_methodology=False),
    "impact": _f("flag.impact.v1", "score", "Rule-assigned 0-100 weight a flag should carry in the thesis.", in_methodology=False),

    # --- valuation
    "trailing_pe": _PE,
    "forward_pe": _PE,
    "ev_to_ebitda": _f("source.ev_ebitda.v1", "x", "Enterprise value ÷ EBITDA as reported by Yahoo.", "valuation.ev_to_ebitda"),
    "peg_ratio": _f("source.peg.v1", "ratio", "P/E ÷ expected earnings growth, as reported by Yahoo.", "valuation.peg_ratio"),
    "price_to_book": _f("source.pb.v1", "x", "Price ÷ book value per share, as reported by Yahoo.", "valuation.price_to_book"),
    "peer_pes": _f("peer_pe.v1", "x", "Trailing P/E of the largest companies in the same Yahoo industry; used only with at least 4 usable peers.", "peer_pes"),
    "peer_median_pe": _f("peer_pe_median.v1", "x", "Median of the peer trailing P/Es.", "peer_pes", in_methodology=False),
    "historical_pe_range.min": _f("historical_pe.v1", "x", "Fiscal-year-end close ÷ that year's diluted EPS, for each fiscal year in the window; min, median and max.", "historical_prices", "eps_diluted"),
    "historical_pe_range.median": _f("historical_pe.v1", "x", "Median historical fiscal-year-end P/E.", "historical_prices", "eps_diluted", in_methodology=False),
    "historical_pe_range.max": _f("historical_pe.v1", "x", "Maximum historical fiscal-year-end P/E.", "historical_prices", "eps_diluted", in_methodology=False),
    "historical_pe_range.by_year": _f("historical_pe.v1", "x", "Historical fiscal-year-end P/E by year.", "historical_prices", "eps_diluted", in_methodology=False),
    "reverse_dcf.implied_growth_pct": _f("reverse_dcf.v1", "pct", "Reverse DCF: the constant annual FCF growth over 10 years that, with a Gordon-growth terminal value at 9% discount and 3% terminal growth, equals enterprise value.", "operating_cash_flow", "capex", "profile.market_cap", "total_debt", "cash_and_investments"),
    "reverse_dcf.terminal_value_share_pct": _f("reverse_dcf.terminal_share.v1", "pct", "Share of the reverse-DCF value that comes from the terminal value.", "operating_cash_flow", "capex", in_methodology=False),
    "dcf_sensitivity.discount_rates_pct": _f("dcf.assumption.v1", "pct", "Discount rates used in the sensitivity grid.", in_methodology=False),
    "dcf_sensitivity.terminal_growth_pct": _f("dcf.assumption.v1", "pct", "Terminal growth rates used in the sensitivity grid.", in_methodology=False),
    "dcf_sensitivity.implied_growth_pct": _f("reverse_dcf.sensitivity.v1", "pct", "Reverse-DCF implied growth at each discount rate (8–10%) × terminal growth (2–3%) pair.", "operating_cash_flow", "capex", "profile.market_cap"),
    "earnings_yield_pct": _f("earnings_yield.v1", "pct", "100 ÷ P/E.", "valuation.trailing_pe"),
    "shareholder_yield_pct": _f("shareholder_yield.v1", "pct", "Latest-year buybacks plus dividends ÷ market cap × 100.", "buybacks", "dividends", "profile.market_cap"),
    "dcf_assumptions.discount_rate_pct": _f("dcf.assumption.v1", "pct", "Fixed DCF discount rate.", in_methodology=False),
    "dcf_assumptions.terminal_growth_pct": _f("dcf.assumption.v1", "pct", "Fixed DCF terminal growth rate.", in_methodology=False),
    "dcf_assumptions.years": _f("dcf.assumption.v1", "years", "Length of the explicit DCF forecast.", in_methodology=False),
    "dcf_assumptions.starting_fcf": _f("fcf.v1", "usd", "Latest fiscal year's free cash flow, the DCF's starting point.", "operating_cash_flow", "capex", in_methodology=False),

    # --- valuation: fair value, entry level and five-year scenarios (agent/analysis/fair_value.py)
    "fair_value.starting_cash_flow": _f("fair_value.dcf.v1", "usd", "Fair value (operating companies): a 10-year DCF on owner cash (free cash flow minus stock-based pay, TTM when available). Growth fades in a straight line from the case's starting rate to its terminal rate; the base starting rate is the lower of the revenue CAGR and the CAGR excluding the latest year, clamped to 0–15%. Bear/base/bull: growth −5/0/+4 points, discount 10/9/8.5%, terminal 2.5/3/3.5%. Value per share = (present value + net cash) ÷ shares outstanding.", "operating_cash_flow", "capex", "stock_based_comp", "total_debt", "cash_and_investments", "profile.shares_outstanding"),
    "fair_value.base_growth_pct": _f("fair_value.dcf.v1", "pct", "Base-case starting growth rate.", "revenue", in_methodology=False),
    "fair_value.net_cash": _f("net_debt.v1", "usd", "Net cash (minus net debt) added to the DCF value.", "total_debt", "cash_and_investments", in_methodology=False),
    "fair_value.shares": _f("source.shares_outstanding.v1", "count", "Shares the value is divided among.", "profile.shares_outstanding", in_methodology=False),
    "fair_value.years": _f("dcf.assumption.v1", "years", "Length of the fair-value DCF forecast.", in_methodology=False),
    "fair_value.book_value_per_share": _f("fair_value.justified_pb.v1", "usd_per_share", "Fair value (banks, insurers, brokers): justified price-to-book, (ROE − g) ÷ (cost of equity − g) × book value per share. Bear/base/bull: ROE −3/0/+2 points, cost of equity 11/10/9.5%, growth 2.5/3/3.5%.", "stockholders_equity", "net_income", "profile.shares_outstanding"),
    "fair_value.roe_pct": _f("roe.v1", "pct", "Latest return on equity used by the justified price-to-book.", "net_income", "stockholders_equity", in_methodology=False),
    "fair_value.cases.growth_pct": _f("fair_value.dcf.v1", "pct", "The case's starting growth rate.", in_methodology=False),
    "fair_value.cases.roe_pct": _f("fair_value.justified_pb.v1", "pct", "The case's return on equity.", in_methodology=False),
    "fair_value.cases.discount_rate_pct": _f("dcf.assumption.v1", "pct", "The case's discount rate (cost of equity for a lender).", in_methodology=False),
    "fair_value.cases.terminal_growth_pct": _f("dcf.assumption.v1", "pct", "The case's long-run growth rate.", in_methodology=False),
    "fair_value.cases.value_per_share": _f("fair_value.dcf.v1", "usd_per_share", "The case's value per share.", in_methodology=False),
    "fair_value.cases.terminal_value_share_pct": _f("reverse_dcf.terminal_share.v1", "pct", "Share of the case's value that comes from the terminal value.", in_methodology=False),
    "fair_value.bear_value": _f("fair_value.dcf.v1", "usd_per_share", "Bear-case value per share.", in_methodology=False),
    "fair_value.base_value": _f("fair_value.dcf.v1", "usd_per_share", "Base-case value per share.", in_methodology=False),
    "fair_value.bull_value": _f("fair_value.dcf.v1", "usd_per_share", "Bull-case value per share.", in_methodology=False),
    "fair_value.price": _f("source.price.v1", "usd_per_share", "Share price the fair value is compared with.", "profile.current_price", in_methodology=False),
    "fair_value.price_above_base_pct": _f("fair_value.gap.v1", "pct", "(Share price ÷ base-case value − 1) × 100. Positive means the price is above the base-case value.", "profile.current_price"),
    "fair_value.margin_of_safety_pct": _f("fair_value.entry.v1", "pct", "Entry level = base-case value × (1 − margin of safety). The margin is 15% for the higher-quality tier (Piotroski 6 or more, operating margin no lower than at the start, no red flag with impact 70 or more) and 25% otherwise. The price-position label compares the price with the entry level and the base and bull values.", "profile.current_price"),
    "fair_value.entry_price": _f("fair_value.entry.v1", "usd_per_share", "Entry level per share.", in_methodology=False),
    "fair_value.sensitivity.discount_rates_pct": _f("dcf.assumption.v1", "pct", "Discount rates in the value sensitivity grid.", in_methodology=False),
    "fair_value.sensitivity.terminal_growth_pct": _f("dcf.assumption.v1", "pct", "Terminal growth rates in the value sensitivity grid.", in_methodology=False),
    "fair_value.sensitivity.value_per_share": _f("fair_value.sensitivity.v1", "usd_per_share", "Base-case value per share at each discount rate × terminal growth pair.", in_methodology=False),
    "fair_value.earnings_check.eps": _f("fair_value.earnings_check.v1", "usd_per_share", "Earnings cross-check: latest diluted EPS × the company's own lowest, median and highest fiscal-year-end P/E.", "eps_diluted", "historical_prices"),
    "fair_value.earnings_check.pe_low": _f("historical_pe.v1", "x", "Lowest historical P/E.", in_methodology=False),
    "fair_value.earnings_check.pe_mid": _f("historical_pe.v1", "x", "Median historical P/E.", in_methodology=False),
    "fair_value.earnings_check.pe_high": _f("historical_pe.v1", "x", "Highest historical P/E.", in_methodology=False),
    "fair_value.earnings_check.value_low": _f("fair_value.earnings_check.v1", "usd_per_share", "EPS × lowest historical P/E.", in_methodology=False),
    "fair_value.earnings_check.value_mid": _f("fair_value.earnings_check.v1", "usd_per_share", "EPS × median historical P/E.", in_methodology=False),
    "fair_value.earnings_check.value_high": _f("fair_value.earnings_check.v1", "usd_per_share", "EPS × highest historical P/E.", in_methodology=False),
    "scenarios.years": _f("scenarios.v1", "years", "Five-year scenarios: EPS grows at the case's starting growth rate (bear/base/bull as in the fair value), the stock ends at the company's lowest/median/highest historical P/E (clamped to 8–40×, with a note when the history runs higher; 12/16/20× without history), and dividends per share grow with earnings. The yearly return (IRR) is what a buyer at today's price would earn on that path.", "eps_diluted", "dividends", "historical_prices", "profile.current_price"),
    "scenarios.price": _f("source.price.v1", "usd_per_share", "Purchase price the scenarios start from.", "profile.current_price", in_methodology=False),
    "scenarios.eps_start": _f("source.eps.v1", "usd_per_share", "Starting diluted EPS.", "eps_diluted", in_methodology=False),
    "scenarios.dividend_per_share_start": _f("scenarios.dps.v1", "usd_per_share", "Latest fiscal year's cash dividends ÷ shares outstanding.", "dividends", "profile.shares_outstanding", in_methodology=False),
    "scenarios.hurdle_rate_pct": _f("dcf.assumption.v1", "pct", "The base-case discount rate, shown as the return the valuation demands.", in_methodology=False),
    "scenarios.cases.eps_growth_pct": _f("scenarios.v1", "pct", "The case's yearly EPS growth.", in_methodology=False),
    "scenarios.cases.exit_pe": _f("scenarios.v1", "x", "The case's P/E at the end of year five.", in_methodology=False),
    "scenarios.cases.eps_end": _f("scenarios.v1", "usd_per_share", "EPS after five years of growth.", in_methodology=False),
    "scenarios.cases.price_end": _f("scenarios.v1", "usd_per_share", "Year-five share price: year-five EPS × exit P/E.", in_methodology=False),
    "scenarios.cases.dividends_total": _f("scenarios.v1", "usd_per_share", "Dividends per share received over the five years.", in_methodology=False),
    "scenarios.cases.irr_pct": _f("scenarios.irr.v1", "pct", "Yearly return (internal rate of return) on the case's path, from today's price.", in_methodology=False),

    # --- assessment: scorecard and risk monitor (agent/analysis/assessment.py)
    "assessment.scorecard.value": _f("scorecard.v1", "as_stated", "Beginner scorecard: each check reads one figure computed elsewhere and passes, is mixed or fails against fixed thresholds (growth: pass ≥ 5%, fail < 0%; operating margin: ≥ 15% / < 5%, or return on equity ≥ 12% / < 8% for a lender; FCF conversion: ≥ 80% / < 50%; net debt ÷ EBIT: ≤ 1× / > 3×, net cash passes; share count change: ≤ 0% / > 5%; price: at or below the base-case value passes, above the bull case fails)."),
    "assessment.scorecard.pass_at": _f("scorecard.v1", "as_stated", "Scorecard pass threshold.", in_methodology=False),
    "assessment.scorecard.fail_at": _f("scorecard.v1", "as_stated", "Scorecard fail threshold.", in_methodology=False),
    "assessment.risk_monitor.value": _f("risk_monitor.v1", "as_stated", "Risk monitor: the current value of a figure computed elsewhere, and the level that should trigger a reassessment (fixed levels, or the current value shifted by a fixed step: operating margin −3 points, a lender's return on equity −3 points, stock pay +5 points, segment share +5 points; price above the bull-case value)."),
    "assessment.risk_monitor.trigger": _f("risk_monitor.v1", "as_stated", "Risk monitor reassessment level.", in_methodology=False),

    # --- segments (10-K)
    "segments.lines.revenue": _f("filing.segment_revenue.v1", "usd", "Segment revenue read from the 10-K's inline XBRL, for the filing's own fiscal year only, using the largest set of members that reconciles to reported revenue within 0.1%.", "filing.segments"),
    "segments.lines.cost_of_revenue": _f("filing.segment_cost.v1", "usd", "Segment cost of revenue read from the 10-K.", "filing.segments", in_methodology=False),
    "segments.lines.pct_of_revenue_latest": _PCT_SHARE,
    "segments.total_revenue": _f("filing.revenue.v1", "usd", "Consolidated revenue as reported in the 10-K.", "filing.segments", in_methodology=False),
    "segments.segment_sum": _f("filing.segment_sum.v1", "usd", "Sum of the reconciling segment members.", "filing.segments", in_methodology=False),
    "segments.gross_split.revenue": _f("filing.gross_split.v1", "usd", "Revenue for a line the 10-K reports cost of sales for (e.g. Products vs Services).", "filing.segments", in_methodology=False),
    "segments.gross_split.cost_of_revenue": _f("filing.gross_split.v1", "usd", "Cost of sales for that line.", "filing.segments", in_methodology=False),
    "segments.gross_split.gross_margin_pct": _f("filing.gross_split.margin.v1", "pct", "Gross margin of a Products/Services-style line: (revenue − cost of sales) ÷ revenue × 100.", "filing.segments"),
    "segments.gross_split.pct_of_revenue": _PCT_SHARE,
    "segments.gross_split.pct_of_gross_profit": _f("filing.gross_split.share.v1", "pct", "That line's share of total gross profit.", "filing.segments", in_methodology=False),

    "text": _TEXT,
}

# Dict keys whose children are data labels (fiscal years, peer tickers, dates) rather than
# schema keys, so a child figure is looked up under the parent's formula.
MAP_KEYS = {"by_year", "peer_pes", "revenue", "cost_of_revenue", "splits", "dividends_per_share"}

# Display-only internals that are never cited and so never indexed.
SKIP_KEYS = {"gauge_zones", "gauge_max", "gauge_value", "labels", "criteria", "label", "name", "axis",
             "tag", "title", "source", "fiscal_year_label", "zone_label", "valued_against",
             "is_heuristic_not_sector_adjusted", "reconciles", "growth_concentrated_in_latest_year",
             "question", "measure", "why", "status", "direction", "kind", "method", "rating", "quality_tier",
             "exit_pe_basis", "growth_basis", "starting_cash_basis", "higher_is_better"}


def lookup(path_keys: list[str]) -> Optional[FormulaSpec]:
    """Most-specific match over the schema keys on the path (section first)."""
    for width in range(min(3, len(path_keys)), 0, -1):
        key = ".".join(path_keys[-width:])
        if key in REGISTRY:
            return REGISTRY[key]
    return None


def methodology() -> list[dict]:
    """One row per distinct formula, for the report appendix."""
    seen: dict[str, dict] = {}
    for spec in REGISTRY.values():
        if spec.in_methodology and spec.formula_id not in seen:
            seen[spec.formula_id] = {"formula_id": spec.formula_id, "unit": spec.unit, "description": spec.description}
    return sorted(seen.values(), key=lambda r: r["formula_id"])
