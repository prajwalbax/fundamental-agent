"""Model resolution and digest pinning.

Design rules: no model runs from an unpinned tag, and a missing model is never
silently replaced by a different one. Both can be relaxed per run, explicitly, with
--allow-unpinned / --allow-model-fallback; the manifest records that it happened.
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


def _digest_matches(actual: Optional[str], pinned: str) -> bool:
    if not actual:
        return False
    actual, pinned = actual.lower().removeprefix("sha256:"), pinned.lower().removeprefix("sha256:")
    return len(pinned) >= 12 and actual.startswith(pinned)


def _expected_digest(tag: str) -> Optional[str]:
    if tag == settings.ollama_model and settings.ollama_model_digest:
        return settings.ollama_model_digest
    if tag == settings.ollama_interpretive_model and settings.ollama_interpretive_model_digest:
        return settings.ollama_interpretive_model_digest
    return None


def resolve(model: Optional[str] = None, interpretive_model: Optional[str] = None,
            allow_fallback: bool = False, allow_unpinned: bool = False,
            installed: Optional[dict[str, str]] = None) -> ResolvedModels:
    installed = client.installed_models() if installed is None else installed
    if not installed:
        raise ModelError(
            f"Ollama at {settings.ollama_host} is unreachable or has no models pulled. "
            "Start it with `ollama serve`, or run with --no-llm for computed facts only."
        )
    base = model or settings.ollama_model
    interp = interpretive_model or settings.ollama_interpretive_model or base
    if base not in installed:
        raise ModelError(f"Base model '{base}' is not pulled. Run `ollama pull {base}`.")

    fallback_used = False
    if interp not in installed:
        if not allow_fallback:
            raise ModelError(
                f"Interpretive model '{interp}' is not pulled. Run `ollama pull {interp}`, or pass "
                f"--allow-model-fallback to use '{base}' for every stage (recorded in the manifest)."
            )
        interp, fallback_used = base, True

    pins = []
    problems = []
    for role, tag in (("base", base), ("interpretive", interp)):
        if role == "interpretive" and tag == base and pins:
            pins.append(pins[0].model_copy(update={"role": "interpretive"}))
            continue
        actual = installed.get(tag) or None
        expected = _expected_digest(tag)
        pins.append(ModelPin(role=role, tag=tag, digest=actual, pinned_digest=expected))
        if expected is None:
            if not allow_unpinned:
                problems.append(
                    f"'{tag}' has no pinned digest. Run `python -m agent models` and add the printed "
                    "digest lines to .env, or pass --allow-unpinned for a development run."
                )
        elif not _digest_matches(actual, expected):
            problems.append(
                f"'{tag}' digest {(actual or 'unknown')[:12]} does not match the pinned {expected[:12]}. "
                "The model changed under the same tag; re-approve it with `python -m agent models`."
            )
    if problems:
        raise ModelError(" ".join(problems))
    return ResolvedModels(base=base, interpretive=interp, pins=pins, fallback_used=fallback_used)
