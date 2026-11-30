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


# Starting guesses for the pacer's per-call estimate, both recalibrated as calls are made:
# characters per prompt token (about 3 on these compact-JSON prompts), and the room Groq
# books for the answer when it admits a request (a 429 states "Requested N", which came
# out at the prompt plus about 1,070 tokens on an 8,000 tokens/min key).
_CHARS_PER_TOKEN = 3.0
_ANSWER_TOKEN_ALLOWANCE = 1000
_REQUESTED_RE = re.compile(r"Requested (\d+)")


class _GroqPacer:
    """A token bucket shared by every Groq call in the process, so parallel narration waits
    its turn for the per-minute token budget instead of firing requests that come back as
    HTTP 429.

    - Reservation style: `reserve()` books a call's estimated tokens at once (the bucket may
      go into debt) and returns how long that caller must sleep, so concurrent callers queue
      in order and nobody polls.
    - Synced from each response's x-ratelimit-limit-tokens / x-ratelimit-remaining-tokens,
      refilled at limit/60 per second in between.
    - Until the limit is known, one call goes first as a probe and the rest wait for its
      response, so a parallel start doesn't burst past the budget.
    - The characters-per-token ratio is recalibrated from each response's prompt_tokens.

    A 429 is still handled by _groq_post (back_off); this only makes it rare."""

    PROBE_TIMEOUT_S = 30.0

    def __init__(self, clock=time.monotonic):
        self._lock = threading.Lock()
        self._clock = clock
        self.limit: Optional[float] = None
        self.tokens = 0.0
        self.at = 0.0
        self.resume_at = 0.0
        self.chars_per_token = _CHARS_PER_TOKEN
        self.answer_allowance = float(_ANSWER_TOKEN_ALLOWANCE)
        # Tokens booked by callers still sleeping before they send. The server's remaining
        # count can't include them yet, so a sync must not wipe them out.
        self.pending = 0.0
        self._probe: Optional[threading.Event] = None  # set while a probe call is in flight

    def estimate(self, prompt: str) -> int:
        return int(len(prompt) / self.chars_per_token + self.answer_allowance)

    def observe_requested(self, prompt_chars: int, requested: int) -> None:
        """Learn the answer allowance from a 429's "Requested N" (prompt + booked answer)."""
        with self._lock:
            booked = max(0.0, requested - prompt_chars / self.chars_per_token)
            self.answer_allowance = 0.5 * self.answer_allowance + 0.5 * booked

    def _refill(self, now: float) -> None:
        if self.limit:
            self.tokens = min(self.limit, self.tokens + (now - self.at) * self.limit / 60.0)
        self.at = now

    def reserve(self, estimate: float, max_wait: float) -> Optional[float]:
        """Book `estimate` tokens and return the seconds to sleep before sending, or None
        (nothing booked) when the wait would exceed `max_wait`."""
        while True:
            with self._lock:
                probe = self._probe
                if self.limit is None and probe is None:
                    self._probe = threading.Event()  # this caller is the probe
                if self.limit is not None or probe is None:
                    now = self._clock()
                    self._refill(now)
                    delay = max(0.0, self.resume_at - now)
                    need = min(estimate, self.limit) if self.limit else 0.0
                    if self.limit and self.tokens < need:
                        delay = max(delay, (need - self.tokens) / (self.limit / 60.0))
                    if delay > max_wait:
                        return None
                    self.tokens -= need
                    self.pending += need
                    return delay
            # Another call is probing for the limit: wait for its response, outside the lock.
            if not probe.wait(self.PROBE_TIMEOUT_S):
                with self._lock:
                    if self._probe is probe:
                        self._probe = None  # the probe never answered; let the next caller try

    def sent(self, estimate: float) -> None:
        """The caller is sending now: from here on the server counts its tokens."""
        with self._lock:
            need = min(estimate, self.limit) if self.limit else 0.0
            self.pending = max(0.0, self.pending - need)

    def update(self, headers, prompt_chars: int = 0, prompt_tokens: int = 0) -> None:
        """Sync from a response. Always ends a probe, even one without rate-limit headers."""
        with self._lock:
            if prompt_chars > 0 and prompt_tokens > 0:
                self.chars_per_token = 0.7 * self.chars_per_token + 0.3 * (prompt_chars / prompt_tokens)
            try:
                limit = float(headers.get("x-ratelimit-limit-tokens"))
                remaining = float(headers.get("x-ratelimit-remaining-tokens"))
                self.limit, self.tokens, self.at = limit, remaining - self.pending, self._clock()
            except (TypeError, ValueError, AttributeError):
                pass
            if self._probe is not None:
                self._probe.set()
                self._probe = None

    def back_off(self, seconds: float) -> None:
        """After a 429, hold every caller until the server's retry-after has passed."""
        with self._lock:
            now = self._clock()
            self.resume_at = max(self.resume_at, now + seconds)
            self.tokens, self.at = 0.0, now


# One pacer per Groq model: each model has its own tokens-per-minute limit.
_PACERS: dict[str, _GroqPacer] = {}
_PACERS_LOCK = threading.Lock()


def _pacer(model_id: str) -> _GroqPacer:
    with _PACERS_LOCK:
        return _PACERS.setdefault(model_id, _GroqPacer())


def estimate_tokens(prompt: str, model_id: str = "") -> int:
    return _pacer(model_id).estimate(prompt)


# Groq models whose daily token quota is used up, as model id -> monotonic time it resets.
# Remembered for the whole process (the web server), so the next report skips the model at
# resolve time instead of spending a call to rediscover it, and parallel calls to it stop at
# once. Cleared when the reset time passes.
_EXHAUSTED: dict[str, float] = {}
_EXHAUSTED_LOCK = threading.Lock()
# Used when a quota 429 names no reset time.
_DEFAULT_QUOTA_HOLD_S = 3600.0


def mark_quota_exhausted(tag_or_id: str, seconds: Optional[float]) -> None:
    model_id = _groq_id(tag_or_id) if is_groq(tag_or_id) else tag_or_id
    with _EXHAUSTED_LOCK:
        _EXHAUSTED[model_id] = time.monotonic() + (seconds if seconds and seconds > 0 else _DEFAULT_QUOTA_HOLD_S)


def quota_exhausted_for(tag_or_id: str) -> Optional[float]:
    """Seconds until this Groq model's daily quota resets, or None when it isn't known to be
    used up."""
    model_id = _groq_id(tag_or_id) if is_groq(tag_or_id) else tag_or_id
    with _EXHAUSTED_LOCK:
        until = _EXHAUSTED.get(model_id)
        if until is None:
            return None
        left = until - time.monotonic()
        if left <= 0:
            del _EXHAUSTED[model_id]
            return None
        return left


def _fmt_wait(seconds: float) -> str:
    minutes = int(seconds // 60)
    return f"{minutes // 60}h{minutes % 60:02d}m" if minutes >= 60 else f"{max(1, minutes)} min"


@dataclass
class GenerationResult:
    text: str
    ok: bool
    transport_retries: int = 0
    eval_count: int = 0
    eval_seconds: float = 0.0
    prompt_tokens: int = 0
    reasoning_tokens: int = 0  # hidden thinking billed as output; should stay 0 for narration
    rate_limit_wait_s: float = 0.0  # time spent waiting on the provider's rate limit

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
    # Usage summed over every attempt, for the manifest. A section written inside a grouped
    # call (call_group set) carries the group call's usage on its first section only, so
    # totals add up.
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    rate_limit_wait_s: float = 0.0
    seconds: float = 0.0
    call_group: Optional[str] = None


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
    """Why this Groq model can't be used right now, or None when it can. One cheap GET, or
    none when its daily quota is already known to be used up."""
    if not settings.groq_api_key:
        return "GROQ_API_KEY is not set"
    left = quota_exhausted_for(tag)
    if left is not None:
        return f"its daily token quota is used up (resets in about {_fmt_wait(left)})"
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
    wait = parse_wait(resp.text or "")
    return wait if wait is not None else 10.0


_WAIT_RE = re.compile(r"try again in ((?:[\d.]+(?:ms|h|m|s))+)")
_WAIT_PART_RE = re.compile(r"([\d.]+)(ms|h|m|s)")


def parse_wait(text: str) -> Optional[float]:
    """Seconds from Groq's "Please try again in 23m33.936s" (also "1h2m3s", "250ms")."""
    m = _WAIT_RE.search(text)
    if not m:
        return None
    scale = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0}
    return sum(float(n) * scale[u] for n, u in _WAIT_PART_RE.findall(m.group(1)))


def _is_daily_quota(resp: requests.Response, wait: float) -> bool:
    """A 429 that won't clear within a short wait: the per-day token or request cap."""
    text = (resp.text or "").lower()
    return "per day" in text or wait > settings.groq_max_rate_wait_s


def _groq_post(model_id: str, prompt: str) -> tuple[Optional[requests.Response], float]:
    """POST one chat completion, pacing to the shared token budget and waiting out short
    rate limits. Returns (response, seconds waited). The response is None when a limit asks
    for a wait longer than groq_max_rate_wait_s (a daily quota), so the caller can give up."""
    opts = _groq_opts(model_id)
    resp = None
    waited = 0.0
    pacer = _pacer(model_id)
    estimate = pacer.estimate(prompt)
    for _ in range(8):
        if quota_exhausted_for(model_id) is not None:
            return None, waited  # another call already found this model's daily quota used up
        # A wait in our own queue is not a quota signal, so it has its own, longer cap.
        delay = pacer.reserve(estimate, settings.groq_max_queue_wait_s)
        if delay is None:
            return None, waited
        if delay > 0:
            time.sleep(delay)
            waited += delay
        pacer.sent(estimate)
        payload = {"model": model_id, "messages": [{"role": "user", "content": prompt}],
                   "temperature": 0.2, "seed": settings.ollama_seed,
                   "max_tokens": settings.narration_max_tokens, **opts}
        resp = requests.post(f"{settings.groq_base_url}/chat/completions", headers=_groq_headers(),
                             json=payload, timeout=180)
        usage = {}
        if resp.status_code == 200:
            try:
                usage = resp.json().get("usage") or {}
            except Exception:
                pass
        pacer.update(resp.headers, len(prompt), int(usage.get("prompt_tokens") or 0))
        if resp.status_code == 429:
            m = _REQUESTED_RE.search(resp.text or "")
            if m:
                pacer.observe_requested(len(prompt), int(m.group(1)))
            wait = _groq_retry_after(resp)
            if _is_daily_quota(resp, wait):
                mark_quota_exhausted(model_id, wait)
                return None, waited
            pacer.back_off(wait + 0.5)  # holds every other caller of this model too
            continue  # the next reserve() makes this call wait out retry-after
        if resp.status_code == 400 and opts and any(k in resp.text for k in opts):
            opts = {}  # this model rejects a reasoning option; retry without it
            continue
        return resp, waited
    return resp, waited


def _generate_groq(prompt: str, tag: str) -> GenerationResult:
    full_prompt = f"{prompt}\n\n{FACT_DISCIPLINE}"
    retries = 0
    waited = 0.0
    for attempt in range(2):
        try:
            resp, w = _groq_post(_groq_id(tag), full_prompt)
            waited += w
            if resp is None:
                break  # quota exhausted: a second try would only wait again
            if resp.status_code == 200:
                body = resp.json()
                text = _THINK_RE.sub("", body["choices"][0]["message"].get("content") or "").strip()
                if text:
                    usage = body.get("usage") or {}
                    details = usage.get("completion_tokens_details") or {}
                    return GenerationResult(text=text, ok=True, transport_retries=retries,
                                            eval_count=int(usage.get("completion_tokens") or 0),
                                            eval_seconds=float(usage.get("completion_time") or 0.0),
                                            prompt_tokens=int(usage.get("prompt_tokens") or 0),
                                            reasoning_tokens=int(details.get("reasoning_tokens") or 0),
                                            rate_limit_wait_s=round(waited, 2))
        except Exception:
            pass
        if attempt == 0:
            retries += 1
    return GenerationResult(text="", ok=False, transport_retries=retries, rate_limit_wait_s=round(waited, 2))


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
                                        eval_count=int(eval_count), eval_seconds=eval_ns / 1e9,
                                        prompt_tokens=int(_field(response, "prompt_eval_count") or 0))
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


def _usage(*results: GenerationResult) -> dict:
    return {"prompt_tokens": sum(r.prompt_tokens for r in results),
            "completion_tokens": sum(r.eval_count for r in results),
            "reasoning_tokens": sum(r.reasoning_tokens for r in results),
            "rate_limit_wait_s": round(sum(r.rate_limit_wait_s for r in results), 2)}


def generate_checked(prompt: str, facts: dict, model: str | None = None,
                     figures: Optional[list] = None, labels: Optional[list[str]] = None,
                     first: Optional[GenerationResult] = None) -> CheckedResult:
    """generate(), then fact-check against `facts` and ground every number against the
    record's `figures` (numbers inside the record's `labels`, i.e. names, are exempt).
    On a violation, re-prompt once with the violation list.

    `first` is a draft already written for this prompt (one section of a grouped call): it
    is checked exactly like a fresh draft, and a failing one gets the same single re-prompt
    with this section's own prompt. The grouped call's usage is counted by the caller."""
    started = time.perf_counter()
    counted: list[GenerationResult] = []
    if first is None:
        first = generate(prompt, model)
        counted.append(first)

    def done(**kw) -> CheckedResult:
        return CheckedResult(**kw, **_usage(*counted), seconds=round(time.perf_counter() - started, 2))

    if not first.ok:
        return done(text="", passed=False, attempts=1, violations=[NO_OUTPUT],
                    first_violations=[NO_OUTPUT], retries=first.transport_retries)
    violations, grounding = guard.evaluate(first.text, facts, figures, labels)
    if not violations:
        return done(text=first.text, passed=True, attempts=1, grounding=grounding,
                    retries=first.transport_retries, tokens_per_second=first.tokens_per_second)

    retry_prompt = RETRY_PREFIX.format(violations="\n".join(f"- {v}" for v in violations)) + prompt
    second = generate(retry_prompt, model)
    counted.append(second)
    retries = first.transport_retries + second.transport_retries + 1
    if not second.ok:
        return done(text=first.text, passed=False, attempts=2, violations=violations + [NO_OUTPUT],
                    first_violations=violations, grounding=grounding, retries=retries,
                    tokens_per_second=first.tokens_per_second)
    retry_violations, retry_grounding = guard.evaluate(second.text, facts, figures, labels)
    return done(
        text=second.text, passed=not retry_violations, attempts=2, violations=retry_violations,
        first_violations=violations, grounding=retry_grounding, retries=retries,
        tokens_per_second=second.tokens_per_second or first.tokens_per_second,
    )
