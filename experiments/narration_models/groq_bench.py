"""Same narration benchmark as bench.py, against models served by the Groq API.

Only the model call changes: agent.llm.client.generate is swapped for a Groq call that
returns the same GenerationResult, so the prompts, the FACT_DISCIPLINE suffix, the one
corrective retry and the grounding check are exactly the production ones. Results go to
groq_results.json in the same shape as results.json.

Like think=False on Ollama, hidden reasoning is requested from reasoning models and any
<think>...</think> block is removed from the answer. Rate-limit (HTTP 429) waits are
timed separately and subtracted from section and report times.

Reads GROQ_API_KEY from .env; never prints it.

    python experiments/narration_models/groq_bench.py [--models a b ...] [--tickers AAPL ...]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
from pathlib import Path

import requests
from dotenv import dotenv_values

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402  (also puts the repo root on sys.path)

from agent import golden  # noqa: E402
from agent.analysis.record import build_record  # noqa: E402
from agent.config import settings  # noqa: E402
from agent.llm import client  # noqa: E402
from agent.llm.client import FACT_DISCIPLINE, GenerationResult  # noqa: E402

OUT = Path(__file__).with_name("groq_results.json")
URL = "https://api.groq.com/openai/v1/chat/completions"

# Chat models the key can reach (from /openai/v1/models on 2026-11-22). Excluded:
# openai/gpt-oss-safeguard-20b (safety-policy classifier), meta-llama/llama-prompt-guard-2-*
# (prompt-injection classifiers), whisper-* (speech-to-text), canopylabs/orpheus-* (TTS).
CANDIDATES = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b", "allam-2-7b"]

# Per-family request options that disable or hide reasoning, the Groq analogue of think=False.
_REASONING_OPTS = {
    "openai/gpt-oss": {"reasoning_effort": "low", "include_reasoning": False},
    "qwen/": {"reasoning_effort": "none", "reasoning_format": "hidden"},
}
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_MAX_RATE_WAIT_S = 300  # a wait longer than this means a daily quota, not a per-minute one

_KEY = dotenv_values(Path(bench.ROOT) / ".env").get("GROQ_API_KEY")
_state = threading.local()


class QuotaExhausted(Exception):
    pass


def _counters() -> dict:
    if not hasattr(_state, "c"):
        _state.c = {"wait_s": 0.0, "rate_limited": 0, "errors": []}
    return _state.c


def _opts(model: str) -> dict:
    for prefix, opts in _REASONING_OPTS.items():
        if model.startswith(prefix):
            return dict(opts)
    return {}


def _retry_after(resp: requests.Response) -> float:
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


def _post(model: str, prompt: str) -> requests.Response:
    c = _counters()
    opts = _opts(model)
    for _ in range(12):
        payload = {"model": model, "messages": [{"role": "user", "content": prompt}],
                   "temperature": 0.2, "seed": settings.ollama_seed, **opts}
        resp = requests.post(URL, headers={"Authorization": f"Bearer {_KEY}"}, json=payload, timeout=180)
        if resp.status_code == 429:
            wait = _retry_after(resp)
            if wait > _MAX_RATE_WAIT_S:
                raise QuotaExhausted(f"{model}: rate limit asks for a {wait:.0f}s wait (daily quota)")
            c["rate_limited"] += 1
            c["wait_s"] += wait + 0.5
            time.sleep(wait + 0.5)
            continue
        if resp.status_code == 400 and opts and any(k in resp.text for k in opts):
            opts = {}  # this model rejects a reasoning option; retry without it
            continue
        return resp
    return resp


def groq_generate(prompt: str, model: str | None = None) -> GenerationResult:
    full_prompt = f"{prompt}\n\n{FACT_DISCIPLINE}"
    c = _counters()
    retries = 0
    for attempt in range(2):
        try:
            resp = _post(model, full_prompt)
            if resp.status_code != 200:
                c["errors"].append(f"HTTP {resp.status_code}: {resp.text[:200]}")
            else:
                body = resp.json()
                text = _THINK_RE.sub("", body["choices"][0]["message"].get("content") or "").strip()
                if text:
                    usage = body.get("usage") or {}
                    return GenerationResult(text=text, ok=True, transport_retries=retries,
                                            eval_count=int(usage.get("completion_tokens") or 0),
                                            eval_seconds=float(usage.get("completion_time") or 0.0))
                c["errors"].append("empty content")
        except QuotaExhausted:
            raise
        except Exception as e:
            c["errors"].append(f"{type(e).__name__}: {e}")
        if attempt == 0:
            retries += 1
    return GenerationResult(text="", ok=False, transport_retries=retries)


def timed_net(fn, *args):
    """bench.timed, minus any rate-limit waiting inside the call."""
    c = _counters()
    wait_before = c["wait_s"]
    start = time.perf_counter()
    result = fn(*args)
    return result, time.perf_counter() - start - (c["wait_s"] - wait_before)


def main() -> int:
    if not _KEY:
        print("GROQ_API_KEY is not set in .env")
        return 1
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*", default=None)
    ap.add_argument("--tickers", nargs="*", default=None)
    ap.add_argument("--out", default=None, help="Results file (one per process when running models in parallel).")
    args = ap.parse_args()
    global OUT
    if args.out:
        OUT = Path(args.out)

    client.generate = groq_generate  # generate_checked looks this up at call time
    bench.timed = timed_net

    tickers = args.tickers or golden.tickers()
    records = {t: build_record(golden.load_snapshot(t)) for t in tickers}
    results = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"configs": {}}
    results.update({"provider": "groq", "tickers": tickers, "seed": settings.ollama_seed})

    for model in args.models or CANDIDATES:
        entry = results["configs"].setdefault(model, {"base": model, "interpretive": model, "tickers": {}})
        entry["placement"] = {model: {"gpu_pct": "cloud", "loaded_gb": "cloud"}}
        entry["request_options"] = _opts(model)
        for t in tickers:
            if t in entry["tickers"]:
                continue
            _state.c = {"wait_s": 0.0, "rate_limited": 0, "errors": []}
            start = time.perf_counter()
            try:
                rows = bench.run_ticker(records[t], model, model)
            except QuotaExhausted as e:
                entry["stopped"] = str(e)
                print(f"  {model} {t}: stopped, {e}", flush=True)
                break
            c = _counters()
            entry["tickers"][t] = {
                "seconds": round(time.perf_counter() - start - c["wait_s"], 1),
                "rate_limit_wait_s": round(c["wait_s"], 1), "rate_limited_calls": c["rate_limited"],
                "errors": c["errors"][:10], "sections": rows,
            }
            OUT.write_text(json.dumps(results, indent=1), encoding="utf-8")
            passed = sum(r["passed"] for r in rows)
            print(f"  {model} {t}: {passed}/5 passed in {entry['tickers'][t]['seconds']}s "
                  f"(+{c['wait_s']:.0f}s rate-limit wait, {len(c['errors'])} errors)", flush=True)
        OUT.write_text(json.dumps(results, indent=1), encoding="utf-8")
    print("GROQ DONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
