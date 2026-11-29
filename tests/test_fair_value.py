"""Fair value, entry level, price label, five-year scenarios, the beginner scorecard and the
risk monitor. Known inputs and hand-checkable outputs; no network, no LLM."""
import pytest

from agent.analysis import fair_value as fv
from agent.analysis.assessment import risk_monitor, scorecard
from agent.analysis.record import build_record
from tests.fixtures import company, snapshot


def test_fade_dcf_with_flat_growth_matches_a_gordon_perpetuity():
    # Growth at the terminal rate throughout: the whole stream is one growing perpetuity,
    # cash * (1 + g) / (r - g) = 100 * 1.03 / 0.06.
    explicit, terminal = fv.fade_dcf(100.0, 3.0, 9.0, 3.0)
    assert explicit + terminal == pytest.approx(100 * 1.03 / 0.06)


def test_growth_fades_so_a_fast_start_is_not_assumed_for_a_decade():
    from agent.analysis.valuation import _dcf_present_value

    faded = sum(fv.fade_dcf(100.0, 15.0, 9.0, 3.0))
    held_for_ten_years = _dcf_present_value(100.0, 15.0, 0.09, 0.03)
    assert sum(fv.fade_dcf(100.0, 3.0, 9.0, 3.0)) < faded < held_for_ten_years


def test_base_growth_takes_the_lower_cagr_and_clamps():
    assert fv.base_growth({"revenue_cagr_pct": 7.7, "revenue_cagr_ex_latest_year_pct": 4.2}) == (4.2, "revenue_cagr")
    assert fv.base_growth({"revenue_cagr_pct": 30.0, "revenue_cagr_ex_latest_year_pct": 25.0})[0] == 15.0
    assert fv.base_growth({"revenue_cagr_pct": -4.0})[0] == 0.0
    assert fv.base_growth({}) == (3.0, "default")


@pytest.mark.parametrize("price,label", [
    (70.0, "Within entry zone"), (90.0, "Below base value"), (110.0, "Watchlist: above base value"), (200.0, "Priced above bull case"),
])
def test_rating_bands(price, label):
    assert fv.rating(price, entry=75.0, base=100.0, bull=130.0) == label


def test_irr_recovers_a_known_rate():
    # Buy at 100, receive 10% a year then the 100 back: the yearly return is 10%.
    assert fv.irr(100.0, [10.0, 10.0, 10.0, 10.0, 110.0]) == 10.0
    assert fv.irr(100.0, [0, 0, 0, 0, 0]) is None


def test_fixture_fair_value_is_consistent():
    r = build_record(snapshot())
    f = r.valuation["fair_value"]
    assert f["method"] == "dcf" and f["starting_cash_basis"] == "owner_cash"
    assert f["bear_value"] < f["base_value"] < f["bull_value"]
    assert f["entry_price"] == round(f["base_value"] * (1 - f["margin_of_safety_pct"] / 100), 2)
    assert f["rating"] == fv.rating(f["price"], f["entry_price"], f["base_value"], f["bull_value"])
    grid = f["sensitivity"]["value_per_share"]
    assert grid[1][2] == f["base_value"]  # 9% discount x 3% terminal is the base case itself
    assert grid[0][0] > grid[2][0]  # a lower discount rate gives a higher value
    ec = f["earnings_check"]
    assert ec["value_mid"] == round(ec["eps"] * ec["pe_mid"], 2)


def test_scenarios_irr_rises_from_bear_to_bull():
    sc = build_record(snapshot()).valuation["scenarios"]
    irrs = [c["irr_pct"] for c in sc["cases"]]
    assert irrs == sorted(irrs) and sc["hurdle_rate_pct"] == 9.0
    base = sc["cases"][1]
    assert base["price_end"] == pytest.approx(base["eps_end"] * base["exit_pe"], abs=0.02)


def test_no_positive_cash_flow_means_no_fair_value_number():
    data = company()
    for y in data.years:
        y.operating_cash_flow = 1e9
        y.capex = -5e9
    f = build_record(snapshot(data)).valuation["fair_value"]
    assert "base_value" not in f and f["note"]


def test_lender_uses_justified_price_to_book():
    data = company()
    data.profile.sector, data.profile.industry = "Financial Services", "Banks - Diversified"
    for y, eq in zip(data.years, (60e9, 62e9, 64e9, 66e9)):
        y.stockholders_equity = eq
    f = build_record(snapshot(data)).valuation["fair_value"]
    assert f["method"] == "justified_pb"
    base = next(c for c in f["cases"] if c["name"] == "base")
    roe, bvps = base["roe_pct"], f["book_value_per_share"]
    assert base["value_per_share"] == pytest.approx(bvps * (roe - 3.0) / (10.0 - 3.0), abs=0.01)


def test_scorecard_and_risk_monitor_statuses():
    r = build_record(snapshot())
    card = {row["name"]: row for row in r.assessment["scorecard"]}
    assert card["Profitable"]["status"] == "pass"  # 32% operating margin against a 15% bar
    assert card["Safe balance sheet"]["status"] == "pass" and card["Safe balance sheet"]["note"]  # net cash
    assert card["Sensibly priced"]["status"] == "fail"  # fixture price is far above the bull case
    risks = {row["name"]: row for row in r.assessment["risk_monitor"]}
    assert risks["Price runs ahead of value"]["status"] == "watch"
    assert risks["Profits stop turning into cash"]["status"] == "ok"


def test_scorecard_status_thresholds():
    metrics = {"labels": ["FY1", "FY2"], "revenue_cagr_pct": 2.0, "operating_margin_pct": [4.0, 4.0],
               "fcf_conversion_pct": [90.0, 60.0], "net_debt": 10.0, "net_debt_to_ebit": 4.0, "share_count_change_pct": 1.0}
    card = {row["name"]: row["status"] for row in scorecard(metrics, {})}
    assert card == {"Growing": "mixed", "Profitable": "fail", "Cash-backed": "mixed", "Safe balance sheet": "fail",
                    "Owner-friendly": "mixed", "Sensibly priced": "n/a"}


def test_risk_monitor_texts_carry_no_figures():
    # Numbers live in fields, so the record indexes them; free text must not smuggle any in.
    import re
    for row in risk_monitor(build_record(snapshot()).metrics, {}, None):
        assert not re.search(r"\d", row["why"]) and not re.search(r"\d", row["name"])
