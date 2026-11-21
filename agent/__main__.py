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

from agent.config import settings
from agent.data.fetch import TickerNotFoundError
from agent.llm.client import is_available
from agent.report.builder import build_report
from agent.report.render_html import render_html
from agent.report.render_markdown import render_markdown
from agent.report.render_pdf import render_pdf

console = Console()


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m agent", description="Local fundamental-analysis agent.")
    parser.add_argument("ticker", help="Stock ticker, e.g. AAPL")
    parser.add_argument("--no-browser", action="store_true", help="Don't auto-open the HTML report.")
    parser.add_argument("--pdf", action="store_true", help="Also export the HTML report to PDF.")
    parser.add_argument("--no-llm", action="store_true", help="Skip Ollama narration; print raw computed facts only.")
    parser.add_argument("--model", default=None, help="Override the Ollama model for this run.")
    parser.add_argument("--interpretive-model", default=None,
                        help="Override the larger Ollama model used for the business, moat and verdict stages.")
    args = parser.parse_args()

    use_llm = not args.no_llm
    if use_llm and not is_available():
        console.print(
            "[yellow]Warning:[/yellow] couldn't reach Ollama at "
            f"[bold]{settings.ollama_host}[/bold]. Is `ollama serve` running, and is the model pulled? "
            "Continuing with raw facts only (narrative sections will say so).\n"
        )

    console.print(f"[bold]Fetching and analyzing {args.ticker.upper()}...[/bold]")
    try:
        report = build_report(args.ticker, model=args.model, use_llm=use_llm,
                              interpretive_model=args.interpretive_model)
    except TickerNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        return 1

    console.print(Markdown(render_markdown(report)))

    reports_dir = Path(settings.reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_path = reports_dir / f"{report['profile'].ticker}_{report['generated_at'].split(' ')[0]}.html"
    out_path.write_text(render_html(report), encoding="utf-8")
    console.print(f"\n[bold green]HTML report written to[/bold green] {out_path}")

    if args.pdf:
        pdf_path = out_path.with_suffix(".pdf")
        try:
            render_pdf(out_path, pdf_path)
            console.print(f"[bold green]PDF report written to[/bold green] {pdf_path}")
        except Exception as e:
            console.print(f"[red]PDF export failed:[/red] {e}")

    if not args.no_browser:
        webbrowser.open(out_path.resolve().as_uri())

    return 0


if __name__ == "__main__":
    sys.exit(main())
