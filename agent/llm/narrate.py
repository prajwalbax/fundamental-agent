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
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Optional

from agent.config import settings
from agent.contracts.hashing import text_hash
from agent.contracts.record import AnalysisRecordV1
from agent.llm import client
from agent.llm.client import NO_OUTPUT, PLACEHOLDER_FAILED_CHECK, CheckedResult, GenerationResult, generate_checked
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
    # Compact: the provider's tokens-per-minute limit is what bounds a report's narration
    # time, and indentation was a fifth of every facts block.
    return json.dumps(payload, separators=(",", ":"), default=str)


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


# The concept boxes teach one idea each with one example, so they get the latest-year
# figures they use rather than the analysis sections' multi-year tables. Every number they
# write is still grounded against the whole record.

def _latest(m: dict, key: str):
    series = m.get(key) or []
    return series[-1] if series else None


def learn_business_facts(record: AnalysisRecordV1) -> dict:
    p, m = record.profile, record.metrics
    seg = segment_facts(record)
    return {
        "sector": p.sector, "industry": p.industry,
        "latest_fiscal_year": (m.get("labels") or [None])[-1],
        "revenue_latest": _latest(m, "revenue"),
        "gross_margin_pct_latest": _latest(m, "gross_margin_pct"),
        "gross_profit_per_revenue_dollar": (m.get("teach") or {}).get("gross_profit_per_revenue_dollar"),
        **{k: seg[k] for k in ("segments", "segments_fiscal_year", "segment_revenue_share_pct") if k in seg},
    }


def learn_moat_facts(record: AnalysisRecordV1) -> dict:
    m = record.metrics
    return {
        "operating_margin_pct_by_year": _by_year(m, "operating_margin_pct"),
        "operating_profit_per_revenue_dollar": (m.get("teach") or {}).get("operating_profit_per_revenue_dollar"),
    }


def learn_financials_facts(record: AnalysisRecordV1) -> dict:
    m = record.metrics
    return {
        "latest_fiscal_year": (m.get("labels") or [None])[-1],
        **{f"{k}_latest": _latest(m, k) for k in ("revenue", "operating_income", "net_income", "operating_cash_flow",
                                                   "capex", "free_cash_flow", "fcf_conversion_pct")},
        "per_dollar_examples": {k: v for k, v in (m.get("teach") or {}).items() if "revenue_dollar" in k},
    }


def learn_strength_facts(record: AnalysisRecordV1) -> dict:
    m = record.metrics
    return {
        "net_debt": m.get("net_debt"),
        "net_debt_note": m.get("net_debt_note"),
        "interest_coverage": m.get("interest_coverage"),
        "buybacks_latest": _latest(m, "buybacks"),
        "capital_returns_latest_year": m.get("capital_returns"),
        "share_count_change_pct": m.get("share_count_change_pct"),
        "sbc_pct_of_operating_income": m.get("sbc_pct_of_operating_income"),
    }


_LEARN_VALUATION_KEYS = ("trailing_pe", "forward_pe", "earnings_yield_pct", "reverse_dcf", "dcf_assumptions",
                         "payback_years_note")


def learn_valuation_facts(record: AnalysisRecordV1) -> dict:
    m = record.metrics
    teach = m.get("teach") or {}
    vf = valuation_facts(record.valuation)
    return {
        **{k: vf[k] for k in _LEARN_VALUATION_KEYS if k in vf},
        "fcf_yield_pct": m.get("fcf_yield_pct"),
        "per_dollar_examples": {k: teach.get(k) for k in ("earnings_per_price_dollar", "fcf_per_price_dollar", "price_to_fcf")},
        "current_price": record.profile.current_price,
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


def _simple_prompt(record: AnalysisRecordV1, template: str, facts: dict) -> str:
    p = record.profile
    return _fill(_load(template), name=p.name, ticker=p.ticker, sector=p.sector or "unknown",
                 industry=p.industry or "unknown", facts_json=_facts_json(facts))


def _simple(record: AnalysisRecordV1, template: str, facts: dict, model: Optional[str]) -> CheckedResult:
    return _generate(record, _simple_prompt(record, template, facts), facts, model)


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


# The six "Learn the concept" boxes, in report order.
CONCEPTS = ("learn_business", "learn_moat", "learn_financials", "learn_strength", "learn_valuation", "learn_scenarios")


def concept_specs(record: AnalysisRecordV1) -> list[tuple[str, str, dict]]:
    """(section, prompt, facts) for each concept box."""
    facts = {
        "learn_business": learn_business_facts(record),
        "learn_moat": learn_moat_facts(record),
        "learn_financials": learn_financials_facts(record),
        "learn_strength": learn_strength_facts(record),
        "learn_valuation": learn_valuation_facts(record),
        "learn_scenarios": learn_scenarios_facts(record),
    }
    return [(name, _simple_prompt(record, f"{name}.md", facts[name]), facts[name]) for name in CONCEPTS]


GROUP_INTRO = """You are writing {count} separate "Learn the concept" boxes for a beginner's guide to {name} ({ticker}). Each task below has its own instructions and its own facts; write each box from its own task only.

Answer every task, in the order given. Start each answer with its marker on a line of its own, exactly as written in the task header (for example [[learn_business]]), followed by that box's bullets. The marker lines are the only lines allowed outside the bullets, and every rule at the end applies to the bullets inside each box.
"""
GROUP_TASK = "\n=== Task {i} of {count}. Answer under the marker [[{section}]] ===\n{prompt}\n"
GROUP_OUTRO = "\nNow write all {count} boxes, each starting with its [[marker]] line."
_MARKER_RE = re.compile(r"^[^\w\n]*\[\[\s*([a-z_]+)\s*\]\][^\w\n]*$", re.MULTILINE)


def group_prompt(record: AnalysisRecordV1, specs: list[tuple[str, str, dict]]) -> str:
    p = record.profile
    n = len(specs)
    tasks = "".join(GROUP_TASK.format(i=i, count=n, section=name, prompt=prompt.strip())
                    for i, (name, prompt, _) in enumerate(specs, 1))
    return GROUP_INTRO.format(count=n, name=p.name, ticker=p.ticker) + tasks + GROUP_OUTRO.format(count=n)


def split_group(text: str, sections) -> dict[str, str]:
    """The grouped answer cut at its [[section]] marker lines. A section that is missing,
    empty or repeated is left out (the first copy wins) and gets written on its own."""
    wanted = set(sections)
    marks = list(_MARKER_RE.finditer(text or ""))
    out: dict[str, str] = {}
    for i, m in enumerate(marks):
        name = m.group(1)
        body = (text[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(text)]).strip()
        if name in wanted and body and name not in out:
            out[name] = body
    return out


def narrate_concepts(record: AnalysisRecordV1, model: Optional[str] = None,
                     grouped: bool = True) -> dict[str, CheckedResult]:
    """The six concept boxes. Grouped: one call writes all six (the shared instructions are
    sent once instead of six times), then each box is checked on its own exactly as if it
    had been written alone; a box that fails gets its single re-prompt with its own prompt,
    and a box missing from the answer is written on its own."""
    specs = concept_specs(record)
    if not grouped:
        return {name: _generate(record, prompt, facts, model) for name, prompt, facts in specs}
    started = time.perf_counter()
    call = client.generate(group_prompt(record, specs), model)
    call_seconds = round(time.perf_counter() - started, 2)
    if not call.ok:  # the provider answered nothing; don't spend six more calls finding that out
        return {name: CheckedResult(text="", passed=False, attempts=1, violations=[NO_OUTPUT],
                                    first_violations=[NO_OUTPUT], retries=call.transport_retries,
                                    rate_limit_wait_s=call.rate_limit_wait_s if i == 0 else 0.0,
                                    call_group="concepts")
                for i, (name, _, _) in enumerate(specs)}
    drafts = split_group(call.text, CONCEPTS)
    out: dict[str, CheckedResult] = {}
    for i, (name, prompt, facts) in enumerate(specs):
        draft = None
        if name in drafts:
            draft = GenerationResult(text=drafts[name], ok=True, eval_count=call.eval_count,
                                     eval_seconds=call.eval_seconds)
        r = generate_checked(prompt, facts, model, figures=record.figures, labels=record.labels(), first=draft)
        r.call_group = "concepts"
        if i == 0:  # the grouped call's usage, counted once
            r.prompt_tokens += call.prompt_tokens
            r.completion_tokens += call.eval_count
            r.reasoning_tokens += call.reasoning_tokens
            r.rate_limit_wait_s = round(r.rate_limit_wait_s + call.rate_limit_wait_s, 2)
            r.seconds = round(r.seconds + call_seconds, 2)
        out[name] = r
    return out


def _plan(record: AnalysisRecordV1) -> list[tuple[str, str, Callable[[str], CheckedResult]]]:
    """(section, role, narrator) for every analysis section, in report order. "interpretive"
    sections go to the interpretive model, the rest to the base model."""
    fin = financials_facts(record)
    strength = strength_facts(record)
    return [
        ("business", "interpretive", lambda mdl: narrate_business(record, mdl)),
        ("moat", "interpretive", lambda mdl: narrate_moat(record, mdl)),
        ("financials", "interpretive", lambda mdl: _simple(record, "financials.md", fin, mdl)),
        ("strength", "interpretive", lambda mdl: _simple(record, "strength.md", strength, mdl)),
        ("flags", "base", lambda mdl: narrate_flags(record, mdl)),
        ("valuation", "base", lambda mdl: narrate_valuation(record, mdl)),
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


def narrate_all(record: AnalysisRecordV1, base_model: str, interpretive_model: str,
                concurrency: Optional[int] = None,
                group_concepts: Optional[bool] = None,
                on_section: Optional[Callable[[int, int], None]] = None) -> dict[str, tuple[str, CheckedResult]]:
    """Every section, as section -> (model used, result) in SECTIONS order.

    Only the verdict depends on other sections (it is handed the eight analysis narratives
    so it stays consistent with them), so everything else runs first, up to `concurrency`
    calls at a time (NARRATION_CONCURRENCY), and the verdict last. Each section is written
    and checked exactly as it would be alone, so the order calls finish in never changes a
    result. Groq calls share one token-budget pacer (client._GroqPacer); local Ollama calls
    are still limited by OLLAMA_NUM_PARALLEL."""
    workers = max(1, concurrency or settings.narration_concurrency)
    grouped = settings.narration_group_concepts if group_concepts is None else group_concepts

    jobs: list[tuple[tuple[str, ...], str, Callable[[], dict[str, CheckedResult]]]] = [
        (CONCEPTS, base_model, lambda: narrate_concepts(record, base_model, grouped)),
    ]
    for name, role, narrator in _plan(record):
        model = interpretive_model if role == "interpretive" else base_model
        jobs.append(((name,), model, lambda n=narrator, m=model, s=name: {s: n(m)}))
    jobs.append((("glossary",), base_model, lambda: {"glossary": narrate_glossary(record, base_model)}))

    results: dict[str, tuple[str, CheckedResult]] = {}
    finished = [0]
    count_lock = threading.Lock()

    def progress(n: int) -> None:
        """Tell the caller (the web page's progress) that `n` more sections are written."""
        if on_section is None:
            return
        with count_lock:
            finished[0] += n
            done = finished[0]
        try:
            on_section(done, len(SECTIONS))
        except Exception:
            pass  # a progress display must never break narration

    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="narrate") as pool:
        futures = [(model, pool.submit(job)) for _, model, job in jobs]
        for (sections, _, _), (_, fut) in zip(jobs, futures):
            fut.add_done_callback(lambda f, n=len(sections): progress(n) if not f.exception() else None)
        for model, fut in futures:
            for name, r in fut.result().items():
                results[name] = (model, r)

    prior = {name: results[name][1] for name in VERDICT_INPUTS}
    results["verdict"] = (interpretive_model, narrate_verdict(record, prior, interpretive_model))
    progress(1)
    return {name: results[name] for name in SECTIONS}
