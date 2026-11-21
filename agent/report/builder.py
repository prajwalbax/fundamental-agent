from __future__ import annotations

from datetime import datetime, timezone

from agent.analysis.flags import build_flags
from agent.analysis.metrics import build_metrics
from agent.analysis.valuation import build_valuation
from agent.config import settings
from agent.data.fetch import fetch_company
from agent.llm import narrate


def build_report(ticker: str, model: str | None = None, use_llm: bool = True) -> dict:
    data = fetch_company(ticker)
    metrics = build_metrics(data)
    flags = build_flags(data, metrics)
    valuation = build_valuation(data)

    narration_audit: dict = {}
    if use_llm:
        narrate.last_audit.clear()
        # Sequential, not parallel: the verdict stage is handed the moat and flags
        # narratives it must stay consistent with, so it needs them already written.
        moat_narrative = narrate.narrate_moat(data, metrics)
        flags_narrative = narrate.narrate_flags(data, flags)
        narratives = {
            "business": narrate.narrate_business(data),
            "moat": moat_narrative,
            "flags": flags_narrative,
            "valuation": narrate.narrate_valuation(data, valuation),
            "verdict": narrate.narrate_verdict(
                data, metrics, flags, valuation, moat_narrative, flags_narrative
            ),
        }
        narration_audit = dict(narrate.last_audit)
    else:
        narratives = {k: "(LLM narration skipped — raw facts only.)" for k in
                       ("business", "moat", "flags", "valuation", "verdict")}

    return {
        "profile": data.profile,
        "metrics": metrics,
        "flags": flags,
        "valuation": valuation,
        "segments": data.segments,
        "narratives": narratives,
        "narration_audit": narration_audit,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "model_name": model or settings.ollama_model,
    }
