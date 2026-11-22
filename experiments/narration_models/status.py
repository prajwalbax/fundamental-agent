"""One-line progress per model for the rerun, from the results files on disk."""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLLAMA_ORDER = ["llama3.2:3b", "phi4-mini", "gemma3:4b", "qwen3.5:4b", "llama3.1:8b-instruct-q4_K_M",
                "qwen3.5:4b + llama3.1:8b-instruct-q4_K_M", "qwen3:4b"]
OLLAMA_TOTAL = {"qwen3:4b": 1}
GROQ_PARTS = {"gpt-oss-120b": "groq_part_gpt-oss-120b.json", "gpt-oss-20b": "groq_part_gpt-oss-20b.json",
              "qwen3.8-27b": "groq_part_qwen3.8-27b.json", "allam-2-7b": "groq_part_allam-2-7b.json"}
SHORT = {"llama3.1:8b-instruct-q4_K_M": "llama3.1:8b", "qwen3.5:4b + llama3.1:8b-instruct-q4_K_M": "prod pair"}


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _cell(entry: dict, total: int) -> str:
    runs = (entry or {}).get("tickers", {})
    if not runs:
        return f"0/{total}"
    passed = sum(r["passed"] for run in runs.values() for r in run["sections"])
    return f"{len(runs)}/{total} ({passed}/{5 * len(runs)} sec)"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ollama = _read(HERE / "results.json").get("configs", {})
    o = ", ".join(f"{SHORT.get(m, m)} {_cell(ollama.get(m), OLLAMA_TOTAL.get(m, 4))}" for m in OLLAMA_ORDER)
    g = ", ".join(f"{name} {_cell(next(iter(_read(HERE / f).get('configs', {}).values()), {}), 4)}"
                  for name, f in GROQ_PARTS.items())
    print(f"{datetime.now():%H:%M} | OLLAMA: {o} || GROQ: {g}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
