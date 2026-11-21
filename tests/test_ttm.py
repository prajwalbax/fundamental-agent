from agent.data.fetch import _build_ttm
from agent.data.schemas import YearFinancials


def _q(label, revenue, operating_income, total_debt=10, cash_and_investments=5):
    return YearFinancials(
        label=label, revenue=revenue, operating_income=operating_income,
        total_debt=total_debt, cash_and_investments=cash_and_investments,
    )


def test_ttm_sums_flow_fields_and_takes_latest_balance():
    quarters = [_q("Q1 2025", 100, 10), _q("Q2 2025", 110, 12),
                _q("Q3 2025", 120, 14, total_debt=50, cash_and_investments=20),
                _q("Q4 2025", 130, 16, total_debt=50, cash_and_investments=20)]
    ttm = _build_ttm(quarters)
    assert ttm is not None
    assert ttm.revenue == 100 + 110 + 120 + 130
    assert ttm.operating_income == 10 + 12 + 14 + 16
    assert ttm.total_debt == 50  # latest quarter's balance, not summed
    assert ttm.label == "TTM to Q4 2025"


def test_ttm_none_when_fewer_than_four_quarters():
    quarters = [_q("Q3 2025", 120, 14), _q("Q4 2025", 130, 16)]
    assert _build_ttm(quarters) is None


def test_ttm_none_when_a_quarter_is_missing_revenue():
    quarters = [_q("Q1 2025", None, 10), _q("Q2 2025", 110, 12),
                _q("Q3 2025", 120, 14), _q("Q4 2025", 130, 16)]
    assert _build_ttm(quarters) is None
