from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path

# Windows' legacy console codepage (cp1252) can't represent arbitrary Unicode that
# may show up in a company's own business summary or in our own flag text (em
# dashes, "x" multipliers, etc). Force UTF-8 with a safe fallback before Rich
# ever touches stdout, rather than hunting every character that might appear.
if sys.platform == "win32":
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

from rich.console import Console
from rich.markdown import Markdown
from rich.table import Table

from agent.config import settings
from agent.report.themes import THEMES as THEME_NAMES

console = Console()

COMMANDS = ("batch", "regenerate", "golden", "runs", "prune", "models", "schemas", "themes", "serve")


def _add_run_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--no-pdf", action="store_true", help="Skip the PDF export (MD and HTML are always written).")
    p.add_argument("--pdf", action="store_true", help=argparse.SUPPRESS)  # PDF is now the default; kept for old scripts
    p.add_argument("--no-llm", action="store_true", help="Skip narration; computed facts only.")
    p.add_argument("--model", default=None,
                   help="Narration model for this run: groq:<id> or an Ollama tag. Never falls back.")
    p.add_argument("--interpretive-model", default=None,
                   help="Separate model for the business, moat and verdict stages (default: same as --model).")
    p.add_argument("--refresh", action="store_true", help="Ignore a cached snapshot younger than SNAPSHOT_TTL_HOURS.")
    p.add_argument("--theme", default=None, choices=sorted(THEME_NAMES),
                   help="Look of the HTML/PDF report (default: REPORT_THEME). Compare them with `python -m agent themes`.")
    p.add_argument("--no-model-fallback", action="store_true",
                   help="Fail instead of switching to the local fallback model when the primary is unusable.")
    p.add_argument("--allow-unpinned", action="store_true",
                   help="Run models with no pinned digest in .env (development only; recorded in the manifest).")


def _options(args, ticker: str):
    from agent.orchestrator import RunOptions

    return RunOptions(
        ticker=ticker, use_llm=not args.no_llm, model=args.model, interpretive_model=args.interpretive_model,
        pdf=not args.no_pdf, refresh=args.refresh, allow_model_fallback=not args.no_model_fallback,
        allow_unpinned=args.allow_unpinned, theme=args.theme,
    )


def _print_outcome(result) -> None:
    m = result.manifest
    colour = {"ok": "green", "held": "yellow", "failed": "red"}[m.status]
    console.print(f"\n[bold {colour}]{m.status.upper()}[/bold {colour}] run {m.run_id}")
    if m.status_reason:
        console.print(f"  {m.status_reason}")
    if m.validator and m.validator.sections:
        console.print(f"  Grounding: {m.validator.figures_checked} figures checked, {m.validator.figures_failed} unmatched")
        secs = m.validator.sections
        narrate_s = next((st.seconds for st in m.stages if st.name == "narrate"), None)
        console.print(f"  Narration: {narrate_s}s, {sum(s.prompt_tokens or 0 for s in secs):,} prompt tokens, "
                      f"{sum(s.completion_tokens or 0 for s in secs):,} output tokens, "
                      f"{sum(s.rate_limit_wait_s or 0 for s in secs):.0f}s waiting on rate limits"
                      + (f", {sum(s.reasoning_tokens or 0 for s in secs):,} reasoning tokens (should be 0)"
                         if any(s.reasoning_tokens for s in secs) else ""))
    for label, path in result.outputs.items():
        console.print(f"  {label}: {path}")
    if result.run_dir:
        console.print(f"  manifest: {result.run_dir / 'manifest.json'}")


def cmd_run(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent", description="fundanalyst.in: fundamental analysis of a listed company in eleven questions.",
                                     epilog="Other commands: " + ", ".join(COMMANDS) + " (run `python -m agent <command> -h`).")
    parser.add_argument("ticker", help="Stock ticker, e.g. AAPL")
    parser.add_argument("--no-browser", action="store_true", help="Don't auto-open the HTML report.")
    _add_run_flags(parser)
    args = parser.parse_args(argv)

    from agent.orchestrator import run
    from agent.report.render_markdown import render_markdown

    console.print(f"[bold]Fetching and analyzing {args.ticker.upper()}...[/bold]")
    result = run(_options(args, args.ticker))
    if result.report is not None and result.status == "ok":
        console.print(Markdown(render_markdown(result.report)))
    _print_outcome(result)
    if result.status == "ok" and not args.no_browser and "html" in result.outputs:
        webbrowser.open(result.outputs["html"].resolve().as_uri())
    return {"ok": 0, "held": 2, "failed": 1}[result.status]


def cmd_batch(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent batch", description="Run several tickers in parallel.")
    parser.add_argument("tickers", nargs="+")
    parser.add_argument("--workers", type=int, default=4, help="Parallel reports (design target: 4).")
    _add_run_flags(parser)
    args = parser.parse_args(argv)

    from concurrent.futures import ThreadPoolExecutor

    from agent.orchestrator import run

    console.print(f"[bold]Running {len(args.tickers)} tickers with {args.workers} workers...[/bold]")
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        results = list(pool.map(lambda t: run(_options(args, t)), args.tickers))
    table = Table("Ticker", "Status", "Seconds", "Figures", "Unmatched", "Reason")
    for r in results:
        m = r.manifest
        v = m.validator
        table.add_row(m.ticker, m.status, f"{sum(s.seconds for s in m.stages):.1f}",
                      str(v.figures_checked if v else 0), str(v.figures_failed if v else 0), m.status_reason or "")
    console.print(table)
    return 0 if all(r.status == "ok" for r in results) else 2


def cmd_regenerate(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent regenerate",
                                     description="Rebuild a past run from its stored snapshot and check the numbers match.")
    parser.add_argument("run_id")
    parser.add_argument("--narrate", action="store_true", help="Also re-run narration with the same model digests and prompts.")
    parser.add_argument("--pdf", action="store_true", help="Export a PDF for the re-narrated run.")
    args = parser.parse_args(argv)

    from agent.regenerate import regenerate

    r = regenerate(args.run_id, renarrate=args.narrate, pdf=args.pdf)
    if r.record_match:
        console.print(f"[green]MATCH[/green] analysis record {r.rebuilt_sha256[:12]} is identical to run {r.run_id}.")
    else:
        console.print(f"[red]MISMATCH[/red] original {(r.original_sha256 or '')[:12]} vs rebuilt {r.rebuilt_sha256[:12]}.")
        for line in r.changed_figures[:40]:
            console.print(f"  {line}")
    for p in r.version_problems:
        console.print(f"[yellow]Can't re-narrate:[/yellow] {p}")
    if r.new_run is not None:
        _print_outcome(r.new_run)
    return 0 if r.record_match and not r.version_problems else 1


def cmd_golden(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent golden", description="Golden-set regression.")
    sub = parser.add_subparsers(dest="action", required=True)
    cap = sub.add_parser("capture", help="Fetch and freeze snapshots and approved records (network).")
    cap.add_argument("tickers", nargs="+")
    for name, help_ in (("approve", "Accept the current record for a golden ticker."),
                        ("diff", "Show figure changes against the approved record.")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("tickers", nargs="*", help="Default: all golden tickers.")
    rev = sub.add_parser("review", help="Re-narrate and write review.md for a human to compare.")
    rev.add_argument("tickers", nargs="*")
    rev.add_argument("--model", default=None)
    rev.add_argument("--interpretive-model", default=None)
    rev.add_argument("--allow-unpinned", action="store_true")
    args = parser.parse_args(argv)

    from agent import golden

    targets = [t.upper() for t in args.tickers] or golden.tickers()
    if not targets:
        console.print("No golden tickers yet. Run `python -m agent golden capture AAPL MSFT ...`.")
        return 1
    code = 0
    for t in targets:
        try:
            if args.action == "capture":
                console.print(f"captured {t} -> {golden.capture(t)}")
            elif args.action == "approve":
                console.print(f"approved {t}: record {golden.approve(t).sha256[:12]}")
            elif args.action == "diff":
                changes = golden.diff(t)
                console.print(f"{t}: {'no change' if not changes else f'{len(changes)} change(s)'}")
                for c in changes[:40]:
                    console.print(f"  {c}")
                code |= bool(changes)
            else:
                console.print(f"{t}: wrote {golden.review(t, args.model, args.interpretive_model, args.allow_unpinned)}")
        except Exception as e:
            console.print(f"[red]{t}: {type(e).__name__}: {e}[/red]")
            code = 1
    return int(code)


def cmd_runs(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent runs", description="Run statistics and alert checks.")
    sub = parser.add_subparsers(dest="action", required=True)
    st = sub.add_parser("stats")
    st.add_argument("--since", default="1d", help="Window, e.g. 12h, 1d, 7d.")
    args = parser.parse_args(argv)

    from agent import ops

    unit = args.since[-1].lower()
    hours = float(args.since[:-1]) * (24 if unit == "d" else 1) if unit in "dh" else float(args.since)
    s = ops.stats(since_hours=hours)
    table = Table("Metric", "Value")
    for label, value in (
        ("Window (hours)", s.window_hours), ("Runs", s.runs), ("OK / held / failed", f"{s.ok} / {s.held} / {s.failed}"),
        ("Stale-data runs", s.stale), ("Ingestion failure rate", f"{s.ingestion_failure_rate:.0%}"),
        ("Validator failure rate", f"{s.validator_failure_rate:.0%}"),
        ("Figures checked / failed", f"{s.figures_checked} / {s.figures_failed}"),
        ("Median end-to-end (s)", s.median_total_seconds), ("Median narration (s)", s.median_narrate_seconds),
        ("Baseline narration (s)", s.baseline_narrate_seconds),
    ):
        table.add_row(label, str(value if value is not None else "—"))
    console.print(table)
    for a in s.alerts:
        console.print(f"[bold red]ALERT[/bold red] {a}")
    return 2 if s.alerts else 0


def cmd_prune(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent prune", description="Delete snapshots past retention.")
    parser.add_argument("--older-than", type=int, default=None, help=f"Days (default SNAPSHOT_RETENTION_DAYS={settings.snapshot_retention_days}).")
    parser.add_argument("--include-referenced", action="store_true",
                        help="Also delete snapshots that a kept run manifest points to (those runs become unreproducible).")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    from agent import ops

    removed = ops.prune(args.older_than, include_referenced=args.include_referenced, dry_run=args.dry_run)
    verb = "would delete" if args.dry_run else "deleted"
    console.print(f"{verb} {len(removed)} snapshot(s)")
    for p in removed:
        console.print(f"  {p}")
    return 0


def cmd_models(argv: list[str]) -> int:
    argparse.ArgumentParser(prog="python -m agent models",
                            description="Show the narration models and the .env line that pins the local fallback.").parse_args(argv)
    from agent.llm.client import groq_problem, installed_models, is_groq

    from agent.llm.models import fallback_chain

    console.print("Narration models, in the order a run tries them:")
    for i, tag in enumerate([settings.primary_model] + fallback_chain()):
        role = "primary   " if i == 0 else f"fallback {i}"
        if is_groq(tag):
            problem = groq_problem(tag)
            state = "[green]available[/green]" if problem is None else f"[red]{problem}[/red]"
        else:
            state = "local Ollama (digest below)"
        console.print(f"  {role}  {tag}  {state}")
    console.print()

    models = installed_models()
    if not models:
        console.print(f"[red]Ollama at {settings.ollama_host} is unreachable or has no models.[/red]")
        return 1
    table = Table("Model", "Digest")
    for tag, digest in sorted(models.items()):
        table.add_row(tag, digest)
    console.print(table)
    console.print("\nAdd to .env to pin the local fallback model:")
    tag = settings.fallback_model
    console.print(f"FALLBACK_MODEL_DIGEST={models[tag]}" if tag in models else f"# FALLBACK_MODEL_DIGEST: '{tag}' is not pulled")
    return 0


def cmd_schemas(argv: list[str]) -> int:
    argparse.ArgumentParser(prog="python -m agent schemas", description="Export JSON Schemas to schemas/.").parse_args(argv)
    from agent.contracts import export_schemas

    for p in export_schemas():
        console.print(f"wrote {p}")
    return 0


def cmd_themes(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m agent themes",
        description="Render a finished run in every report theme (no new fetch or narration) to pick a look.")
    parser.add_argument("run", nargs="?", default=None,
                        help="Run ID, or a ticker for its newest finished run (default: the newest finished run).")
    parser.add_argument("--only", nargs="+", choices=sorted(THEME_NAMES), help="Render just these themes.")
    parser.add_argument("--no-pdf", action="store_true", help="HTML previews only.")
    parser.add_argument("--list", action="store_true", help="List the themes and exit.")
    args = parser.parse_args(argv)

    from agent.report.preview import newest_run, render_previews

    if args.list:
        table = Table("Theme", "Name", "Look")
        for t in THEME_NAMES.values():
            table.add_row(t.name + (" (default)" if t.name == settings.report_theme else ""), t.label, t.description)
        console.print(table)
        return 0
    runs_root = Path(settings.runs_dir)
    try:
        if args.run and (runs_root / args.run / "manifest.json").exists():
            run_dir = runs_root / args.run
        else:
            run_dir = newest_run(runs_root, ticker=args.run)
    except FileNotFoundError as e:
        console.print(f"[red]{e}. Run a report first, e.g. `python -m agent AAPL`.[/red]")
        return 1
    console.print(f"[bold]Rendering {run_dir.name} in {len(args.only or THEME_NAMES)} themes...[/bold]")
    previews = render_previews(run_dir, themes=args.only, pdf=not args.no_pdf)
    table = Table("Theme", "Pages", "Raster", "File")
    for pv in previews:
        label = pv.theme + (" (default)" if pv.theme == settings.report_theme else "")
        raster = "—" if pv.raster is None else ("0" if pv.raster == 0 else f"[red]{pv.raster}[/red]")
        table.add_row(label, str(pv.pages or "—"), raster, str(pv.pdf or pv.html) + (f"  [red]{pv.error}[/red]" if pv.error else ""))
    console.print(table)
    folder = next((pv.pdf or pv.html for pv in previews), None)
    if folder is not None:
        console.print(f"Folder: {folder.parent.resolve()}")
    console.print("Set the default with REPORT_THEME in .env, or pick per run with --theme.")
    return 0 if not any(pv.error for pv in previews) else 1


def cmd_serve(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent serve",
                                     description="Start the web front end: type a request, get a report.")
    parser.add_argument("--host", default=None, help=f"Bind address (default: WEB_HOST, {settings.web_host}).")
    parser.add_argument("--port", type=int, default=None, help=f"Port (default: WEB_PORT, {settings.web_port}).")
    parser.add_argument("--no-browser", action="store_true", help="Don't open the page in the browser.")
    args = parser.parse_args(argv)
    from agent.web.server import serve

    host, port = args.host or settings.web_host, args.port or settings.web_port
    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '::') else host}:{port}"
    console.print(f"[bold]fundanalyst.in[/bold] running at [cyan]{url}[/cyan]  (Ctrl+C to stop)")
    console.print(f"Request resolver: {settings.resolver_model}, checked against Yahoo Finance search")
    if not args.no_browser:
        import threading

        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    serve(host, port)
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in COMMANDS:
        return globals()[f"cmd_{argv[0]}"](argv[1:])
    return cmd_run(argv)


if __name__ == "__main__":
    sys.exit(main())
