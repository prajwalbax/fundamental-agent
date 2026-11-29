"""Report v2: the new deterministic metrics, the guard changes they rely on, backward-compatible
snapshot hashing, and the question-per-page HTML/Markdown output. Known inputs, no network, no LLM."""
from agent.analysis.metrics import (
    capital_returns,
    fcf_conversion_pct,
    is_balance_sheet_lender,
    owner_cash,
    owner_cash_bridge,
    roe_series,
    teaching_figures,
)
from agent.analysis.record import build_record
from agent.contracts.hashing import canonical_hash
from agent.contracts.manifest import ManifestV1
from agent.data.schemas import YearFinancials
from agent.llm import guard
from agent.llm.narrate import parse_glossary
from agent.report.builder import QUESTIONS, assemble_report
from agent.report.render_html import render_html
from agent.report.render_markdown import render_markdown
from tests.fixtures import company, snapshot


def _y(**kw) -> YearFinancials:
    return YearFinancials(label=kw.pop("label", "FY2025"), **kw)


def test_owner_cash_is_fcf_minus_sbc():
    y = _y(operating_cash_flow=100.0, capex=-30.0, stock_based_comp=10.0)
    assert owner_cash(y) == 60.0
    bridge = owner_cash_bridge(y)
    assert bridge["capex"] == 30.0 and bridge["free_cash_flow"] == 70.0 and bridge["owner_cash"] == 60.0


def test_fcf_conversion_only_for_positive_net_income():
    assert fcf_conversion_pct(_y(operating_cash_flow=100.0, capex=-20.0, net_income=50.0)) == 160.0
    assert fcf_conversion_pct(_y(operating_cash_flow=100.0, capex=-20.0, net_income=-5.0)) is None


def test_roe_uses_average_equity_and_skips_negative_equity():
    years = [
        _y(label="FY1", net_income=10.0, stockholders_equity=100.0),
        _y(label="FY2", net_income=15.0, stockholders_equity=200.0),
        _y(label="FY3", net_income=5.0, stockholders_equity=-50.0),
    ]
    assert roe_series(years) == [10.0, 10.0, None]  # FY1 closing; FY2 15 / avg(100, 200)


def test_capital_returns_yields_and_payout():
    cr = capital_returns(_y(dividends=-10.0, buybacks=-30.0, net_income=50.0, operating_cash_flow=60.0, capex=-20.0), 1000.0)
    assert cr["dividend_yield_pct"] == 1.0 and cr["buyback_yield_pct"] == 3.0
    assert cr["payout_ratio_pct"] == 20.0 and cr["fcf_payout_pct"] == 100.0


def test_teaching_figures_are_per_dollar_restatements():
    t = teaching_figures(_y(revenue=200.0, gross_profit=90.0, operating_income=50.0, net_income=40.0,
                            operating_cash_flow=60.0, capex=-20.0), market_cap=800.0, pe=20.0)
    assert t["gross_profit_per_revenue_dollar"] == 0.45 and t["operating_profit_per_revenue_dollar"] == 0.25
    assert t["earnings_per_price_dollar"] == 0.05 and t["price_to_fcf"] == 20.0


def test_banks_get_no_net_debt_or_net_cash_flag():
    assert is_balance_sheet_lender("Financial Services", "Banks - Diversified")
    assert not is_balance_sheet_lender("Financial Services", "Credit Services")  # Visa-style networks
    data = company()
    data.profile.sector, data.profile.industry = "Financial Services", "Banks - Diversified"
    record = build_record(snapshot(data))
    assert record.metrics["net_debt"] is None and record.metrics["net_debt_note"]
    assert not any(f["title"] == "Net cash position" for f in record.flags)


def test_new_fields_left_unset_do_not_change_an_old_snapshot_hash():
    y = _y(revenue=1.0)
    dumped = y.model_dump(mode="json")
    assert "stockholders_equity" not in dumped and "revenue" in dumped
    y2 = _y(revenue=1.0, stockholders_equity=5.0)
    assert y2.model_dump(mode="json")["stockholders_equity"] == 5.0
    assert canonical_hash(y) != canonical_hash(y2)


def test_every_new_metric_is_registered():
    build_record(snapshot(), strict=True)  # raises UnregisteredFigureError otherwise


def test_dollar_teaching_anchor_is_exempt_but_scaled_amounts_are_not():
    record = build_record(snapshot())
    ok = guard.ground("For every $100 of sales, and every $1,000 invested, the example holds.", record.figures)
    assert ok.passed and ok.checked == 0
    bad = guard.ground("It holds $1,000 billion of cash.", record.figures)
    assert not bad.passed
    bare = guard.ground("It sold 100 units.", record.figures)
    assert bare.checked == 1


def test_negated_perfection_phrase_passes():
    facts = {"piotroski": {"score": 8, "evaluable": 8, "not_evaluable": 1}}
    assert guard._perfection_violations("This is not a perfect score.", facts) == []
    assert guard._perfection_violations("Apple earned a perfect score.", facts)


def test_parse_glossary_reads_term_lines_only():
    text = "Here are the terms:\n\n**Revenue**: Money customers pay.\n- P/E ratio: Price per $1 of profit.\nnonsense line"
    assert parse_glossary(text) == [
        {"term": "Revenue", "definition": "Money customers pay."},
        {"term": "P/E ratio", "definition": "Price per $1 of profit."},
    ]


def test_bullets_render_with_labels_and_tolerate_bold():
    from agent.report.render_html import bullets, split_bullets

    text = "- Pricing power: Margins rose.\n* **Moat verdict:** Strong.\n• no label here\n  continues the bullet"
    lead, items = split_bullets(text)
    assert lead == [] and items == [("Pricing power", "Margins rose."), ("Moat verdict", "Strong."),
                                    (None, "no label here continues the bullet")]
    html = str(bullets(text))
    assert '<ul class="pts n' in html and "<li><b>Pricing power</b> Margins rose.</li>" in html
    assert str(bullets("Plain paragraph.")) == "<p>Plain paragraph.</p>"


def test_a_line_break_ends_a_clause_for_the_direction_rule():
    # "rose" in one bullet must not govern the "from ... to ..." in the next one.
    text = "- Growth: Revenue rose strongly.\n- Margin: From 9.5% to 8.7% over the period."
    assert guard._direction_violations(text) == []
    assert guard._direction_violations("- Margin: It rose from 9.5% to 8.7%.")


def test_a_slowing_rate_is_a_downward_move():
    # JPM run: the true sentence was held because "slowing" wasn't a direction word.
    text = "Revenue grew at a 12.5% compound annual rate, with year-over-year expansion slowing from 21.3% to 7.3% recently."
    assert guard._direction_violations(text) == []
    assert guard._direction_violations("Growth accelerated from 7.3% to 21.3%.") == []
    assert guard._direction_violations("Growth slowed from 7.3% to 21.3%.")


def test_a_projection_word_only_counts_on_its_own_line():
    text = "- DCF: The ten-year forecast fades growth.\n- Record: FY2025 revenue was actual."
    assert guard._project_violations(text) == []
    assert guard._project_violations("- Record: FY2025 revenue was forecast to grow.")


def _report(narratives=None):
    record = build_record(snapshot())
    manifest = ManifestV1(run_id="TEST_run", ticker="TEST", status="ok", started_at="2026-11-20T14:00:00+00:00",
                          snapshot_fetched_at="2026-11-20T14:00:00+00:00")
    return assemble_report(record, narratives or {}, manifest)


def test_html_has_every_question_print_css_and_learn_boxes():
    html = render_html(_report({"learn_business": "Revenue is money.\n\nGross margin is what's left.",
                                "business": "It sells phones.", "glossary": "Revenue: Money customers pay."}))
    for _, _, question, _ in QUESTIONS:
        assert question.format(name="Test Corp") in html  # one page per question
    assert "@media print" in html and "@page" in html and "window.__chartsDone" in html
    assert "Learn the concept" in html and "<p>Gross margin is what&#39;s left.</p>" in html
    assert "<dt>Revenue</dt>" in html
    assert "Price vs estimated value" in html and "Is the price below its value?" in html  # verdict and worth pages
    assert 'id="ffSvg"' in html and 'id="irrSvg"' in html and "Risk monitor" in html


def test_markdown_has_questions_and_methodology():
    md = render_markdown(_report({k: "x" for k in ("business", "moat", "financials", "strength", "flags", "valuation", "verdict")}
                                 | {"scenarios": "- Where the price sits: Above the bull case."}))
    assert "## 3–4. Is it growing, and is the growth real? Do the profits arrive as real cash?" in md
    assert "## 11. So, is it worth owning at this price?" in md and "### The verdict" in md and "## Methodology" in md
    assert md.index("## 1. ") < md.index("## 10. ") < md.index("## 11. ")  # the verdict is the climax, last
    assert "| Free cash flow |" in md
    assert "## 9. What is one share actually worth?" in md and "## 10. What would change the story?" in md
    assert "- **Where the price sits:** Above the bull case." in md and "| Five-year path |" in md
