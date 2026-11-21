# Fundamentals Agent

A local CLI that runs a real company through the same six-step fundamental-analysis
method as [The Fundamentals Lab](../) teaching artifact — business model, moat,
financial trends, red/green flags, valuation, verdict — using free `yfinance` data
and a locally-run Ollama model for the narrative, so no data leaves your machine
and there's no API cost.

**Design principle:** the LLM never invents a number. Every financial figure,
ratio, and flag is computed in plain Python first; the LLM is only ever handed
already-computed facts and asked to interpret them.

## Setup

1. Install [Ollama](https://ollama.com) and pull a model:
   ```bash
   ollama pull qwen3.5:4b
   ```
   The business, moat and verdict stages use a larger model, `llama3.1:8b-instruct-q4_K_M` by
   default (`ollama pull llama3.1:8b-instruct-q4_K_M`); if it isn't pulled they fall
   back to the base model. Override per run with `--interpretive-model`.

2. Make sure Ollama is running (`ollama serve`, or it's already running as a service).

3. Install Python dependencies:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

4. Copy `.env.example` to `.env` and adjust if your model name or Ollama host differs.
   Also set `SEC_USER_AGENT` to something identifying you/your app with a contact
   email — SEC EDGAR (used for segment data) requires this on every request.

## Usage

```bash
python -m agent AAPL
python -m agent AAPL --model llama3.1:8b-instruct-q4_K_M
python -m agent AAPL --no-browser
python -m agent AAPL --no-llm          # raw computed facts only, no Ollama needed
python -m agent AAPL --pdf             # also export reports/<TICKER>_<date>.pdf
```

Each run prints a Markdown report to the terminal and writes an interactive HTML
report (same visual style as the Fundamentals Lab — real charts, not text) to
`reports/<TICKER>_<date>.html`, opened in your browser automatically.

## What's new since the first pass

An external review of early AAPL/TSLA reports found real problems — fundamentals
only as fresh as the last fiscal year while the P/E used TTM earnings, no segment
breakdown so the business/moat stages couldn't say anything about Apple's
iPhone/Services split or Tesla's Automotive/Energy split, misleading metrics
(Altman Z-score on mega-caps, a leverage ratio that ignored net cash, a Piotroski
score mislabeled "perfect"), and a small local LLM that mislabeled actual fiscal
years as "projected" and reversed the payback-years valuation logic. All of that
is addressed now:

- **TTM alongside fiscal years** (`agent/data/fetch.py`, summed from the last 4
  reported quarters), so the P/E and the fundamentals cover the same period.
- **Segment revenue**, pulled from the company's own latest 10-K inline-XBRL
  filing on SEC EDGAR (`agent/data/segments.py`) — e.g. Apple's iPhone vs.
  Services split. Best-effort: if SEC parsing fails for a filer, the report says
  "segment split unavailable" rather than guessing.
- **Net debt** (not gross debt) drives the leverage flag, so a net-cash company
  isn't flagged as over-leveraged.
- **Altman Z-score is suppressed** (with a stated reason) for financial-sector
  companies and mega-caps, where the formula's market-cap term makes it circular.
- **Piotroski is reported as "X/9 (N not evaluable)"**, never implied to be
  perfect when criteria are missing.
- **Reverse DCF, historical P/E range, and peer P/E** (`agent/analysis/valuation.py`)
  sit alongside the fixed-zone gauge, answering "what growth does this price
  need" rather than only "years to earn it back if nothing grew."
- **Narration is fact-checked** (`agent/llm/guard.py`) against the same computed
  facts it was given — catching a model calling an actual year "projected," an
  incomplete score "perfect," or a number that isn't in the facts — with one
  retry, then a withheld placeholder, rather than showing an unverified claim.

## Limitations, honestly

- **Data source**: Yahoo Finance via `yfinance`. Free and broad, but not the
  official source — always check a number that matters against the company's
  own 10-K/10-Q on SEC EDGAR before acting on it.
- **Peer comparison**: only shown when Yahoo's industry list yields at least 4
  companies with a usable P/E. For mega-caps it often doesn't (Apple's list is
  mostly small consumer-electronics makers), so the gauge falls back to fixed
  broad-market zones and the report says so.
- **Reverse DCF**: a simple 10-year model whose answer depends heavily on the
  discount rate and terminal growth (the terminal value is usually ~2/3 of the
  result) — read the sensitivity grid, not just the headline number.
- **Segment data**: read from the 10-K's XBRL and checked against the filing's
  reported revenue. If a filer's segment members don't add up, the report
  flags the split as approximate; some filers don't tag a usable segment axis
  at all, in which case it's absent.
- **Piotroski F-score**: computed out of 8 of the standard 9 criteria — the
  "no new shares issued" check needs multi-year shares-outstanding history
  that this data source doesn't provide, so it's left out rather than faked.
- **Narration fact-check**: catches mislabeled periods, overstated scores,
  advice language, contradicted directions, mislabeled CAGRs and numbers absent
  from the given facts. It can't catch a real number attached to the wrong
  label (e.g. a revenue share described as a share of gross profit).
- **Not investment advice.** This is an educational tool that automates a
  teaching framework. It does not issue buy/sell recommendations or price
  targets, on purpose.

## Project layout

```
agent/
  config.py              # .env-driven settings
  data/
    fetch.py              # yfinance fetch (years, quarters, TTM, peer/historical P/E)
    segments.py            # SEC EDGAR 10-K inline-XBRL segment revenue
    schemas.py             # Pydantic schemas
  analysis/               # pure Python: metrics, flags, valuation (no LLM)
  llm/
    client.py              # Ollama wrapper + fact-checked generation
    guard.py                # deterministic narration fact-checking
    narrate.py              # per-section prompt filling
    prompts/                 # per-section prompt templates
  report/                 # assembles the report, renders Markdown + HTML
  __main__.py              # CLI entrypoint
tests/
  test_metrics.py, test_flags.py, test_ttm.py, test_valuation.py,
  test_guard.py, test_segments.py   # known-input/known-output + rule-trigger checks
```
