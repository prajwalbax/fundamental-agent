from agent.llm import guard


def test_catches_projected_label_on_actual_period():
    text = "FY2026 revenue was projected to be $478.8 billion, a record for the company."
    violations = guard.check(text, {"revenue": 478.8})
    assert any("projected" in v for v in violations)


def test_allows_projected_language_about_the_future():
    text = "Analysts have projected that next year's revenue could grow further, though that is not in the given facts."
    violations = guard.check(text, {"revenue": 478.8})
    # No actual-period label (FYxxxx / TTM) near "projected" here, so this should not trigger.
    assert not any("projected" in v for v in violations)


def test_catches_perfect_claim_on_incomplete_piotroski():
    facts = {"piotroski": {"score": 8, "evaluable": 8, "not_evaluable": 1}}
    text = "The company achieved a perfect Piotroski score this year."
    violations = guard.check(text, facts)
    assert any("perfect" in v.lower() for v in violations)


def test_allows_perfect_claim_when_truly_complete():
    facts = {"piotroski": {"score": 9, "evaluable": 9, "not_evaluable": 0}}
    text = "The company achieved a perfect Piotroski score this year."
    violations = guard.check(text, facts)
    assert not any("perfect" in v.lower() for v in violations)


def test_catches_investment_advice_language():
    text = "Given these numbers, this is a strong buy with a price target of $300."
    violations = guard.check(text, {"x": 1})
    assert any("advice" in v.lower() for v in violations)


def test_catches_ungrounded_number():
    text = "The company reported revenue growth of 973% this year, which is remarkable."
    violations = guard.check(text, {"revenue_growth_pct": 15.1})
    assert any("973" in v for v in violations)


def test_allows_number_that_matches_a_fact_closely():
    text = "Revenue grew 15.1% this year, a strong result."
    violations = guard.check(text, {"revenue_growth_pct": 15.1})
    assert not any("15.1" in v for v in violations)


def test_catches_refusal_on_qualitative_prompt():
    text = (
        "The provided text does not include any specific revenue figures. "
        "I cannot explain how the company makes money without actual numbers."
    )
    violations = guard.check(text, {"sector": "Technology"})
    assert any("refuses to answer" in v for v in violations)


def test_catches_payback_framing_when_reverse_dcf_is_available():
    text = "Today's price assumes it takes decades to earn back your purchase price."
    assert any("payback" in v for v in guard.check(text, {"reverse_dcf": {"implied_growth_pct": 15.3}}))


def test_allows_payback_framing_when_it_is_the_given_fact():
    text = "Today's price assumes it takes decades to earn back your purchase price."
    facts = {"payback_years_note": "At a trailing P/E of 38.1, ..."}
    assert not any("payback" in v for v in guard.check(text, facts))


def test_catches_direction_word_contradicting_its_numbers():
    text = "Stock-based compensation is rising as a share of operating income, from 9.5% in FY2023 to 8.7% in FY2026."
    assert any("contradicts" in v for v in guard.check(text, {"sbc": [9.5, 8.7]}))
    text_ok = "Stock-based compensation fell as a share of operating income, from 9.5% in FY2023 to 8.7% in FY2026."
    assert not any("contradicts" in v for v in guard.check(text_ok, {"sbc": [9.5, 8.7]}))


def test_catches_single_year_growth_called_a_cagr():
    facts = {"revenue_cagr_pct": 7.7, "revenue_cagr_ex_latest_year_pct": 4.2, "growth": [2.0, 6.4, 15.1]}
    assert any("CAGR" in v for v in guard.check("Revenue grew at a CAGR of 15.1% in FY2026.", facts))
    assert not any("CAGR" in v for v in guard.check("Revenue grew at a CAGR of 7.7% over the period.", facts))


def test_catches_leaked_field_names():
    text = "The multi-year growth rate is 4.2% (revenue_cagr_ex_latest_year_pct)."
    assert any("field names" in v for v in guard.check(text, {"revenue_cagr_ex_latest_year_pct": 4.2}))


def test_catches_segments_claimed_missing_when_given():
    facts = {"segment_revenue_share_pct": {"iPhone": 53.1}}
    assert any("segment mix" in v for v in guard.check("The segment revenue mix is not available.", facts))
    assert not any("segment mix" in v for v in guard.check("The segment revenue mix is not available.", {"segments": "unavailable"}))


def test_allows_qualitative_description_with_no_numbers():
    text = "Apple sells hardware like the iPhone and Mac, plus recurring services such as the App Store and Apple Music."
    violations = guard.check(text, {"sector": "Technology"})
    assert violations == []


def test_growth_as_a_noun_is_not_a_direction_claim():
    text = "Free cash flow growth stalled, which fell from $74.1B in FY2024 to $67.0B in FY2025."
    assert not any("direction word" in v for v in guard.check(text, {"x": [74.1, 67.0]}))


def test_nearest_direction_word_governs_the_range():
    text = ("Revenue growth in FY2025 slowed, and a sharp contraction in operating margins "
            "from 17.0% to 5.1% followed.")
    assert not any("direction word" in v for v in guard.check(text, {"x": [17.0, 5.1]}))


def test_verb_grew_still_catches_a_contradiction():
    text = "Operating margin grew from 17.0% to 5.1% over the period."
    assert any("direction word" in v for v in guard.check(text, {"x": [17.0, 5.1]}))


def test_year_range_hyphen_is_not_a_negative_number():
    violations = guard.check("Margins held steady across FY2024-2025.", {"x": 1})
    assert not any("-2025" in v for v in violations)


def test_real_negative_number_keeps_its_sign():
    assert guard.check("FY2025 growth was -2.9%.", {"g": -2.9}) == []
    assert any("2.9" in v for v in guard.check("FY2025 growth was -2.9%.", {"g": 2.9}) if "-2.9" in v)
