"""Thin wrapper around the narration models: Groq (tags "groq:<id>") and local Ollama.

`generate()` makes one call (plus one retry on a transport error) and returns a
GenerationResult rather than raising, so the orchestrator decides what a failure means.
`generate_checked()` adds the grounding check (agent/llm/guard.py): one corrective
re-prompt on a violation, then the section is marked failed. A failed section holds the
whole run (design: "a failed check stops the report"); it is never swapped for a
placeholder that would count as a pass.
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

import ollama
import requests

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
    "every criterion that was evaluable. Do not issue a buy, sell or hold recommendation, never "
    "use the words 'price target', and do not invent a rating or price level of your own; when "
    "the facts include this report's computed fair values, entry level or price-position label, "
    "explain them as the model-based estimates they are. "
    "Write large dollar amounts in billions or millions with one decimal (\"$478.8 billion\", not "
    "\"$478,834,000,000\" or \"$86.39 billion\"), and percentages as given. "
    "If the given facts are insufficient to judge something specific, say so explicitly in a "
    "sentence of analysis rather than guessing — but still answer the rest of the question. "
    "Format: bullet points only. Put each bullet on its own line, starting with \"- \", then a "
    "short label of one to four words and a colon, then one or two plain sentences, for example "
    "\"- Pricing power: ...\". One idea per bullet. Write exactly the number of bullets the task "
    "above asks for and nothing before or after them: no introduction, no headers, no bold, no "
    "other markdown. Never write a metric's internal key name (anything with underscores); say "
    "what it means in words instead."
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

NO_OUTPUT = "Model returned no output (provider unreachable, model unavailable, or empty response)."

# Prefix that marks a Groq-served model; Ollama tags never start with it.
GROQ_PREFIX = "groq:"

# Per-family options that turn off reasoning, the Groq analogue of think=False on Ollama.
_GROQ_REASONING_OPTS = {
    "openai/gpt-oss": {"reasoning_effort": "low", "include_reasoning": False},
    "qwen/": {"reasoning_effort": "none", "reasoning_format": "hidden"},
}
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)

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


def is_groq(tag: str) -> bool:
    return tag.startswith(GROQ_PREFIX)


def _groq_id(tag: str) -> str:
    return tag[len(GROQ_PREFIX):]


def _groq_headers() -> dict:
    return {"Authorization": f"Bearer {settings.groq_api_key}"}


def groq_problem(tag: str) -> Optional[str]:
    """Why this Groq model can't be used right now, or None when it can. One cheap GET."""
    if not settings.groq_api_key:
        return "GROQ_API_KEY is not set"
    try:
        resp = requests.get(f"{settings.groq_base_url}/models", headers=_groq_headers(), timeout=10)
    except Exception as e:
        return f"Groq is unreachable ({type(e).__name__})"
    if resp.status_code in (401, 403):
        return f"Groq rejected the API key (HTTP {resp.status_code})"
    if resp.status_code != 200:
        return f"Groq returned HTTP {resp.status_code}"
    try:
        ids = {m.get("id") for m in resp.json().get("data", [])}
    except Exception:
        return "Groq returned an unreadable model list"
    if _groq_id(tag) not in ids:
        return f"Groq has no model '{_groq_id(tag)}' for this key"
    return None


def _groq_opts(model_id: str) -> dict:
    for prefix, opts in _GROQ_REASONING_OPTS.items():
        if model_id.startswith(prefix):
            return dict(opts)
    return {}


def _groq_retry_after(resp: requests.Response) -> float:
    header = resp.headers.get("retry-after")
    if header:
        try:
            return float(header)
        except ValueError:
            pass
    m = re.search(r"try again in ([\d.]+)(ms|s)", resp.text)
    if m:
        return float(m.group(1)) / (1000 if m.group(2) == "ms" else 1)
    return 10.0


def _groq_post(model_id: str, prompt: str) -> Optional[requests.Response]:
    """POST one chat completion, waiting out short rate limits. None when a limit asks for
    a wait longer than groq_max_rate_wait_s (a daily quota), so the caller can give up."""
    opts = _groq_opts(model_id)
    resp = None
    for _ in range(8):
        payload = {"model": model_id, "messages": [{"role": "user", "content": prompt}],
                   "temperature": 0.2, "seed": settings.ollama_seed,
                   "max_tokens": settings.narration_max_tokens, **opts}
        resp = requests.post(f"{settings.groq_base_url}/chat/completions", headers=_groq_headers(),
                             json=payload, timeout=180)
        if resp.status_code == 429:
            wait = _groq_retry_after(resp)
            if wait > settings.groq_max_rate_wait_s:
                return None
            time.sleep(wait + 0.5)
            continue
        if resp.status_code == 400 and opts and any(k in resp.text for k in opts):
            opts = {}  # this model rejects a reasoning option; retry without it
            continue
        return resp
    return resp


def _generate_groq(prompt: str, tag: str) -> GenerationResult:
    full_prompt = f"{prompt}\n\n{FACT_DISCIPLINE}"
    retries = 0
    for attempt in range(2):
        try:
            resp = _groq_post(_groq_id(tag), full_prompt)
            if resp is None:
                break  # quota exhausted: a second try would only wait again
            if resp.status_code == 200:
                body = resp.json()
                text = _THINK_RE.sub("", body["choices"][0]["message"].get("content") or "").strip()
                if text:
                    usage = body.get("usage") or {}
                    return GenerationResult(text=text, ok=True, transport_retries=retries,
                                            eval_count=int(usage.get("completion_tokens") or 0),
                                            eval_seconds=float(usage.get("completion_time") or 0.0))
        except Exception:
            pass
        if attempt == 0:
            retries += 1
    return GenerationResult(text="", ok=False, transport_retries=retries)


def _generate_ollama(prompt: str, use_model: str) -> GenerationResult:
    full_prompt = f"{prompt}\n\n{FACT_DISCIPLINE}"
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
                             "num_ctx": settings.ollama_num_ctx,
                             "num_predict": settings.narration_max_tokens},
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


def generate(prompt: str, model: str | None = None) -> GenerationResult:
    use_model = model or settings.primary_model
    if is_groq(use_model):
        return _generate_groq(prompt, use_model)
    return _generate_ollama(prompt, use_model)


def transport_failed(result: "CheckedResult") -> bool:
    """True when the model produced no output at all, as opposed to output that failed the
    fact-check. Only this case sends a run to the fallback model."""
    return NO_OUTPUT in result.violations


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
