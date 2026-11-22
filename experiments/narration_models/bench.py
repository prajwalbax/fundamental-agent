"""Narration benchmark: run agent/llm/narrate.py with every candidate Ollama model on the
golden-set analysis records and record grounding, retries, speed and GPU placement.

Each model is tested as a single-model configuration (it writes all five sections), plus
the current production configuration (qwen3.5:4b base + llama3.1:8b interpretive).
Inputs are the frozen golden snapshots in tests/golden/, so every model sees identical
records. Results are appended to results.json after each (config, ticker), so a rerun
resumes where it stopped.

    python experiments/narration_models/bench.py [--models a b ...] [--tickers AAPL ...]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import ollama  # noqa: E402

from agent import golden  # noqa: E402
from agent.analysis.record import build_record  # noqa: E402
from agent.config import settings  # noqa: E402
from agent.llm import narrate  # noqa: E402
from agent.llm.client import CheckedResult  # noqa: E402

OUT = Path(__file__).with_name("results.json")

# Scope chosen by the user: four new small models, plus the two already-pulled models
# and the production pair as the baseline. mistral:7b, qwen2.5:7b, qwen3:8b,
# granite3.3:8b, deepseek-r1:8b and qwen3.5:9b fit the hardware but were dropped to
# save download time (~3.5 MB/s).
CANDIDATES = [
    "llama3.2:3b", "phi4-mini", "qwen3:4b", "gemma3:4b",
    "qwen3.5:4b", "llama3.1:8b-instruct-q4_K_M",
]
PRODUCTION = ("qwen3.5:4b", "llama3.1:8b-instruct-q4_K_M")

_CATEGORIES = (
    ("ungrounded number", "doesn't trace"),
    ("ungrounded number", "doesn't match any given fact"),
    ("period called projected", "calls a reported period"),
    ("overstated score", "overstates a score"),
    ("advice language", "investment-advice"),
    ("refusal", "refuses to answer"),
    ("payback framing", "payback-years"),
    ("direction contradicts numbers", "direction word"),
    ("mislabeled CAGR", "labels"),
    ("field names quoted", "internal field names"),
    ("segments claimed missing", "segment mix is unavailable"),
    ("no output", "Model returned no output"),
)


def category(violation: str) -> str:
    for name, needle in _CATEGORIES:
        if needle in violation:
            return name
    return "other"


def client() -> ollama.Client:
    return ollama.Client(host=settings.ollama_host)


def unload_all() -> None:
    c = client()
    try:
        for m in c.ps().models:
            c.generate(model=m.model, prompt="", keep_alive=0)
    except Exception:
        pass


def warm(model: str) -> dict:
    """Load the model once, outside the timed runs, and read its CPU/GPU placement."""
    c = client()
    start = time.perf_counter()
    error = None
    try:
        # Same num_ctx as production calls, or Ollama reloads the model on the first real
        # call and the placement read here is for the wrong context size.
        c.chat(model=model, messages=[{"role": "user", "content": "Reply with the word ok."}],
               options={"temperature": 0, "seed": settings.ollama_seed, "num_ctx": settings.ollama_num_ctx},
               think=False)
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
    load_s = round(time.perf_counter() - start, 2)
    placement = {}
    try:
        for m in c.ps().models:
            if m.model.removesuffix(":latest") == model.removesuffix(":latest"):
                size, vram = m.size or 0, m.size_vram or 0
                placement = {"loaded_gb": round(size / 1e9, 2), "vram_gb": round(vram / 1e9, 2),
                             "gpu_pct": round(100 * vram / size) if size else None}
    except Exception:
        pass
    return {"load_seconds": load_s, "warm_error": error, **placement}


def section_row(name: str, model: str, r: CheckedResult, seconds: float) -> dict:
    g = r.grounding
    return {
        "section": name, "model": model, "passed": r.passed, "attempts": r.attempts,
        "seconds": round(seconds, 2), "tokens_per_second": r.tokens_per_second,
        "figures_checked": g.checked if g else 0, "figures_unmatched": len(g.unmatched) if g else 0,
        "first_draft_violations": r.first_violations, "final_violations": r.violations,
        "first_draft_categories": sorted({category(v) for v in r.first_violations}),
        "final_categories": sorted({category(v) for v in r.violations}),
        "words": len(r.text.split()), "text": r.text,
    }


def timed(fn, *args):
    start = time.perf_counter()
    result = fn(*args)
    return result, time.perf_counter() - start


def run_ticker(record, base: str, interp: str) -> list[dict]:
    """Same order and model assignment as narrate.narrate_all, with each call timed."""
    moat, t_moat = timed(narrate.narrate_moat, record, interp)
    flags, t_flags = timed(narrate.narrate_flags, record, base)
    business, t_bus = timed(narrate.narrate_business, record, interp)
    valuation, t_val = timed(narrate.narrate_valuation, record, base)
    verdict, t_ver = timed(narrate.narrate_verdict, record, moat, flags, interp)
    return [
        section_row("business", interp, business, t_bus),
        section_row("moat", interp, moat, t_moat),
        section_row("flags", base, flags, t_flags),
        section_row("valuation", base, valuation, t_val),
        section_row("verdict", interp, verdict, t_ver),
    ]


def load_results() -> dict:
    return json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"configs": {}}


def save(results: dict) -> None:
    OUT.write_text(json.dumps(results, indent=1), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*", default=None)
    ap.add_argument("--tickers", nargs="*", default=None)
    ap.add_argument("--skip-production", action="store_true")
    args = ap.parse_args()

    installed = {m.model for m in client().list().models}
    # "phi4-mini" is listed as "phi4-mini:latest"; accept either spelling.
    installed |= {name.removesuffix(":latest") for name in installed}
    tickers = args.tickers or golden.tickers()
    records = {t: build_record(golden.load_snapshot(t)) for t in tickers}

    configs = [(m, m) for m in (args.models or CANDIDATES)]
    if not args.skip_production:
        configs.append(PRODUCTION)

    results = load_results()
    results["tickers"] = tickers
    results["ollama_host"] = settings.ollama_host
    results["seed"] = settings.ollama_seed
    for base, interp in configs:
        name = base if base == interp else f"{base} + {interp}"
        missing = [m for m in {base, interp} if m not in installed]
        entry = results["configs"].setdefault(name, {"base": base, "interpretive": interp, "tickers": {}})
        if missing:
            entry["skipped"] = f"not pulled: {', '.join(missing)}"
            save(results)
            print(f"skip {name}: not pulled", flush=True)
            continue
        entry.pop("skipped", None)
        if all(t in entry["tickers"] for t in tickers):
            print(f"done already: {name}", flush=True)
            continue
        unload_all()
        entry["placement"] = {m: warm(m) for m in dict.fromkeys((interp, base))}
        print(f"{name}: placement {entry['placement']}", flush=True)
        for t in tickers:
            if t in entry["tickers"]:
                continue
            start = time.perf_counter()
            rows = run_ticker(records[t], base, interp)
            entry["tickers"][t] = {"seconds": round(time.perf_counter() - start, 1), "sections": rows}
            save(results)
            passed = sum(r["passed"] for r in rows)
            print(f"  {t}: {passed}/5 passed in {entry['tickers'][t]['seconds']}s", flush=True)
    unload_all()
    return 0


if __name__ == "__main__":
    sys.exit(main())
