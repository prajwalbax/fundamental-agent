"""Model resolution and digest pinning.

Narration models are Groq models ("groq:<id>", the default) or local Ollama tags. Design
rules: a local model never runs from an unpinned tag (cloud models can't be pinned), and a
model is never replaced by a different one without the manifest saying so.

The one allowed replacement is the configured fallback: when the *default* primary model
can't be used, the run uses `settings.fallback_model` (a local Ollama tag) for every
section and records why in the manifest. A model chosen with --model or
--interpretive-model never falls back, and --no-model-fallback turns the fallback off.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from agent.config import settings
from agent.contracts.manifest import ModelPin
from agent.llm import client


class ModelError(Exception):
    pass


@dataclass
class ResolvedModels:
    base: str
    interpretive: str
    pins: list[ModelPin] = field(default_factory=list)
    fallback_used: bool = False
    fallback_reason: Optional[str] = None
    # True when these are the configured primary models and a fallback is permitted, so the
    # orchestrator may switch to the fallback if the primary stops answering mid-run.
    can_fallback: bool = False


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
             installed: Optional[dict[str, str]] = None) -> ResolvedModels:
    """The configured local fallback model for every section, with the reason recorded."""
    tag = settings.fallback_model
    problems, installed = _unavailable([tag], installed)
    if problems:
        raise ModelError(f"The primary model could not be used ({reason}) and the fallback "
                         f"model '{tag}' could not be used either. " + " ".join(problems))
    try:
        pins = _pin(tag, tag, installed, allow_unpinned)
    except ModelError as e:
        raise ModelError(f"The primary model could not be used ({reason}) and the fallback "
                         f"model '{tag}' failed its check. {e}") from e
    return ResolvedModels(base=tag, interpretive=tag, pins=pins, fallback_used=True,
                          fallback_reason=reason, can_fallback=False)


def resolve(model: Optional[str] = None, interpretive_model: Optional[str] = None,
            allow_fallback: bool = True, allow_unpinned: bool = False,
            installed: Optional[dict[str, str]] = None) -> ResolvedModels:
    explicit = model is not None or interpretive_model is not None
    base = model or settings.primary_model
    interp = interpretive_model or settings.primary_interpretive_model or base
    can_fallback = allow_fallback and not explicit and settings.fallback_model not in (base, interp)

    problems, installed = _unavailable(list(dict.fromkeys([base, interp])), installed)
    if problems:
        if not can_fallback:
            raise ModelError(" ".join(problems))
        return fallback(" ".join(problems), allow_unpinned, installed or None)
    return ResolvedModels(base=base, interpretive=interp, pins=_pin(base, interp, installed, allow_unpinned),
                          can_fallback=can_fallback)
