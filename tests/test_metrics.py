from agent.analysis.metrics import (
    cagr,
    pct,
    fcf_series,
    operating_income_before_sbc_series,
    altman_z,
    altman_z_note,
    net_debt,
    net_debt_to_ebit,
    piotroski_f_score,
)
from agent.data.schemas import YearFinancials


def test_cagr_basic():
    # 100 -> 144 over 2 years = 20% CAGR
    assert cagr(100, 144, 2) == 20.0


def test_cagr_none_on_bad_input():
    assert cagr(None, 144, 2) is None
    assert cagr(100, 144, 0) is None
    assert cagr(-100, 144, 2) is None


def test_pct_basic():
    assert pct(50, 200) == 25.0
    assert pct(50, 0) is None
    assert pct(None, 200) is None


def test_fcf_series():
    years = [
        YearFinancials(label="FY1", operating_cash_flow=100, capex=-20),
        YearFinancials(label="FY2", operating_cash_flow=150, capex=-30),
        YearFinancials(label="FY3", operating_cash_flow=None, capex=-10),
    ]
    assert fcf_series(years) == [80, 120, None]


def test_operating_income_before_sbc_series():
    years = [
        YearFinancials(label="FY1", operating_income=10, stock_based_comp=5),
        YearFinancials(label="FY2", operating_income=20, stock_based_comp=None),
    ]
    assert operating_income_before_sbc_series(years) == [15, 20]


def test_altman_z_requires_all_inputs():
    y = YearFinancials(label="FY1", total_assets=1000, current_assets=400,
                        current_liabilities=200, retained_earnings=100,
                        ebit=150, total_liabilities=500, revenue=900)
    assert altman_z(y, market_cap=2000) is not None
    y_missing = YearFinancials(label="FY1", total_assets=1000)
    assert altman_z(y_missing, market_cap=2000) is None


def test_altman_z_suppressed_for_mega_caps_and_financials():
    y = YearFinancials(label="FY1", total_assets=1000, current_assets=400,
                        current_liabilities=200, retained_earnings=100,
                        ebit=150, total_liabilities=500, revenue=900)
    assert altman_z(y, market_cap=2e11) is None
    assert altman_z_note(market_cap=2e11, sector="Technology") is not None
    assert altman_z(y, market_cap=2000, sector="Financial Services") is None
    assert altman_z_note(market_cap=2000, sector="Financial Services") is not None


def test_net_debt_and_net_debt_to_ebit():
    y = YearFinancials(label="FY1", total_debt=100, cash_and_investments=150, ebit=50)
    assert net_debt(y) == -50  # net cash
    assert net_debt_to_ebit(y) == -1.0

    y2 = YearFinancials(label="FY2", total_debt=300, cash_and_investments=50, ebit=100)
    assert net_debt(y2) == 250
    assert net_debt_to_ebit(y2) == 2.5


def test_net_debt_counts_long_term_marketable_securities():
    # Apple-shaped: debt exceeds short-term cash, but not cash plus long-term securities.
    y = YearFinancials(label="FY1", total_debt=80, cash_and_investments=57, long_term_marketable_securities=80)
    assert net_debt(y) == -57


def test_piotroski_scores_only_evaluable_criteria():
    prior = YearFinancials(
        label="FY0", net_income=10, total_assets=100, operating_cash_flow=8,
        total_debt=50, current_assets=40, current_liabilities=30,
        gross_profit=30, revenue=100,
    )
    latest = YearFinancials(
        label="FY1", net_income=15, total_assets=110, operating_cash_flow=20,
        total_debt=40, current_assets=50, current_liabilities=25,
        gross_profit=40, revenue=120,
    )
    result = piotroski_f_score(prior, latest)
    assert result["max_possible"] == 9
    assert result["evaluable"] == 8  # all 8 evaluable criteria have data here
    assert result["not_evaluable"] == 1  # "no new shares issued" never evaluable from this data source
    assert result["score"] >= 6  # most should be favorable given the inputs chosen
