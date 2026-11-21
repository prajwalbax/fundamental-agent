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

from agent.data.schemas import CompanyData
from agent.llm.client import generate_checked

PROMPTS_DIR = Path(__file__).parent / "prompts"

last_audit: dict[str, list[str]] = {}


def _load(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def _fill(template: str, **fields) -> str:
    out = template
    for key, value in fields.items():
        out = out.replace("{" + key + "}", str(value))
    return out


def _facts_json(payload: dict) -> str:
    return json.dumps(payload, indent=2, default=str)


def _generate(section: str, prompt: str, facts: dict) -> str:
    text, violations = generate_checked(prompt, facts)
    if violations:
        last_audit[section] = violations
    return text


def narrate_business(data: CompanyData) -> str:
    p = data.profile
    facts = {"sector": p.sector, "industry": p.industry}
    prompt = _fill(
        _load("business.md"),
        name=p.name, ticker=p.ticker,
        sector=p.sector or "unknown", industry=p.industry or "unknown",
        summary=p.summary or "No business summary available from the data source.",
    )
    return _generate("business", prompt, facts)


def narrate_moat(data: CompanyData, metrics: dict) -> str:
    p = data.profile
    moat_facts = {
        "revenue_cagr_pct": metrics["revenue_cagr_pct"],
        "revenue_cagr_ex_latest_year_pct": metrics["revenue_cagr_ex_latest_year_pct"],
        "revenue_growth_pct_by_year": dict(zip(metrics["labels"], metrics["revenue_growth_pct"])),
        "growth_concentrated_in_latest_year": metrics["growth_concentrated_in_latest_year"],
        "gross_margin_pct_by_year": dict(zip(metrics["labels"], metrics["gross_margin_pct"])),
        "operating_margin_pct_by_year": dict(zip(metrics["labels"], metrics["operating_margin_pct"])),
        "segments": data.segments.model_dump() if data.segments else "unavailable",
    }
    prompt = _fill(
        _load("moat.md"),
        name=p.name, ticker=p.ticker, sector=p.sector or "unknown", industry=p.industry or "unknown",
        summary=p.summary or "No business summary available.",
        facts_json=_facts_json(moat_facts),
    )
    return _generate("moat", prompt, moat_facts)


def narrate_flags(data: CompanyData, flags: list[dict]) -> str:
    p = data.profile
    facts = {"flags": flags}
    prompt = _fill(_load("flags_narrative.md"), name=p.name, ticker=p.ticker, facts_json=_facts_json(flags))
    return _generate("flags", prompt, facts)


def narrate_valuation(data: CompanyData, valuation: dict) -> str:
    p = data.profile
    prompt = _fill(_load("valuation_narrative.md"), name=p.name, ticker=p.ticker, facts_json=_facts_json(valuation))
    return _generate("valuation", prompt, valuation)


def narrate_verdict(
    data: CompanyData,
    metrics: dict,
    flags: list[dict],
    valuation: dict,
    moat_narrative: str,
    flags_narrative: str,
) -> str:
    p = data.profile
    all_facts = {
        "metrics": {k: v for k, v in metrics.items() if k != "piotroski"},
        "piotroski": metrics.get("piotroski"),
        "flags": flags,
        "valuation": valuation,
    }
    prompt = _fill(
        _load("verdict.md"),
        name=p.name, ticker=p.ticker,
        facts_json=_facts_json(all_facts),
        moat_narrative=moat_narrative,
        flags_narrative=flags_narrative,
    )
    return _generate("verdict", prompt, all_facts)
