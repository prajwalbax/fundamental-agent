"""Before/after table: first-round results (v1/) against the rerun after the guard and
context-size fixes.

    python experiments/narration_models/compare.py > experiments/narration_models/tables_compare.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
PAIRS = (("ollama", "results.json"), ("groq", "groq_results.json"))


def stats(entry: dict) -> dict:
    runs = entry.get("tickers", {})
    rows = [r for run in runs.values() for r in run["sections"]]
    return {
        "reports": len(runs),
        "released": sum(all(r["passed"] for r in run["sections"]) for run in runs.values()),
        "passed": sum(r["passed"] for r in rows),
        "sections": len(rows),
        "first_try": sum(r["passed"] and r["attempts"] == 1 for r in rows),
        "median_s": round(median(run["seconds"] for run in runs.values()), 1) if runs else None,
    }


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    print("| Provider | Configuration | Reports released (before → after) | Sections passed (before → after) "
          "| Passed first try (before → after) | Median s/report (before → after) |")
    print("|---|---|---|---|---|---|")
    for provider, name in PAIRS:
        before = json.loads((HERE / "v1" / name).read_text(encoding="utf-8"))["configs"]
        after_path = HERE / name
        after = json.loads(after_path.read_text(encoding="utf-8"))["configs"] if after_path.exists() else {}
        for config in before:
            b, a = stats(before[config]), stats(after.get(config, {}))
            if not b["reports"]:
                continue
            if after.get(config, {}).get("skipped"):
                print(f"| {provider} | `{config}` | {b['released']}/{b['reports']} → dropped | "
                      f"{b['passed']}/{b['sections']} → {a['passed']}/{a['sections']} (partial) | "
                      f"{b['first_try']}/{b['sections']} → {a['first_try']}/{a['sections']} (partial) | "
                      f"{b['median_s']} → {a['median_s']} (partial) |")
                continue
            print(f"| {provider} | `{config}` | {b['released']}/{b['reports']} → {a['released']}/{a['reports']} | "
                  f"{b['passed']}/{b['sections']} → {a['passed']}/{a['sections']} | "
                  f"{b['first_try']}/{b['sections']} → {a['first_try']}/{a['sections']} | "
                  f"{b['median_s']} → {a['median_s']} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
