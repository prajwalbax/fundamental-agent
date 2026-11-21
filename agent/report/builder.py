from __future__ import annotations

from datetime import datetime, timezone

from agent.analysis.flags import build_flags
from agent.analysis.metrics import build_metrics
from agent.analysis.valuation import build_valuation
from agent.config import settings
from agent.data.fetch import fetch_company
from agent.llm import narrate
from agent.llm.client import pulled_models


def _pick_models(model: str | None, interpretive_model: str | None) -> tuple[str, str]:
    """(base model, model for the moat/verdict stages). The interpretive model falls back to
    the base model when it isn't pulled, so a missing larger model degrades quality, not the run."""
    base = model or settings.ollama_model
    interpretive = interpretive_model or settings.ollama_interpretive_model or base
    if interpretive != base and interpretive not in pulled_models():
        interpretive = base
    return base, interpretive


def build_report(ticker: str, model: str | None = None, use_llm: bool = True,
                 interpretive_model: str | None = None) -> dict:
    data = fetch_company(ticker)
    metrics = build_metrics(data)
    flags = build_flags(data, metrics)
    valuation = build_valuation(data)

    narration_audit: dict = {}
    if use_llm:
        base_model, interp_model = _pick_models(model, interpretive_model)
        model_name = base_model if interp_model == base_model else f"{base_model} (business, moat & verdict: {interp_model})"
        narrate.last_audit.clear()
        # Sequential, not parallel: the verdict stage is handed the moat and flags
        # narratives it must stay consistent with, so it needs them already written.
        moat_narrative = narrate.narrate_moat(data, metrics, interp_model)
        flags_narrative = narrate.narrate_flags(data, flags, base_model)
        narratives = {
            "business": narrate.narrate_business(data, interp_model),
            "moat": moat_narrative,
            "flags": flags_narrative,
            "valuation": narrate.narrate_valuation(data, valuation, base_model),
            "verdict": narrate.narrate_verdict(
                data, metrics, flags, valuation, moat_narrative, flags_narrative, interp_model
            ),
        }
        narration_audit = dict(narrate.last_audit)
    else:
        narratives = {k: "(LLM narration skipped — raw facts only.)" for k in
                       ("business", "moat", "flags", "valuation", "verdict")}
        model_name = "none (LLM narration skipped)"

    return {
        "profile": data.profile,
        "metrics": metrics,
        "flags": flags,
        "valuation": valuation,
        "segments": data.segments,
        "data_sources": "Yahoo Finance via yfinance" + (" and the company's latest 10-K on SEC EDGAR" if data.filing else ""),
        "narratives": narratives,
        "narration_audit": narration_audit,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "model_name": model_name,
    }
