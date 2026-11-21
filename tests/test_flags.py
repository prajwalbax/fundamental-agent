from agent.analysis.flags import build_flags
from agent.analysis.metrics import build_metrics
from agent.data.schemas import CompanyData, CompanyProfile, HoldersInfo, ValuationInfo, YearFinancials


def _make_company(years, insider_pct=None, market_cap=5_000_000):
    return CompanyData(
        profile=CompanyProfile(ticker="TEST", name="Test Co", market_cap=market_cap),
        years=years,
        holders=HoldersInfo(insider_pct=insider_pct),
        valuation=ValuationInfo(),
    )


def test_sbc_red_flag_when_sbc_dominates_operating_income():
    years = [
        YearFinancials(label="FY1", revenue=100, gross_profit=70, operating_income=10, stock_based_comp=2,
                        operating_cash_flow=5, capex=-1, total_assets=200, current_assets=80,
                        current_liabilities=40, retained_earnings=20, ebit=10, total_liabilities=100),
        YearFinancials(label="FY2", revenue=140, gross_profit=100, operating_income=12, stock_based_comp=8,
                        operating_cash_flow=6, capex=-1, total_assets=220, current_assets=90,
                        current_liabilities=45, retained_earnings=25, ebit=12, total_liabilities=110),
    ]
    data = _make_company(years)
    metrics = build_metrics(data)
    flags = build_flags(data, metrics)
    titles = [f["title"] for f in flags]
    assert any("eating most of operating profit" in t for t in titles)
    sbc_flag = next(f for f in flags if "eating most" in f["title"])
    assert sbc_flag["tag"] == "red"


def test_margin_expansion_green_flag():
    years = [
        YearFinancials(label="FY1", revenue=100, gross_profit=60, operating_income=5),
        YearFinancials(label="FY2", revenue=150, gross_profit=100, operating_income=20),
    ]
    data = _make_company(years)
    metrics = build_metrics(data)
    flags = build_flags(data, metrics)
    margin_flags = [f for f in flags if "margin has expanded" in f["title"]]
    assert len(margin_flags) == 1
    assert margin_flags[0]["tag"] == "green"


def test_negative_fcf_red_flag():
    years = [
        YearFinancials(label="FY1", revenue=100, operating_cash_flow=-5, capex=-2),
        YearFinancials(label="FY2", revenue=150, operating_cash_flow=-10, capex=-3),
    ]
    data = _make_company(years)
    metrics = build_metrics(data)
    flags = build_flags(data, metrics)
    assert any(f["title"].startswith("Free cash flow has been negative") for f in flags)


def test_high_insider_ownership_green_flag():
    years = [YearFinancials(label="FY1", revenue=100), YearFinancials(label="FY2", revenue=120)]
    data = _make_company(years, insider_pct=0.22)
    metrics = build_metrics(data)
    flags = build_flags(data, metrics)
    assert any("Meaningful insider ownership" in f["title"] and f["tag"] == "green" for f in flags)


def test_net_cash_position_green_flag_instead_of_leverage():
    years = [
        YearFinancials(label="FY1", revenue=100, total_debt=50, cash_and_investments=20, ebit=10),
        YearFinancials(label="FY2", revenue=120, total_debt=40, cash_and_investments=90, ebit=12),
    ]
    data = _make_company(years)
    metrics = build_metrics(data)
    flags = build_flags(data, metrics)
    assert any(f["title"] == "Net cash position" and f["tag"] == "green" for f in flags)
    assert not any("Leverage is high" in f["title"] for f in flags)


def test_piotroski_flag_names_not_evaluable_count():
    years = [
        YearFinancials(label="FY1", net_income=10, total_assets=100, operating_cash_flow=20,
                        total_debt=50, current_assets=40, current_liabilities=30, gross_profit=30, revenue=100),
        YearFinancials(label="FY2", net_income=15, total_assets=110, operating_cash_flow=25,
                        total_debt=30, current_assets=50, current_liabilities=20, gross_profit=45, revenue=120),
    ]
    data = _make_company(years)
    metrics = build_metrics(data)
    flags = build_flags(data, metrics)
    strong = next((f for f in flags if "Piotroski" in f["title"]), None)
    assert strong is not None
    assert "perfect" not in strong["title"].lower()
    assert "not evaluable" in strong["basis"] or "couldn't be evaluated" in strong["basis"]


def test_altman_suppressed_for_mega_cap():
    years = [
        YearFinancials(label="FY1", total_assets=1000, current_assets=400, current_liabilities=200,
                        retained_earnings=100, ebit=150, total_liabilities=500, revenue=900),
        YearFinancials(label="FY2", total_assets=1100, current_assets=420, current_liabilities=210,
                        retained_earnings=120, ebit=160, total_liabilities=520, revenue=950),
    ]
    data = _make_company(years, market_cap=2e11)
    metrics = build_metrics(data)
    flags = build_flags(data, metrics)
    assert metrics["altman_z"] is None
    assert not any("Altman" in f["title"] for f in flags)
