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
_PAYBACK_PHRASES = ("earn back", "years to recoup", "years of today's profit", "years of the current profit")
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


_UP_WORDS = r"(?:ris\w*|increas\w*|grow\w*|grew|expand\w*|climb\w*|improv\w*)"
_DOWN_WORDS = r"(?:fall\w*|fell|declin\w*|decreas\w*|contract\w*|shrink\w*|shrank|drop\w*)"
_FROM_TO = r"[^.]{0,80}?\bfrom\s+\$?(-?\d[\d,]*\.?\d*)%?[^.]{0,40}?\bto\s+\$?(-?\d[\d,]*\.?\d*)%?"
_UP_RE = re.compile(_UP_WORDS + _FROM_TO, re.IGNORECASE)
_DOWN_RE = re.compile(_DOWN_WORDS + _FROM_TO, re.IGNORECASE)
_CAGR_RE = re.compile(r"\bCAGR\b[^.\d]{0,20}(-?\d+(?:\.\d+)?)\s?%", re.IGNORECASE)


def _direction_violations(text: str) -> list[str]:
    """"Rising from 9.5% to 8.7%" — the narration's own numbers contradict its verb."""
    violations = []
    for regex, wrong_if in ((_UP_RE, lambda a, b: b < a), (_DOWN_RE, lambda a, b: b > a)):
        for m in regex.finditer(text):
            try:
                start, end = float(m.group(1).replace(",", "")), float(m.group(2).replace(",", ""))
            except ValueError:
                continue
            if _ordinal_or_year_like(start) and _ordinal_or_year_like(end) and start >= 1900:
                continue  # "from 2023 to 2026" is a date range, not a value moving
            if wrong_if(start, end):
                violations.append(
                    f"Narration says \"{m.group(0).strip()}\" — the direction word contradicts the numbers "
                    f"({start} to {end})."
                )
    return violations


def _cagr_violations(text: str, facts: dict) -> list[str]:
    """A figure labelled CAGR must be one of the computed CAGRs, not e.g. a single year's growth."""
    cagr_values = set()
    _collect_values_for_keys(facts, "cagr", cagr_values)
    if not cagr_values:
        return []
    violations = []
    for m in _CAGR_RE.finditer(text):
        n = float(m.group(1))
        if not any(abs(n - c) <= 0.1 for c in cagr_values):
            violations.append(
                f"Narration labels {n}% a CAGR, but the computed CAGRs are {sorted(cagr_values)} "
                "— it may be a single year's growth rate."
            )
    return violations


def _collect_values_for_keys(obj: Any, needle: str, out: set) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if needle in str(k).lower() and isinstance(v, (int, float)) and not isinstance(v, bool):
                out.add(float(v))
            _collect_values_for_keys(v, needle, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _collect_values_for_keys(v, needle, out)


_FIELD_NAME_RE = re.compile(r"\b[a-z]+(?:_[a-z0-9]+){2,}\b")
_SEGMENTS_MISSING_RE = re.compile(
    r"segment[^.]{0,60}\b(?:not available|unavailable|isn't available|is not provided|not provided|can't see|cannot see)",
    re.IGNORECASE,
)


def _field_name_violations(text: str) -> list[str]:
    leaked = sorted(set(_FIELD_NAME_RE.findall(text)))
    if not leaked:
        return []
    return [f"Narration quotes internal field names ({', '.join(leaked)}) — describe them in plain words."]


def _segments_claimed_missing(text: str, facts: dict) -> list[str]:
    if not _contains_key(facts, "segment_revenue_share_pct"):
        return []
    if _SEGMENTS_MISSING_RE.search(text):
        return ["Narration says the segment mix is unavailable, but it was given in the facts — use it."]
    return []


def _payback_violations(text: str, facts: dict) -> list[str]:
    """The "N years to earn back your money" framing is only allowed when no reverse DCF
    applies (the facts then carry a payback_years_note); otherwise it duplicates the DCF,
    and small models tend to invert it into "must sustain profits for N years"."""
    if _contains_key(facts, "payback_years_note"):
        return []
    lower = text.lower()
    hits = [p for p in _PAYBACK_PHRASES if p in lower]
    if not hits:
        return []
    return [f"Narration uses the payback-years framing ('{hits[0]}') — use the reverse DCF facts instead."]


def _contains_key(obj: Any, key: str) -> bool:
    if isinstance(obj, dict):
        return key in obj or any(_contains_key(v, key) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return any(_contains_key(v, key) for v in obj)
    return False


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
    violations += _payback_violations(text, facts)
    violations += _direction_violations(text)
    violations += _cagr_violations(text, facts)
    violations += _field_name_violations(text)
    violations += _segments_claimed_missing(text, facts)
    violations += _ungrounded_number_violations(text, fact_numbers)
    return violations
