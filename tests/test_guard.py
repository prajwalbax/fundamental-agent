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


def test_allows_qualitative_description_with_no_numbers():
    text = "Apple sells hardware like the iPhone and Mac, plus recurring services such as the App Store and Apple Music."
    violations = guard.check(text, {"sector": "Technology"})
    assert violations == []
