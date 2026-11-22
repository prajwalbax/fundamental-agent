"""Turn results.json into the tables used in RESULTS.md.

    python experiments/narration_models/report.py > experiments/narration_models/tables.md
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median

RESULTS = Path(__file__).with_name("results.json")
GOLDEN = Path(__file__).resolve().parents[2] / "tests" / "golden"
SECTIONS = ("business", "moat", "flags", "valuation", "verdict")


sys.path.insert(0, str(GOLDEN.parents[1]))
from agent import golden  # noqa: E402
from agent.analysis.record import build_record  # noqa: E402
from agent.llm import guard  # noqa: E402

_RECORDS: dict = {}


def record(ticker: str):
    if ticker not in _RECORDS:
        _RECORDS[ticker] = build_record(golden.load_snapshot(ticker))
    return _RECORDS[ticker]


def cited_ids(ticker: str, text: str) -> set[str]:
    """Record figure IDs the prose traces to (same grounding check as production)."""
    g = guard.ground(text, record(ticker).figures)
    return {fid for m in g.matched for fid in m.figure_ids}


def uses_segments(ticker: str, text: str) -> bool | None:
    """Does the section cite at least one 10-K segment figure? None if the ticker has none."""
    if not record(ticker).segments:
        return None
    return any(fid.startswith("segments.") for fid in cited_ids(ticker, text))


def _rows(entry):
    for t, run in entry["tickers"].items():
        for r in run["sections"]:
            yield t, r


def only_365(r) -> bool:
    """A failed section whose only problem is the "Microsoft 365" false alarm: the 10-K segment
    is named "Microsoft Three Six Five", so a correctly written "365" doesn't trace."""
    v = r["final_violations"]
    return (not r["passed"]) and bool(v) and all("'365'" in x for x in v)


def summarize(name, entry):
    rows = [r for _, r in _rows(entry)]
    runs = entry["tickers"]
    tps = [r["tokens_per_second"] for r in rows if r["tokens_per_second"]]
    passed_rows = [r for r in rows if r["passed"]]
    seg_scores = [uses_segments(t, r["text"]) for t, r in _rows(entry)
                  if r["section"] in ("business", "moat") and r["passed"]]
    seg_scores = [s for s in seg_scores if s is not None]
    placement = entry.get("placement", {})
    gpu = "/".join(f"{p.get('gpu_pct', '?')}" + ("%" if isinstance(p.get("gpu_pct"), (int, float)) else "")
                   for p in placement.values())
    size = "/".join(f"{p.get('loaded_gb', '?')}" for p in placement.values())
    return {
        "name": name,
        "gpu": gpu, "loaded_gb": size,
        "reports": len(runs),
        "released": sum(all(r["passed"] for r in run["sections"]) for run in runs.values()),
        "released_adj": sum(all(r["passed"] or only_365(r) for r in run["sections"]) for run in runs.values()),
        "sections_passed": sum(r["passed"] for r in rows),
        "sections": len(rows),
        "first_try": sum(r["passed"] and r["attempts"] == 1 for r in rows),
        "tps": round(median(tps), 1) if tps else None,
        "median_report_s": round(median(run["seconds"] for run in runs.values()), 1) if runs else None,
        "figures_checked": sum(r["figures_checked"] for r in rows),
        "words": round(median(r["words"] for r in rows)) if rows else 0,
        # Depth: how many computed figures a released section actually cites.
        "figures_cited": round(median(r["figures_checked"] for r in passed_rows), 1) if passed_rows else 0,
        "segment_use": f"{sum(seg_scores)}/{len(seg_scores)}" if seg_scores else "—",
        "slowest_section_s": round(max(r["seconds"] for r in rows), 1) if rows else None,
    }


def load(paths: list[Path]) -> dict:
    """One results file as-is; several are merged, each config prefixed with its provider."""
    if len(paths) == 1:
        return json.loads(paths[0].read_text(encoding="utf-8"))
    merged = {"configs": {}, "tickers": []}
    for p in paths:
        d = json.loads(p.read_text(encoding="utf-8"))
        provider = d.get("provider", "ollama")
        merged["tickers"] = merged["tickers"] or d.get("tickers", [])
        for name, entry in d["configs"].items():
            merged["configs"][f"{provider} · {name}"] = entry
    return merged


def main() -> int:
    # --after-fix: results from after the Microsoft 365 guard fix, so the column that
    # ignores that false alarm no longer applies (a remaining "365" is a real catch).
    after_fix = "--after-fix" in sys.argv
    paths = [Path(a) for a in sys.argv[1:] if not a.startswith("--")] or [RESULTS]
    data = load(paths)
    configs = {n: e for n, e in data["configs"].items() if e.get("tickers") and not e.get("skipped")}
    summaries = sorted((summarize(n, e) for n, e in configs.items()),
                       key=lambda s: (-s["released"], -s["sections_passed"], s["median_report_s"] or 1e9))
    out = []
    adj_head = "" if after_fix else " Released, ignoring the Microsoft 365 false alarm |"
    out.append("## Summary (ranked by reports released, then sections passed, then speed)\n")
    out.append("| Rank | Configuration | GPU share | Loaded GB | Reports released |" + adj_head +
               " Sections passed | Passed first try | Median tok/s | Median s/report | Median words/section |")
    out.append("|---|---|---|---|---|" + ("" if after_fix else "---|") + "---|---|---|---|---|")
    for i, s in enumerate(summaries, 1):
        adj = "" if after_fix else f"{s['released_adj']}/{s['reports']} | "
        out.append(f"| {i} | `{s['name']}` | {s['gpu']} | {s['loaded_gb']} | {s['released']}/{s['reports']} | "
                   f"{adj}"
                   f"{s['sections_passed']}/{s['sections']} | {s['first_try']}/{s['sections']} | {s['tps']} | "
                   f"{s['median_report_s']} | {s['words']} |")

    out.append("\n## Depth and stability\n")
    out.append("| Configuration | Median figures cited per released section | Business/moat sections citing a 10-K segment figure | Slowest single section (s) |")
    out.append("|---|---|---|---|")
    for s in summaries:
        out.append(f"| `{s['name']}` | {s['figures_cited']} | {s['segment_use']} | {s['slowest_section_s']} |")

    out.append("\n## Sections passed, by section (out of reports run)\n")
    out.append("| Configuration | " + " | ".join(SECTIONS) + " |")
    out.append("|---|" + "---|" * len(SECTIONS))
    for s in summaries:
        e = configs[s["name"]]
        cells = []
        for sec in SECTIONS:
            rs = [r for _, r in _rows(e) if r["section"] == sec]
            cells.append(f"{sum(r['passed'] for r in rs)}/{len(rs)}")
        out.append(f"| `{s['name']}` | " + " | ".join(cells) + " |")

    out.append("\n## Why sections failed (final attempt, count of failed sections per reason)\n")
    reasons = sorted({c for e in configs.values() for _, r in _rows(e) for c in r["final_categories"]})
    if reasons:
        out.append("| Configuration | " + " | ".join(reasons) + " |")
        out.append("|---|" + "---|" * len(reasons))
        for s in summaries:
            c = Counter(cat for _, r in _rows(configs[s["name"]]) if not r["passed"] for cat in r["final_categories"])
            out.append(f"| `{s['name']}` | " + " | ".join(str(c.get(x, 0)) for x in reasons) + " |")

    out.append("\n## First-draft problems (count of sections per reason, before the corrective retry)\n")
    reasons = sorted({c for e in configs.values() for _, r in _rows(e) for c in r["first_draft_categories"]})
    if reasons:
        out.append("| Configuration | " + " | ".join(reasons) + " |")
        out.append("|---|" + "---|" * len(reasons))
        for s in summaries:
            c = Counter(cat for _, r in _rows(configs[s["name"]]) for cat in r["first_draft_categories"])
            out.append(f"| `{s['name']}` | " + " | ".join(str(c.get(x, 0)) for x in reasons) + " |")

    out.append("\n## Per ticker (sections passed / seconds)\n")
    tickers = data.get("tickers", [])
    out.append("| Configuration | " + " | ".join(tickers) + " |")
    out.append("|---|" + "---|" * len(tickers))
    for s in summaries:
        e = configs[s["name"]]
        cells = []
        for t in tickers:
            run = e["tickers"].get(t)
            cells.append("—" if not run else f"{sum(r['passed'] for r in run['sections'])}/5 · {run['seconds']}s")
        out.append(f"| `{s['name']}` | " + " | ".join(cells) + " |")

    skipped = {n: e["skipped"] for n, e in data["configs"].items() if e.get("skipped")}
    if skipped:
        out.append("\n## Not run\n")
        for n, why in skipped.items():
            out.append(f"- `{n}`: {why}")
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
