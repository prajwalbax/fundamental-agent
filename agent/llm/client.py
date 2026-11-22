"""Thin wrapper around the local Ollama server.

`generate()` makes one call (plus one retry on a transport error) and returns a
GenerationResult rather than raising, so the orchestrator decides what a failure means.
`generate_checked()` adds the grounding check (agent/llm/guard.py): one corrective
re-prompt on a violation, then the section is marked failed. A failed section holds the
whole run (design: "a failed check stops the report"); it is never swapped for a
placeholder that would count as a pass.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Optional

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

RETRY_PREFIX = (
    "Your previous answer failed an automated fact-check for these reasons:\n{violations}\n\n"
    "Write a corrected answer that avoids every one of these issues, using only the facts below. "
    "Do not repeat the mistakes.\n\n"
)

# Shown to a later stage (the verdict) in place of an earlier stage's failed draft.
PLACEHOLDER_FAILED_CHECK = (
    "Narration withheld: the model's answer failed an automated fact-check twice and was not "
    "safe to show. The computed facts are still accurate on their own."
)

NO_OUTPUT = "Model returned no output (Ollama unreachable, model not pulled, or empty response)."

# Bounds concurrent narration calls across a batch; match the server's OLLAMA_NUM_PARALLEL.
_SLOTS = threading.BoundedSemaphore(max(1, settings.ollama_num_parallel))


@dataclass
class GenerationResult:
    text: str
    ok: bool
    transport_retries: int = 0
    eval_count: int = 0
    eval_seconds: float = 0.0

    @property
    def tokens_per_second(self) -> Optional[float]:
        return round(self.eval_count / self.eval_seconds, 1) if self.eval_seconds > 0 else None


@dataclass
class CheckedResult:
    text: str  # final draft; shown only if `passed`
    passed: bool
    attempts: int
    violations: list[str] = field(default_factory=list)  # from the final attempt
    first_violations: list[str] = field(default_factory=list)
    grounding: Optional[guard.GroundingResult] = None
    retries: int = 0
    tokens_per_second: Optional[float] = None


def _client() -> ollama.Client:
    return ollama.Client(host=settings.ollama_host)


def _model_list() -> list:
    response = _client().list()
    return response.get("models", []) if isinstance(response, dict) else list(getattr(response, "models", []) or [])


def _field(m, name):
    return m.get(name) if isinstance(m, dict) else getattr(m, name, None)


def is_available() -> bool:
    try:
        _client().list()
        return True
    except Exception:
        return False


def installed_models() -> dict[str, str]:
    """tag -> digest for every pulled model; {} when Ollama is unreachable."""
    try:
        models = _model_list()
    except Exception:
        return {}
    out = {}
    for m in models:
        name = _field(m, "model") or _field(m, "name")
        if name:
            out[name] = _field(m, "digest") or ""
    return out


def pulled_models() -> set[str]:
    return set(installed_models())


def model_digest(tag: str) -> Optional[str]:
    return installed_models().get(tag)


def generate(prompt: str, model: str | None = None) -> GenerationResult:
    full_prompt = f"{prompt}\n\n{FACT_DISCIPLINE}"
    use_model = model or settings.ollama_model
    retries = 0
    for attempt in range(2):
        try:
            with _SLOTS:
                response = _client().chat(
                    model=use_model,
                    messages=[{"role": "user", "content": full_prompt}],
                    # num_ctx: Ollama's 4,096-token default is too small once the verdict
                    # prompt carries the earlier narratives; Ollama then rejects the call.
                    options={"temperature": 0.2, "seed": settings.ollama_seed,
                             "num_ctx": settings.ollama_num_ctx},
                    think=False,  # reasoning models (Qwen3.x and similar) default to a hidden
                                  # chain-of-thought that can take minutes and leaves `content`
                                  # empty for a report-narration task that doesn't need it
                )
            text = response["message"]["content"].strip()
            if text:
                eval_count = _field(response, "eval_count") or 0
                eval_ns = _field(response, "eval_duration") or 0
                return GenerationResult(text=text, ok=True, transport_retries=retries,
                                        eval_count=int(eval_count), eval_seconds=eval_ns / 1e9)
        except Exception:
            pass
        if attempt == 0:
            retries += 1
    return GenerationResult(text="", ok=False, transport_retries=retries)


def generate_checked(prompt: str, facts: dict, model: str | None = None,
                     figures: Optional[list] = None, labels: Optional[list[str]] = None) -> CheckedResult:
    """generate(), then fact-check against `facts` and ground every number against the
    record's `figures` (numbers inside the record's `labels`, i.e. names, are exempt).
    On a violation, re-prompt once with the violation list."""
    first = generate(prompt, model)
    if not first.ok:
        return CheckedResult(text="", passed=False, attempts=1, violations=[NO_OUTPUT],
                             first_violations=[NO_OUTPUT], retries=first.transport_retries)
    violations, grounding = guard.evaluate(first.text, facts, figures, labels)
    if not violations:
        return CheckedResult(text=first.text, passed=True, attempts=1, grounding=grounding,
                             retries=first.transport_retries, tokens_per_second=first.tokens_per_second)

    retry_prompt = RETRY_PREFIX.format(violations="\n".join(f"- {v}" for v in violations)) + prompt
    second = generate(retry_prompt, model)
    retries = first.transport_retries + second.transport_retries + 1
    if not second.ok:
        return CheckedResult(text=first.text, passed=False, attempts=2, violations=violations + [NO_OUTPUT],
                             first_violations=violations, grounding=grounding, retries=retries,
                             tokens_per_second=first.tokens_per_second)
    retry_violations, retry_grounding = guard.evaluate(second.text, facts, figures, labels)
    return CheckedResult(
        text=second.text, passed=not retry_violations, attempts=2, violations=retry_violations,
        first_violations=violations, grounding=retry_grounding, retries=retries,
        tokens_per_second=second.tokens_per_second or first.tokens_per_second,
    )
