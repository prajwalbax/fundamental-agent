"""Deterministic fact-checking of LLM narration against the computed facts it was given.

The review that prompted this found a small local model making exactly the kind of
mistake a human analyst wouldn't: calling an actual reported fiscal year "projected",
calling an 8/9 Piotroski score "perfect", and inventing figures. None of that requires
judgment to catch — it's checkable with plain string/number matching — so we check it
here rather than trusting the model to self-correct.
"""
from __future__ import annotations

import re
from typing import Any

_PROJECTION_WORDS = ("projected", "projection", "forecasted", "forecast", "estimated to be", "expected to reach")
_PERFECTION_WORDS = ("perfect score", "flawless", "perfect piotroski")
_ADVICE_WORDS = ("buy rating", "sell rating", "price target", "i recommend buying", "i recommend selling", "strong buy", "strong sell")
_REFUSAL_PHRASES = (
    "i cannot", "i can't", "i am unable", "i'm unable", "does not include any",
    "do not include any", "no financial data was given", "no financial data provided",
    "without actual numbers", "unable to describe", "unable to explain", "unable to provide",
)

_ACTUAL_PERIOD_RE = re.compile(r"\bFY\s?20\d{2}\b|\bTTM\b", re.IGNORECASE)
_NUMBER_RE = re.compile(r"-?\d[\d,]*\.?\d*")


def _flatten_numbers(obj: Any, out: set) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        out.add(round(float(obj), 1))
        out.add(round(float(obj)))
    elif isinstance(obj, dict):
        for v in obj.values():
            _flatten_numbers(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _flatten_numbers(v, out)
    elif isinstance(obj, str):
        for m in _NUMBER_RE.finditer(obj):
            try:
                _flatten_numbers(float(m.group().replace(",", "")), out)
            except ValueError:
                pass


def _project_violations(text: str) -> list[str]:
    violations = []
    lower = text.lower()
    for word in _PROJECTION_WORDS:
        idx = lower.find(word)
        if idx == -1:
            continue
        window = text[max(0, idx - 60): idx + 60]
        if _ACTUAL_PERIOD_RE.search(window):
            violations.append(
                f"Narration calls a reported period '{word}' near: \"...{window.strip()}...\" "
                "— the facts given were actuals, not projections."
            )
    return violations


def _perfection_violations(text: str, facts: dict) -> list[str]:
    violations = []
    lower = text.lower()
    piotroski = facts.get("piotroski") if isinstance(facts, dict) else None
    for word in _PERFECTION_WORDS:
        if word in lower:
            if piotroski and piotroski.get("score") == piotroski.get("evaluable") and piotroski.get("not_evaluable", 0) == 0:
                continue  # genuinely perfect on every evaluable criterion with nothing left unevaluated
            violations.append(f"Narration uses '{word}', which overstates a score that is not actually perfect/complete.")
    return violations


def _advice_violations(text: str) -> list[str]:
    lower = text.lower()
    return [f"Narration contains investment-advice language: '{word}'." for word in _ADVICE_WORDS if word in lower]


def _refusal_violations(text: str) -> list[str]:
    lower = text.lower()
    hits = [phrase for phrase in _REFUSAL_PHRASES if phrase in lower]
    if not hits:
        return []
    return [
        f"Narration refuses to answer instead of describing what it was given (found: {', '.join(hits)}) "
        "— a qualitative prompt with no numbers in it is not missing information."
    ]


def _ordinal_or_year_like(n: float) -> bool:
    return 1900 <= n <= 2100 or n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10)


def _ungrounded_number_violations(text: str, fact_numbers: set) -> list[str]:
    violations = []
    for m in _NUMBER_RE.finditer(text):
        raw = m.group().replace(",", "")
        try:
            n = float(raw)
        except ValueError:
            continue
        if _ordinal_or_year_like(n):
            continue
        rounded1, rounded0 = round(n, 1), round(n)
        if rounded1 in fact_numbers or rounded0 in fact_numbers:
            continue
        # tolerate ~1% relative error against the nearest known fact (model paraphrasing/rounding)
        if fact_numbers and any(abs(n - f) <= max(0.5, abs(f) * 0.01) for f in fact_numbers):
            continue
        window = text[max(0, m.start() - 40): m.end() + 10]
        violations.append(f"Number '{raw}' near \"...{window.strip()}...\" doesn't match any given fact.")
    return violations


def check(text: str, facts: dict) -> list[str]:
    """Returns a list of violation descriptions; empty list means the narration passed."""
    fact_numbers: set = set()
    _flatten_numbers(facts, fact_numbers)
    violations = []
    violations += _project_violations(text)
    violations += _perfection_violations(text, facts)
    violations += _advice_violations(text)
    violations += _refusal_violations(text)
    violations += _ungrounded_number_violations(text, fact_numbers)
    return violations
