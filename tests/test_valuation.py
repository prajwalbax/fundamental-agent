from agent.analysis.valuation import _dcf_present_value, reverse_dcf_implied_growth, IMPLAUSIBLE_GROWTH_PCT


def test_reverse_dcf_round_trips_to_market_cap():
    fcf0 = 10_000.0
    market_cap = _dcf_present_value(fcf0, growth_pct=8.0)
    result = reverse_dcf_implied_growth(fcf0, market_cap)
    assert result is not None
    assert abs(result["implied_growth_pct"] - 8.0) < 0.5


def test_reverse_dcf_none_when_fcf_not_positive():
    assert reverse_dcf_implied_growth(None, 1000) is None
    assert reverse_dcf_implied_growth(0, 1000) is None
    assert reverse_dcf_implied_growth(-50, 1000) is None


def test_reverse_dcf_flags_implausible_growth():
    fcf0 = 1.0
    market_cap = 1_000_000.0  # absurdly high multiple relative to tiny FCF
    result = reverse_dcf_implied_growth(fcf0, market_cap)
    assert result is not None
    if result["implied_growth_pct"] is not None:
        assert result["implied_growth_pct"] > IMPLAUSIBLE_GROWTH_PCT
        assert "note" in result
    else:
        assert "note" in result
