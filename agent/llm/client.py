"""Thin wrapper around the local Ollama server. One retry, then a safe fallback —
a flaky or not-yet-pulled local model should degrade the report, never crash it.
"""
from __future__ import annotations

import ollama

from agent.config import settings
from agent.llm import guard

FACT_DISCIPLINE = (
    "If any numbers are given to you above, use only those — do not invent, estimate, round "
    "differently, or recall a figure that was not explicitly provided. This is a rule about "
    "numbers only: if the material above is a qualitative business description with no figures "
    "in it, that is normal for this task, not missing information — describe the business in "
    "plain language from that text instead of asking for numbers or refusing to answer. "
    "Every fiscal year and TTM figure given to you is an actual reported result, never a "
    "projection or forecast — do not call any of them 'projected', 'forecasted', or 'estimated'. "
    "Never describe a score as 'perfect' or 'flawless' unless it is explicitly the maximum of "
    "every criterion that was evaluable. Do not issue a buy/sell/hold rating or a price target. "
    "If the given facts are insufficient to judge something specific, say so explicitly in a "
    "sentence of analysis rather than guessing — but still answer the rest of the question. "
    "Write 3-5 plain sentences, no bullet points, no headers."
)

_RETRY_PREFIX = (
    "Your previous answer failed an automated fact-check for these reasons:\n{violations}\n\n"
    "Write a corrected answer that avoids every one of these issues, using only the facts below. "
    "Do not repeat the mistakes.\n\n"
)

PLACEHOLDER_FAILED_CHECK = (
    "Narration withheld: the model's answer failed an automated fact-check twice (likely a "
    "mislabeled period, an overstated score, or a number not present in the computed facts) "
    "and was not safe to show. The computed facts above are still accurate on their own."
)


def _client() -> ollama.Client:
    return ollama.Client(host=settings.ollama_host)


def is_available() -> bool:
    try:
        _client().list()
        return True
    except Exception:
        return False


def pulled_models() -> set[str]:
    try:
        response = _client().list()
    except Exception:
        return set()
    models = response.get("models", []) if isinstance(response, dict) else getattr(response, "models", [])
    names = set()
    for m in models:
        name = (m.get("model") or m.get("name")) if isinstance(m, dict) else getattr(m, "model", None)
        if name:
            names.add(name)
    return names


def generate(prompt: str, model: str | None = None) -> str:
    full_prompt = f"{prompt}\n\n{FACT_DISCIPLINE}"
    use_model = model or settings.ollama_model
    for attempt in range(2):
        try:
            response = _client().chat(
                model=use_model,
                messages=[{"role": "user", "content": full_prompt}],
                options={"temperature": 0.2},
                think=False,  # reasoning models (Qwen3.x and similar) default to a hidden
                              # chain-of-thought that can take minutes and leaves `content`
                              # empty for a report-narration task that doesn't need it
            )
            text = response["message"]["content"].strip()
            if text:
                return text
        except Exception:
            if attempt == 1:
                break
    return (
        "Narrative unavailable — the local Ollama model could not be reached or returned "
        "no output. Check `ollama serve` is running and the configured model is pulled "
        "(see .env OLLAMA_MODEL). The raw computed facts above are still accurate."
    )


def generate_checked(prompt: str, facts: dict, model: str | None = None) -> tuple[str, list[str]]:
    """generate(), then fact-check the result against `facts` (see agent.llm.guard).
    On a violation, re-prompt once with the violation list; if the retry still fails,
    fall back to a placeholder rather than show unverified narration.

    Returns (text, violations_from_final_attempt) — violations is empty on a clean pass.
    """
    text = generate(prompt, model)
    violations = guard.check(text, facts)
    if not violations:
        return text, []

    retry_prompt = _RETRY_PREFIX.format(violations="\n".join(f"- {v}" for v in violations)) + prompt
    retry_text = generate(retry_prompt, model)
    retry_violations = guard.check(retry_text, facts)
    if not retry_violations:
        return retry_text, []
    return PLACEHOLDER_FAILED_CHECK, retry_violations
