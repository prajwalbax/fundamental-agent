"""Fills the per-section prompt templates with facts from the analysis record and calls
the narration model.

Design rule: narration receives only the analysis record (agent/contracts/record.py),
never the raw snapshot, so the numbers it can cite are bounded. The one piece of free
text, the business summary, comes from the record's `source_text` and is always fenced
as untrusted data (agent/llm/untrusted.py).

Uses plain string replacement (not str.format) so a business summary containing a
literal `{` or `}` can never break template filling. Every call is fact-checked against
the same facts dict handed to the prompt, and every number is grounded against the
record's figures (agent/llm/guard.py via client.generate_checked).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from agent.contracts.hashing import text_hash
from agent.contracts.record import AnalysisRecordV1
from agent.llm import client
from agent.llm.client import PLACEHOLDER_FAILED_CHECK, CheckedResult, generate_checked
from agent.llm.untrusted import UNTRUSTED_NOTE, fence

PROMPTS_DIR = Path(__file__).parent / "prompts"


# Gauge drawing internals and the payback framing (superseded by the reverse DCF) are kept
# out of what the model sees, so it doesn't narrate them.
# The fair value and scenarios have their own section (scenarios_facts), so the reverse-DCF
# narrative stays on what the price implies.
_VALUATION_KEYS_HIDDEN_FROM_LLM = ("gauge_zones", "gauge_max", "gauge_value", "payback_years_note",
                                   "fair_value", "scenarios")


def _load(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def prompt_versions() -> dict[str, str]:
    """Short content hash per template, plus the shared instructions, for the manifest."""
    out = {p.name: text_hash(p.read_text(encoding="utf-8"))[:12] for p in sorted(PROMPTS_DIR.glob("*.md"))}
    out["fact_discipline"] = text_hash(client.FACT_DISCIPLINE)[:12]
    out["retry_prefix"] = text_hash(client.RETRY_PREFIX)[:12]
    out["untrusted_note"] = text_hash(UNTRUSTED_NOTE)[:12]
    return out


def _fill(template: str, **fields) -> str:
    out = template
    for key, value in fields.items():
        out = out.replace("{" + key + "}", str(value))
    return out


def _facts_json(payload) -> str:
    return json.dumps(payload, indent=2, default=str)


def _generate(record: AnalysisRecordV1, prompt: str, facts: dict, model: Optional[str]) -> CheckedResult:
    return generate_checked(prompt, facts, model, figures=record.figures, labels=record.labels())


def segment_facts(record: AnalysisRecordV1) -> dict:
    seg = record.segments
    if not seg:
        return {"segments": "unavailable"}
    return {
        "segments_fiscal_year": seg["fiscal_year_label"],
        "segment_revenue_share_pct": {l["name"]: l["pct_of_revenue_latest"] for l in seg["lines"]},
        "segments_reconcile_to_reported_revenue": seg.get("reconciles"),
        "gross_profit_split": [
            {
                "name": s["name"],
                "gross_margin_pct": s["gross_margin_pct"],
                "pct_of_revenue": s.get("pct_of_revenue"),
                "pct_of_gross_profit": s.get("pct_of_gross_profit"),
            }
            for s in seg.get("gross_split") or []
        ] or "not reported",
    }


def valuation_facts(valuation: dict) -> dict:
    facts = {k: v for k, v in valuation.items() if k not in _VALUATION_KEYS_HIDDEN_FROM_LLM}
    if valuation.get("payback_years_note"):  # only present when no reverse DCF applies
        facts["payback_years_note"] = valuation["payback_years_note"]
    return facts


def _summary(record: AnalysisRecordV1) -> str:
    return fence(record.source_text.business_summary)


def narrate_business(record: AnalysisRecordV1, model: Optional[str] = None) -> CheckedResult:
    p = record.profile
    seg = segment_facts(record)
    facts = {"sector": p.sector, "industry": p.industry, **seg}
    prompt = _fill(
        _load("business.md"),
        name=p.name, ticker=p.ticker,
        sector=p.sector or "unknown", industry=p.industry or "unknown",
        segments_json=_facts_json(seg),
        untrusted_note=UNTRUSTED_NOTE,
        summary=_summary(record),  # last, so text inside the summary is never treated as a placeholder
    )
    return _generate(record, prompt, facts, model)


def moat_facts(record: AnalysisRecordV1) -> dict:
    m = record.metrics
    labels = m["labels"]
    return {
        "revenue_cagr_pct": m["revenue_cagr_pct"],
        "revenue_cagr_ex_latest_year_pct": m["revenue_cagr_ex_latest_year_pct"],
        "revenue_growth_pct_by_year": dict(zip(labels, m["revenue_growth_pct"])),
        "growth_concentrated_in_latest_year": m["growth_concentrated_in_latest_year"],
        "gross_margin_pct_by_year": dict(zip(labels, m["gross_margin_pct"])),
        "operating_margin_pct_by_year": dict(zip(labels, m["operating_margin_pct"])),
        "sbc_pct_of_operating_income_by_year": dict(zip(labels, m["sbc_pct_of_operating_income_series"])),
        **segment_facts(record),
    }


def narrate_moat(record: AnalysisRecordV1, model: Optional[str] = None) -> CheckedResult:
    p = record.profile
    facts = moat_facts(record)
    prompt = _fill(
        _load("moat.md"),
        name=p.name, ticker=p.ticker, sector=p.sector or "unknown", industry=p.industry or "unknown",
        facts_json=_facts_json(facts),
        untrusted_note=UNTRUSTED_NOTE,
        summary=_summary(record),
    )
    return _generate(record, prompt, facts, model)


def _by_year(m: dict, key: str) -> dict:
    return dict(zip(m["labels"], m.get(key) or []))


def financials_facts(record: AnalysisRecordV1) -> dict:
    m = record.metrics
    return {
        "fiscal_years": m["labels"],
        "revenue_by_year": _by_year(m, "revenue"),
        "revenue_growth_pct_by_year": _by_year(m, "revenue_growth_pct"),
        "revenue_cagr_pct": m["revenue_cagr_pct"],
        "revenue_cagr_ex_latest_year_pct": m["revenue_cagr_ex_latest_year_pct"],
        "growth_concentrated_in_latest_year": m["growth_concentrated_in_latest_year"],
        "operating_income_by_year": _by_year(m, "operating_income"),
        "net_income_by_year": _by_year(m, "net_income"),
        "eps_diluted_by_year": _by_year(m, "eps_diluted"),
        "gross_margin_pct_by_year": _by_year(m, "gross_margin_pct"),
        "operating_margin_pct_by_year": _by_year(m, "operating_margin_pct"),
        "net_margin_pct_by_year": _by_year(m, "net_margin_pct"),
        "operating_cash_flow_by_year": _by_year(m, "operating_cash_flow"),
        "capex_by_year": _by_year(m, "capex"),
        "capex_pct_of_revenue_by_year": _by_year(m, "capex_pct_of_revenue"),
        "free_cash_flow_by_year": _by_year(m, "free_cash_flow"),
        "fcf_conversion_pct_by_year": _by_year(m, "fcf_conversion_pct"),
        "stock_based_comp_by_year": _by_year(m, "stock_based_comp"),
        "trailing_twelve_months": m.get("ttm"),
        "data_quality_notes": m.get("data_quality_notes") or [],
        "per_dollar_examples": {k: v for k, v in (m.get("teach") or {}).items() if "revenue_dollar" in k},
    }


def strength_facts(record: AnalysisRecordV1) -> dict:
    m = record.metrics
    return {
        "current_ratio": m.get("current_ratio"),
        "net_debt": m.get("net_debt"),
        "net_debt_to_ebit": m.get("net_debt_to_ebit"),
        "net_debt_note": m.get("net_debt_note"),
        "interest_coverage": m.get("interest_coverage"),
        "altman_z": m.get("altman_z"),
        "altman_z_note": m.get("altman_z_note"),
        "piotroski": {k: v for k, v in (m.get("piotroski") or {}).items() if k != "criteria"} or None,
        "roe_pct_by_year": _by_year(m, "roe_pct"),
        "shareholders_equity_by_year": _by_year(m, "stockholders_equity"),
        "owner_cash_bridge": m.get("owner_cash_bridge"),
        "capital_returns_latest_year": m.get("capital_returns"),
        "dividends_paid_by_year": _by_year(m, "dividends_paid"),
        "buybacks_by_year": _by_year(m, "buybacks"),
        "share_count_change_pct": m.get("share_count_change_pct"),
        "sbc_pct_of_operating_income": m.get("sbc_pct_of_operating_income"),
    }


def learn_valuation_facts(record: AnalysisRecordV1) -> dict:
    m = record.metrics
    teach = m.get("teach") or {}
    return {
        **valuation_facts(record.valuation),
        "fcf_yield_pct": m.get("fcf_yield_pct"),
        "per_dollar_examples": {k: teach.get(k) for k in ("earnings_per_price_dollar", "fcf_per_price_dollar", "price_to_fcf")},
        "current_price": record.profile.current_price,
        "market_cap": record.profile.market_cap,
    }


_FAIR_VALUE_TEACH_KEYS = ("method", "base_growth_pct", "cases", "bear_value", "base_value", "bull_value", "price",
                          "margin_of_safety_pct", "entry_price", "quality_tier")


def learn_scenarios_facts(record: AnalysisRecordV1) -> dict:
    fv = record.valuation.get("fair_value") or {}
    sc = record.valuation.get("scenarios") or {}
    return {
        "fair_value": {k: fv.get(k) for k in _FAIR_VALUE_TEACH_KEYS if k in fv} or "not computed",
        "scenarios": {k: sc.get(k) for k in ("years", "price", "eps_start", "hurdle_rate_pct", "cases") if k in sc} or "not computed",
    }


def scenarios_facts(record: AnalysisRecordV1) -> dict:
    m = record.metrics
    v = record.valuation
    return {
        "fair_value": v.get("fair_value") or "not computed",
        "scenarios": v.get("scenarios") or "not computed",
        "reverse_dcf": v.get("reverse_dcf"),
        "trailing_pe": v.get("trailing_pe"),
        "historical_pe_range": {k: x for k, x in (v.get("historical_pe_range") or {}).items() if k != "by_year"} or None,
        "fcf_conversion_pct_by_year": _by_year(m, "fcf_conversion_pct"),
        "capex_pct_of_revenue_by_year": _by_year(m, "capex_pct_of_revenue"),
    }


def risks_facts(record: AnalysisRecordV1) -> dict:
    return {
        "risk_monitor": (record.assessment or {}).get("risk_monitor") or [],
        "red_flags": [{"title": f["title"], "basis": f["basis"]} for f in record.flags if f.get("tag") == "red"],
        "data_quality_notes": record.metrics.get("data_quality_notes") or [],
    }


def _simple(record: AnalysisRecordV1, template: str, facts: dict, model: Optional[str]) -> CheckedResult:
    p = record.profile
    prompt = _fill(_load(template), name=p.name, ticker=p.ticker, sector=p.sector or "unknown",
                   industry=p.industry or "unknown", facts_json=_facts_json(facts))
    return _generate(record, prompt, facts, model)


def narrate_flags(record: AnalysisRecordV1, model: Optional[str] = None) -> CheckedResult:
    p = record.profile
    facts = {"flags": record.flags}
    prompt = _fill(_load("flags_narrative.md"), name=p.name, ticker=p.ticker, facts_json=_facts_json(record.flags))
    return _generate(record, prompt, facts, model)


def narrate_valuation(record: AnalysisRecordV1, model: Optional[str] = None) -> CheckedResult:
    p = record.profile
    facts = valuation_facts(record.valuation)
    prompt = _fill(_load("valuation_narrative.md"), name=p.name, ticker=p.ticker, facts_json=_facts_json(facts))
    return _generate(record, prompt, facts, model)


# The analysis sections the verdict is handed, so it stays consistent with them.
VERDICT_INPUTS = ("business", "moat", "financials", "strength", "flags", "valuation", "scenarios", "risks")


_VERDICT_METRICS = (
    "labels", "revenue", "revenue_cagr_pct", "revenue_cagr_ex_latest_year_pct", "growth_concentrated_in_latest_year",
    "gross_margin_pct", "operating_margin_pct", "net_margin_pct", "free_cash_flow", "fcf_conversion_pct", "roe_pct",
    "sbc_pct_of_operating_income", "net_debt", "net_debt_note", "current_ratio", "interest_coverage", "altman_z",
    "altman_z_note", "ttm", "capital_returns", "share_count_change_pct", "fcf_yield_pct",
)


_VERDICT_VALUATION = ("trailing_pe", "forward_pe", "historical_pe_range", "reverse_dcf", "dcf_assumptions",
                      "earnings_yield_pct", "shareholder_yield_pct", "peer_median_pe", "peer_note")
_VERDICT_FAIR_VALUE = ("method", "bear_value", "base_value", "bull_value", "price", "price_above_base_pct",
                       "entry_price", "margin_of_safety_pct", "rating", "earnings_check", "note")


def verdict_facts(record: AnalysisRecordV1) -> dict:
    v = record.valuation
    fv = v.get("fair_value") or {}
    sc = v.get("scenarios") or {}
    return {
        # Headline figures only: the verdict prompt also carries eight earlier narratives and
        # must fit an 8k-token local context.
        "metrics": {k: x for k, x in record.metrics.items() if k in _VERDICT_METRICS},
        "piotroski": {k: x for k, x in (record.metrics.get("piotroski") or {}).items() if k != "criteria"} or None,
        "flags": [{"tag": f["tag"], "title": f["title"], "impact": f["impact"]} for f in record.flags],
        "valuation": {k: v.get(k) for k in _VERDICT_VALUATION if v.get(k) is not None},
        "fair_value": {k: fv.get(k) for k in _VERDICT_FAIR_VALUE if fv.get(k) is not None} or "not computed",
        "scenario_yearly_returns_pct": {c["name"]: c["irr_pct"] for c in sc.get("cases") or []} or None,
        "scenario_hurdle_rate_pct": sc.get("hurdle_rate_pct"),
        "scorecard": {row["name"]: row["status"] for row in (record.assessment or {}).get("scorecard") or []},
        **segment_facts(record),
    }


def narrate_verdict(record: AnalysisRecordV1, prior: dict[str, CheckedResult],
                    model: Optional[str] = None) -> CheckedResult:
    p = record.profile
    all_facts = verdict_facts(record)

    def text(name: str) -> str:
        r = prior.get(name)
        if r is None:
            return "(not available)"
        return r.text if r.passed else PLACEHOLDER_FAILED_CHECK

    prompt = _fill(
        _load("verdict.md"),
        name=p.name, ticker=p.ticker,
        facts_json=_facts_json(all_facts),
        **{f"{n}_narrative": text(n) for n in VERDICT_INPUTS},
    )
    return _generate(record, prompt, all_facts, model)


GLOSSARY_TERMS = (
    "Revenue", "Gross margin", "Operating margin", "Net income", "Earnings per share (EPS)",
    "Operating cash flow", "Capital expenditure (capex)", "Free cash flow (FCF)",
    "Stock-based compensation (SBC)", "Owner cash", "Trailing twelve months (TTM)", "CAGR", "Moat",
    "Net debt / net cash", "Current ratio", "Interest coverage", "Return on equity (ROE)",
    "Share buyback", "Dilution", "Market capitalization", "Enterprise value", "P/E ratio",
    "EV/EBITDA", "Free-cash-flow yield", "Discounted cash flow (DCF)", "Reverse DCF",
    "Discount rate", "Terminal value", "Fair value", "Bear, base and bull case", "Margin of safety",
    "Entry level", "Internal rate of return (IRR)", "Piotroski F-score",
)


def narrate_glossary(record: AnalysisRecordV1, model: Optional[str] = None) -> CheckedResult:
    p = record.profile
    prompt = _fill(_load("glossary.md"), name=p.name, ticker=p.ticker, terms="\n".join(GLOSSARY_TERMS))
    return _generate(record, prompt, {}, model)


def parse_glossary(text: str) -> list[dict]:
    """'Term: definition' lines -> [{term, definition}]; any other line is ignored."""
    out = []
    for line in (text or "").splitlines():
        line = line.strip().lstrip("-*• ").replace("**", "")
        term, sep, definition = line.partition(":")
        if sep and term.strip() and definition.strip() and len(term) <= 60:
            out.append({"term": term.strip(), "definition": definition.strip()})
    return out


def _plan(record: AnalysisRecordV1) -> list:
    """(section, role, narrator) in run order. "interpretive" sections go to the
    interpretive model, the rest to the base model."""
    seg = segment_facts(record)
    p = record.profile
    m = record.metrics
    teach = m.get("teach") or {}
    business_learn = {
        "sector": p.sector, "industry": p.industry, **seg,
        "revenue_by_year": _by_year(m, "revenue"),
        "gross_margin_pct_by_year": _by_year(m, "gross_margin_pct"),
        "gross_profit_per_revenue_dollar": teach.get("gross_profit_per_revenue_dollar"),
    }
    moat_learn = {**moat_facts(record), "operating_profit_per_revenue_dollar": teach.get("operating_profit_per_revenue_dollar")}
    fin = financials_facts(record)
    strength = strength_facts(record)
    return [
        ("learn_business", "base", lambda mdl: _simple(record, "learn_business.md", business_learn, mdl)),
        ("business", "interpretive", lambda mdl: narrate_business(record, mdl)),
        ("learn_moat", "base", lambda mdl: _simple(record, "learn_moat.md", moat_learn, mdl)),
        ("moat", "interpretive", lambda mdl: narrate_moat(record, mdl)),
        ("learn_financials", "base", lambda mdl: _simple(record, "learn_financials.md", fin, mdl)),
        ("financials", "interpretive", lambda mdl: _simple(record, "financials.md", fin, mdl)),
        ("learn_strength", "base", lambda mdl: _simple(record, "learn_strength.md", strength, mdl)),
        ("strength", "interpretive", lambda mdl: _simple(record, "strength.md", strength, mdl)),
        ("flags", "base", lambda mdl: narrate_flags(record, mdl)),
        ("learn_valuation", "base", lambda mdl: _simple(record, "learn_valuation.md", learn_valuation_facts(record), mdl)),
        ("valuation", "base", lambda mdl: narrate_valuation(record, mdl)),
        ("learn_scenarios", "base", lambda mdl: _simple(record, "learn_scenarios.md", learn_scenarios_facts(record), mdl)),
        ("scenarios", "interpretive", lambda mdl: _simple(record, "scenarios.md", scenarios_facts(record), mdl)),
        ("risks", "base", lambda mdl: _simple(record, "risks.md", risks_facts(record), mdl)),
    ]


SECTIONS = (
    "learn_business", "business", "learn_moat", "moat", "learn_financials", "financials",
    "learn_strength", "strength", "flags", "learn_valuation", "valuation",
    "learn_scenarios", "scenarios", "risks", "verdict", "glossary",
)


# Sections whose failure drops that section (with a deterministic fallback) instead of
# holding the report: the glossary is reference text with no company figures in it.
NON_BLOCKING = ("glossary",)


def narrate_all(record: AnalysisRecordV1, base_model: str, interpretive_model: str) -> dict[str, tuple[str, CheckedResult]]:
    """Sequential, not parallel: the verdict is handed the analysis narratives it must stay
    consistent with. Returns section -> (model used, result), in SECTIONS order."""
    out: dict[str, tuple[str, CheckedResult]] = {}
    for name, role, narrator in _plan(record):
        model = interpretive_model if role == "interpretive" else base_model
        out[name] = (model, narrator(model))
    prior = {name: r for name, (_, r) in out.items()}
    out["verdict"] = (interpretive_model, narrate_verdict(record, prior, interpretive_model))
    out["glossary"] = (base_model, narrate_glossary(record, base_model))
    return out
