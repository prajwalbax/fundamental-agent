from agent.analysis.valuation import (
    IMPLAUSIBLE_GROWTH_PCT,
    MIN_PEERS,
    _dcf_components,
    _dcf_present_value,
    build_valuation,
    reverse_dcf_implied_growth,
    sensitivity_grid,
)
from agent.data.schemas import CompanyData, CompanyProfile, HoldersInfo, ValuationInfo, YearFinancials


def test_reverse_dcf_round_trips_to_target_value():
    fcf0 = 10_000.0
    target = _dcf_present_value(fcf0, growth_pct=8.0)
    result = reverse_dcf_implied_growth(fcf0, target)
    assert abs(result["implied_growth_pct"] - 8.0) < 0.5


def test_reverse_dcf_reports_terminal_value_share():
    fcf0 = 10_000.0
    target = _dcf_present_value(fcf0, growth_pct=8.0)
    result = reverse_dcf_implied_growth(fcf0, target)
    explicit, terminal = _dcf_components(fcf0, result["implied_growth_pct"])
    assert abs(result["terminal_value_share_pct"] - 100 * terminal / (explicit + terminal)) < 0.2
    assert 50 < result["terminal_value_share_pct"] < 90


def test_reverse_dcf_none_when_fcf_not_positive():
    assert reverse_dcf_implied_growth(None, 1000) is None
    assert reverse_dcf_implied_growth(0, 1000) is None
    assert reverse_dcf_implied_growth(-50, 1000) is None


def test_reverse_dcf_flags_implausible_growth():
    result = reverse_dcf_implied_growth(1.0, 1_000_000.0)
    assert "note" in result
    if result["implied_growth_pct"] is not None:
        assert result["implied_growth_pct"] > IMPLAUSIBLE_GROWTH_PCT


def test_sensitivity_grid_lower_discount_needs_less_growth():
    fcf0 = 10_000.0
    target = _dcf_present_value(fcf0, growth_pct=10.0)
    grid = sensitivity_grid(fcf0, target)
    by_discount = [row[-1] for row in grid["implied_growth_pct"]]  # at the highest terminal growth
    assert by_discount == sorted(by_discount)  # 8% < 9% < 10% discount


def _company(peer_pes):
    years = [
        YearFinancials(label="FY1", revenue=100, operating_cash_flow=20, capex=-5, total_debt=10, cash_and_investments=5),
        YearFinancials(label="FY2", revenue=110, operating_cash_flow=22, capex=-5, total_debt=10, cash_and_investments=5),
    ]
    return CompanyData(
        profile=CompanyProfile(ticker="T", name="T", market_cap=400),
        years=years, holders=HoldersInfo(), valuation=ValuationInfo(trailing_pe=30),
        peer_pes=peer_pes,
    )


def test_peer_comparison_omitted_below_minimum():
    v = build_valuation(_company({"A": 20.0}))
    assert v["peer_median_pe"] is None
    assert v["peer_pes"] == {}
    assert v["peer_note"] is not None
    assert v["is_heuristic_not_sector_adjusted"] is True


def test_peer_comparison_used_at_minimum():
    peers = {f"P{i}": 20.0 + i for i in range(MIN_PEERS)}
    v = build_valuation(_company(peers))
    assert v["peer_median_pe"] is not None
    assert v["peer_note"] is None


def test_payback_note_hidden_when_reverse_dcf_applies():
    v = build_valuation(_company({}))
    assert v["reverse_dcf"]["implied_growth_pct"] is not None
    assert v["payback_years_note"] is None
