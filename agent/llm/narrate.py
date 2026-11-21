"""Fills the per-section prompt templates with computed facts and calls the local LLM.

Uses plain string replacement (not str.format) so a business summary containing
a literal `{` or `}` can never break template filling.

Every narration call is fact-checked against the same facts dict handed to the
prompt (see agent.llm.guard / agent.llm.client.generate_checked) and the result is
collected into `last_audit` so the report builder can surface any violations.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from agent.data.schemas import CompanyData
from agent.llm.client import PLACEHOLDER_FAILED_CHECK, generate_checked

PROMPTS_DIR = Path(__file__).parent / "prompts"

last_audit: dict[str, list[str]] = {}

# Gauge drawing internals and the payback framing (superseded by the reverse DCF) are kept
# out of what the model sees, so it doesn't narrate them.
_VALUATION_KEYS_HIDDEN_FROM_LLM = ("gauge_zones", "gauge_max", "gauge_value", "payback_years_note")


def _load(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def _fill(template: str, **fields) -> str:
    out = template
    for key, value in fields.items():
        out = out.replace("{" + key + "}", str(value))
    return out


def _facts_json(payload) -> str:
    return json.dumps(payload, indent=2, default=str)


def _generate(section: str, prompt: str, facts: dict, model: Optional[str]) -> str:
    text, violations = generate_checked(prompt, facts, model)
    if violations:
        last_audit[section] = violations
    return text


def _segment_facts(data: CompanyData) -> dict:
    seg = data.segments
    if seg is None:
        return {"segments": "unavailable"}
    return {
        "segments_fiscal_year": seg.fiscal_year_label,
        "segment_revenue_share_pct": {l.name: l.pct_of_revenue_latest for l in seg.lines},
        "segments_reconcile_to_reported_revenue": seg.reconciles,
        "gross_profit_split": [
            {
                "name": s.name,
                "gross_margin_pct": s.gross_margin_pct,
                "pct_of_revenue": s.pct_of_revenue,
                "pct_of_gross_profit": s.pct_of_gross_profit,
            }
            for s in seg.gross_split
        ] or "not reported",
    }


def _valuation_facts(valuation: dict) -> dict:
    facts = {k: v for k, v in valuation.items() if k not in _VALUATION_KEYS_HIDDEN_FROM_LLM}
    if valuation.get("payback_years_note"):  # only present when no reverse DCF applies
        facts["payback_years_note"] = valuation["payback_years_note"]
    return facts


def narrate_business(data: CompanyData, model: Optional[str] = None) -> str:
    p = data.profile
    facts = {"sector": p.sector, "industry": p.industry, **_segment_facts(data)}
    prompt = _fill(
        _load("business.md"),
        name=p.name, ticker=p.ticker,
        sector=p.sector or "unknown", industry=p.industry or "unknown",
        summary=p.summary or "No business summary available from the data source.",
        segments_json=_facts_json(_segment_facts(data)),
    )
    return _generate("business", prompt, facts, model)


def narrate_moat(data: CompanyData, metrics: dict, model: Optional[str] = None) -> str:
    p = data.profile
    moat_facts = {
        "revenue_cagr_pct": metrics["revenue_cagr_pct"],
        "revenue_cagr_ex_latest_year_pct": metrics["revenue_cagr_ex_latest_year_pct"],
        "revenue_growth_pct_by_year": dict(zip(metrics["labels"], metrics["revenue_growth_pct"])),
        "growth_concentrated_in_latest_year": metrics["growth_concentrated_in_latest_year"],
        "gross_margin_pct_by_year": dict(zip(metrics["labels"], metrics["gross_margin_pct"])),
        "operating_margin_pct_by_year": dict(zip(metrics["labels"], metrics["operating_margin_pct"])),
        "sbc_pct_of_operating_income_by_year": dict(zip(metrics["labels"], metrics["sbc_pct_of_operating_income_series"])),
        **_segment_facts(data),
    }
    prompt = _fill(
        _load("moat.md"),
        name=p.name, ticker=p.ticker, sector=p.sector or "unknown", industry=p.industry or "unknown",
        summary=p.summary or "No business summary available.",
        facts_json=_facts_json(moat_facts),
    )
    return _generate("moat", prompt, moat_facts, model)


def narrate_flags(data: CompanyData, flags: list[dict], model: Optional[str] = None) -> str:
    p = data.profile
    facts = {"flags": flags}
    prompt = _fill(_load("flags_narrative.md"), name=p.name, ticker=p.ticker, facts_json=_facts_json(flags))
    return _generate("flags", prompt, facts, model)


def narrate_valuation(data: CompanyData, valuation: dict, model: Optional[str] = None) -> str:
    p = data.profile
    facts = _valuation_facts(valuation)
    prompt = _fill(_load("valuation_narrative.md"), name=p.name, ticker=p.ticker, facts_json=_facts_json(facts))
    return _generate("valuation", prompt, facts, model)


def narrate_verdict(
    data: CompanyData,
    metrics: dict,
    flags: list[dict],
    valuation: dict,
    moat_narrative: str,
    flags_narrative: str,
    model: Optional[str] = None,
) -> str:
    p = data.profile
    all_facts = {
        "metrics": {k: v for k, v in metrics.items() if k != "piotroski"},
        "piotroski": metrics.get("piotroski"),
        "flags": flags,
        "valuation": _valuation_facts(valuation),
        **_segment_facts(data),
    }

    def prior(text: str) -> str:
        return "(Not available: that stage's narration was withheld after failing the fact-check.)" \
            if text == PLACEHOLDER_FAILED_CHECK else text

    prompt = _fill(
        _load("verdict.md"),
        name=p.name, ticker=p.ticker,
        facts_json=_facts_json(all_facts),
        moat_narrative=prior(moat_narrative),
        flags_narrative=prior(flags_narrative),
    )
    return _generate("verdict", prompt, all_facts, model)
