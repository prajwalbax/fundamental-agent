"""Model resolution and digest pinning.

Narration models are Groq models ("groq:<id>", the default) or local Ollama tags. Design
rules: a local model never runs from an unpinned tag (cloud models can't be pinned), and a
model is never replaced by a different one without the manifest saying so.

The one allowed replacement is the configured fallback chain (`fallback_chain()`):
FALLBACK_MODELS (hosted Groq models, in order of preference) and then FALLBACK_MODEL (a
local Ollama tag). When the *default* primary model can't be used, at resolve time or
because it stops answering mid-run (for example its daily token quota runs out), the run
moves to the first usable model in the chain for every section and records each model
tried and why in the manifest. Each Groq model has its own daily quota, so the next one
still has its full allowance. A model chosen with --model or --interpretive-model never
falls back, and --no-model-fallback turns the chain off.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from agent.config import settings
from agent.contracts.manifest import ModelPin
from agent.llm import client


class ModelError(Exception):
    def __init__(self, message: str, tried: Optional[list[str]] = None):
        super().__init__(message)
        self.tried = list(tried or [])  # models tried before giving up, for the manifest


@dataclass
class ResolvedModels:
    base: str
    interpretive: str
    pins: list[ModelPin] = field(default_factory=list)
    fallback_used: bool = False
    fallback_reason: Optional[str] = None
    # True when a fallback is permitted and the chain has a model left after these, so the
    # orchestrator may switch if these stop answering mid-run.
    can_fallback: bool = False
    # Every model this run has used or rejected so far, in order (the manifest's models_tried).
    tried: list[str] = field(default_factory=list)


def fallback_chain() -> list[str]:
    """FALLBACK_MODELS, then FALLBACK_MODEL, without repeats or blanks."""
    hosted = [t.strip() for t in settings.fallback_models.split(",") if t.strip()]
    return list(dict.fromkeys(hosted + [settings.fallback_model.strip()]))


def _digest_matches(actual: Optional[str], pinned: str) -> bool:
    if not actual:
        return False
    actual, pinned = actual.lower().removeprefix("sha256:"), pinned.lower().removeprefix("sha256:")
    return len(pinned) >= 12 and actual.startswith(pinned)


def _expected_digest(tag: str) -> Optional[str]:
    if tag == settings.fallback_model and settings.fallback_model_digest:
        return settings.fallback_model_digest
    return None


def _unavailable(tags: list[str], installed: Optional[dict[str, str]]) -> tuple[list[str], dict[str, str]]:
    """Reasons any of `tags` can't be used right now. Ollama is only contacted when a local
    tag is in play, so a Groq run needs no Ollama server."""
    problems: list[str] = []
    for tag in tags:
        if client.is_groq(tag):
            reason = client.groq_problem(tag)
            if reason:
                problems.append(f"'{tag}': {reason}.")
            continue
        if installed is None:
            installed = client.installed_models()
        if not installed:
            problems.append(
                f"Ollama at {settings.ollama_host} is unreachable or has no models pulled. "
                "Start it with `ollama serve`, or run with --no-llm for computed facts only."
            )
            break
        if tag not in installed:
            problems.append(f"Model '{tag}' is not pulled. Run `ollama pull {tag}`.")
    return problems, installed or {}


def _pin(base: str, interp: str, installed: dict[str, str], allow_unpinned: bool) -> list[ModelPin]:
    pins: list[ModelPin] = []
    problems: list[str] = []
    for role, tag in (("base", base), ("interpretive", interp)):
        if role == "interpretive" and tag == base and pins:
            pins.append(pins[0].model_copy(update={"role": "interpretive"}))
            continue
        if client.is_groq(tag):
            pins.append(ModelPin(role=role, tag=tag))  # a hosted model has no digest to pin
            continue
        actual = installed.get(tag) or None
        expected = _expected_digest(tag)
        pins.append(ModelPin(role=role, tag=tag, digest=actual, pinned_digest=expected))
        if expected is None:
            if not allow_unpinned:
                problems.append(
                    f"'{tag}' has no pinned digest. Run `python -m agent models` and add the printed "
                    "digest line to .env, or pass --allow-unpinned for a development run."
                )
        elif not _digest_matches(actual, expected):
            problems.append(
                f"'{tag}' digest {(actual or 'unknown')[:12]} does not match the pinned {expected[:12]}. "
                "The model changed under the same tag; re-approve it with `python -m agent models`."
            )
    if problems:
        raise ModelError(" ".join(problems))
    return pins


def fallback(reason: str, allow_unpinned: bool = False,
             installed: Optional[dict[str, str]] = None,
             tried: Optional[list[str]] = None) -> ResolvedModels:
    """The first usable model in the fallback chain that hasn't been tried, for every
    section. Each candidate that can't be used adds its reason, so the manifest shows the
    whole path. Raises ModelError when none is left."""
    tried = list(tried or [])
    reasons = [reason]
    chain = [t for t in fallback_chain() if t not in tried]
    for i, tag in enumerate(chain):
        problems, installed = _unavailable([tag], installed)
        if not problems:
            try:
                pins = _pin(tag, tag, installed, allow_unpinned)
            except ModelError as e:
                problems = [str(e)]
        tried.append(tag)
        if problems:
            reasons.append(f"fallback '{tag}' unusable: " + " ".join(problems))
            continue
        return ResolvedModels(base=tag, interpretive=tag, pins=pins, fallback_used=True,
                              fallback_reason="; ".join(reasons), can_fallback=i < len(chain) - 1,
                              tried=tried)
    raise ModelError("No narration model could be used. " + "; ".join(reasons)
                     + (f". Tried: {', '.join(tried)}." if tried else ""), tried=tried)


def resolve(model: Optional[str] = None, interpretive_model: Optional[str] = None,
            allow_fallback: bool = True, allow_unpinned: bool = False,
            installed: Optional[dict[str, str]] = None) -> ResolvedModels:
    explicit = model is not None or interpretive_model is not None
    base = model or settings.primary_model
    interp = interpretive_model or settings.primary_interpretive_model or base
    primary = list(dict.fromkeys([base, interp]))
    can_fallback = allow_fallback and not explicit and any(t not in primary for t in fallback_chain())

    problems, installed = _unavailable(primary, installed)
    if problems:
        if not can_fallback:
            raise ModelError(" ".join(problems))
        return fallback(" ".join(problems), allow_unpinned, installed or None, tried=primary)
    return ResolvedModels(base=base, interpretive=interp, pins=_pin(base, interp, installed, allow_unpinned),
                          can_fallback=can_fallback, tried=primary)
