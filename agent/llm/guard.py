"""Deterministic fact-checking of LLM narration against the computed facts it was given.

The review that prompted this found a small local model making exactly the kind of
mistake a human analyst wouldn't: calling an actual reported fiscal year "projected",
calling an 8/9 Piotroski score "perfect", and inventing figures. None of that requires
judgment to catch — it's checkable with plain string/number matching — so we check it
here rather than trusting the model to self-correct.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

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
# A leading "-" is a minus sign only when it doesn't follow a letter or digit, so the
# hyphen in a range like "2017-2021" or "FY2024-2025" isn't read as "-2021".
_NUMBER_RE = re.compile(r"(?:(?<![\w])-)?\d[\d,]*\.?\d*")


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
        # Same line only: a bullet about the DCF forecast isn't about the FY figures in the next one.
        line_start = text.rfind("\n", 0, idx) + 1
        line_end = text.find("\n", idx)
        window = text[max(line_start, idx - 60): min(len(text) if line_end == -1 else line_end, idx + 60)]
        if _ACTUAL_PERIOD_RE.search(window):
            violations.append(
                f"Narration calls a reported period '{word}' near: \"...{window.strip()}...\" "
                "— the facts given were actuals, not projections."
            )
    return violations


_NEGATION_BEFORE_RE = re.compile(r"\b(?:not|never|isn't|is not|wasn't|no|far from)\b(?:\s+(?:a|an|the|quite|really|truly))?\s*$")


def _perfection_violations(text: str, facts: dict) -> list[str]:
    violations = []
    lower = text.lower()
    piotroski = facts.get("piotroski") if isinstance(facts, dict) else None
    for word in _PERFECTION_WORDS:
        hits = [m.start() for m in re.finditer(re.escape(word), lower)]
        # "it is not a perfect score" says the right thing; only an affirmative use overstates.
        if hits and all(_NEGATION_BEFORE_RE.search(lower[max(0, i - 25):i]) for i in hits):
            continue
        if hits:
            if piotroski and piotroski.get("score") == piotroski.get("evaluable") and piotroski.get("not_evaluable", 0) == 0:
                continue  # genuinely perfect on every evaluable criterion with nothing left unevaluated
            violations.append(f"Narration uses '{word}', which overstates a score that is not actually perfect/complete.")
    return violations


def _advice_violations(text: str) -> list[str]:
    lower = text.lower()
    return [f"Narration contains investment-advice language: '{word}'." for word in _ADVICE_WORDS if word in lower]


# Direction words. The noun "growth" is deliberately not one: "growth, which fell from
# $74.1B to $67.0B" says the value fell. "grow/grows/grown/growing/grew" are verbs and count.
# "Revenue grew ..., with growth slowing from 21.3% to 7.3%": the slowing governs, so rate
# words (slow/decelerate, accelerate) count as directions too.
_UP_WORDS = r"(?:ris(?:e|es|en|ing)|rose|increas\w*|grow(?:s|n|ing)?|grew|expand\w*|climb\w*|improv\w*|accelerat\w*|widen\w*)"
_DOWN_WORDS = r"(?:fall\w*|fell|declin\w*|decreas\w*|contract\w*|shrink\w*|shrank|drop\w*|slow\w*|decelerat\w*|narrow\w*)"
_DIRECTION_RE = re.compile(rf"\b(?:(?P<up>{_UP_WORDS})|(?P<down>{_DOWN_WORDS}))\b", re.IGNORECASE)
_FROM_TO_RE = re.compile(r"\bfrom\s+\$?(-?\d[\d,]*\.?\d*)%?[^.\n]{0,40}?\bto\s+\$?(-?\d[\d,]*\.?\d*)%?",
                         re.IGNORECASE)
# A line break ends a clause too: bullets often end without a full stop.
_SENTENCE_BREAK_RE = re.compile(r"[.!?](?:\s|$)|;|\n")
_DIRECTION_LOOKBACK = 80
_CAGR_RE = re.compile(r"\bCAGR\b[^.\d\n]{0,20}(-?\d+(?:\.\d+)?)\s?%", re.IGNORECASE)


def _governing_direction(text: str, start: int) -> tuple[str, str] | None:
    """The nearest direction word before `start` in the same sentence or clause:
    ("up" | "down", the word). In "growth in FY2025, and a sharp contraction in margins
    from 17.0% to 5.1%", that is "contraction", not an earlier word."""
    window = text[max(0, start - _DIRECTION_LOOKBACK): start]
    breaks = list(_SENTENCE_BREAK_RE.finditer(window))
    if breaks:
        window = window[breaks[-1].end():]
    words = list(_DIRECTION_RE.finditer(window))
    if not words:
        return None
    last = words[-1]
    return ("up" if last.group("up") else "down"), last.group(0)


def _direction_violations(text: str) -> list[str]:
    """"Rising from 9.5% to 8.7%" — the narration's own numbers contradict its verb."""
    violations = []
    for m in _FROM_TO_RE.finditer(text):
        try:
            start, end = float(m.group(1).replace(",", "")), float(m.group(2).replace(",", ""))
        except ValueError:
            continue
        if _ordinal_or_year_like(start) and _ordinal_or_year_like(end) and start >= 1900:
            continue  # "from 2023 to 2026" is a date range, not a value moving
        governing = _governing_direction(text, m.start())
        if governing is None:
            continue
        direction, word = governing
        if (direction == "up" and end < start) or (direction == "down" and end > start):
            violations.append(
                f"Narration says \"{word} ... {m.group(0).strip()}\" — the direction word contradicts the "
                f"numbers ({start} to {end})."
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
    r"segment[^.\n]{0,60}\b(?:not available|unavailable|isn't available|is not provided|not provided|can't see|cannot see)",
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


@dataclass
class GroundedFigure:
    text: str  # the number as written in the prose
    value: float
    figure_ids: list[str]  # analysis-record figures it traces to (first few)


@dataclass
class GroundingResult:
    checked: int = 0
    matched: list[GroundedFigure] = field(default_factory=list)
    unmatched: list[str] = field(default_factory=list)  # violation descriptions

    @property
    def passed(self) -> bool:
        return not self.unmatched


_SCALES = {"usd": (1.0, 1e6, 1e9, 1e12), "count": (1.0, 1e6, 1e9)}
_MAX_IDS = 3


def _candidates(figure) -> list[float]:
    out = []
    for scale in _SCALES.get(figure.unit, (1.0,)):
        v = figure.value / scale
        out.append(v)
        if v < 0:
            out.append(-v)  # "net cash of $12.5B" for a net debt of -12.5B
    return out


def _decimals(raw: str) -> int:
    return len(raw.split(".", 1)[1]) if "." in raw else 0


_WORD_RE = re.compile(r"[A-Za-z][\w&'-]*")


def _label_phrases(labels) -> list[re.Pattern]:
    """For each digit token in a name, the token joined to its neighbouring word
    ("Microsoft 365" from "Microsoft 365 Commercial Products..."). Anchoring on the
    neighbour keeps a bare "365" elsewhere in the prose subject to grounding."""
    patterns = []
    for label in labels or ():
        tokens = label.split()
        for i, tok in enumerate(tokens):
            if not any(ch.isdigit() for ch in tok):
                continue
            if i > 0 and _WORD_RE.fullmatch(tokens[i - 1]):
                patterns.append(re.compile(rf"\b{re.escape(tokens[i - 1])}\s+{re.escape(tok)}\b", re.IGNORECASE))
            if i + 1 < len(tokens) and _WORD_RE.fullmatch(tokens[i + 1]):
                patterns.append(re.compile(rf"\b{re.escape(tok)}\s+{re.escape(tokens[i + 1])}\b", re.IGNORECASE))
    return patterns


def _mask_labels(text: str, labels) -> str:
    for pattern in _label_phrases(labels):
        text = pattern.sub(lambda m: re.sub(r"\d", "#", m.group()), text)
    return text


# "$100" and "$1,000" as a base amount in a beginner example ("for every $100 of sales...").
# Only with a dollar sign and no scale word after it: "$100 billion" is still a claim to check.
_TEACHING_ANCHOR_RE = re.compile(r"\$(?:100|1,?000)(?![\d.,]*\d)(?!\s*(?:k\b|m\b|b\b|bn\b|t\b|thousand|million|billion|trillion))",
                                 re.IGNORECASE)


def _is_teaching_anchor(text: str, start: int) -> bool:
    return start > 0 and bool(_TEACHING_ANCHOR_RE.match(text, start - 1))


def ground(text: str, figures: list, labels=None) -> GroundingResult:
    """Trace every number in `text` to at least one analysis-record figure.

    A number matches a figure when it equals the figure (scaled to millions/billions/
    trillions for dollar amounts, sign-flipped for negatives) within half a unit of the
    precision it was written with, or within 1%. Years and small ordinals are skipped,
    and so is a number written as part of a known name in `labels` ("Microsoft 365").
    Known gap: a real number attached to the wrong label still matches.
    """
    index = [(c, f.id) for f in figures for c in _candidates(f)]
    result = GroundingResult()
    text = _mask_labels(text, labels)
    for m in _NUMBER_RE.finditer(text):
        raw = m.group().replace(",", "").rstrip(".")
        try:
            n = float(raw)
        except ValueError:
            continue
        if _ordinal_or_year_like(n) or _is_teaching_anchor(text, m.start()):
            continue
        result.checked += 1
        tol_abs = 0.5 * 10 ** -_decimals(raw)
        ids = [fid for c, fid in index if abs(n - c) <= max(tol_abs, abs(c) * 0.01)]
        if ids:
            result.matched.append(GroundedFigure(text=raw, value=n, figure_ids=sorted(set(ids))[:_MAX_IDS]))
        else:
            window = text[max(0, m.start() - 40): m.end() + 10]
            result.unmatched.append(
                f"Number '{raw}' near \"...{window.strip()}...\" doesn't trace to any figure in the analysis record."
            )
    return result


def evaluate(text: str, facts: dict, figures: Optional[list] = None,
             labels: Optional[list[str]] = None) -> tuple[list[str], Optional[GroundingResult]]:
    """All rule checks plus grounding. With `figures`, numbers are traced to the analysis
    record (the design's grounding check); without, they're matched against `facts`."""
    grounding = ground(text, figures, labels) if figures is not None else None
    violations = check(text, facts, grounding=grounding)
    return violations, grounding


def check(text: str, facts: dict, grounding: Optional[GroundingResult] = None) -> list[str]:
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
    if grounding is not None:
        violations += grounding.unmatched
    else:
        violations += _ungrounded_number_violations(text, fact_numbers)
    return violations
