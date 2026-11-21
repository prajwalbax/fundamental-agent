# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A local CLI that runs a company through a six-step fundamental-analysis method
(business model, moat, financial trends, red/green flags, valuation, verdict),
using free `yfinance` data for the numbers and a locally-run Ollama model only
for narrative prose. No data leaves the machine; no API cost.

**Core design principle: the LLM never invents a number.** Every financial
figure, ratio, and flag is computed in plain Python first (`agent/analysis/`);
the LLM (`agent/llm/`) is only ever handed already-computed facts as JSON and
asked to interpret/narrate them, never to calculate. When adding a new metric
or flag, compute it in Python and pass the result into a prompt — don't ask
the model to derive it.

## Commands

```bash
# Setup (Windows)
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# Run
python -m agent AAPL
python -m agent AAPL --model llama3.1:8b-instruct-q4_K_M
python -m agent AAPL --no-browser
python -m agent AAPL --no-llm      # raw computed facts only, no Ollama needed
python -m agent AAPL --pdf         # also export reports/<TICKER>_<date>.pdf

# Tests
pytest
pytest tests/test_metrics.py
pytest tests/test_metrics.py::test_cagr_basic
```

Ollama must be running locally (`ollama serve`) with the configured model
pulled for `--no-llm`-less runs; `.env` (copy from `.env.example`) sets
`OLLAMA_HOST` / `OLLAMA_MODEL` / `REPORTS_DIR` / `SEC_USER_AGENT` / `SEC_CACHE_DIR`
(see `agent/config.py`). `SEC_USER_AGENT` must identify you/your app with a
contact email — SEC EDGAR requires this on every request (`agent/data/segments.py`).

## Architecture

Pipeline, driven by `agent/report/builder.py: build_report()`:

1. **`agent/data/fetch.py`** — pulls raw data from `yfinance` and normalizes
   it into the Pydantic schemas in `agent/data/schemas.py` (`CompanyData`).
   yfinance's row labels for financial statement line items drift between
   versions, so every lookup (`_row`) tries a short list of known aliases and
   falls back to `None` rather than raising — one missing line item must never
   kill the whole report. Fetches the most recent 4 fiscal years *and* the
   most recent ~5 quarters, oldest-first; `_build_ttm()` sums the last 4
   quarters for flow fields (revenue, income, FCF, ...) and takes the latest
   quarter's balance for point-in-time fields (debt, cash, ...), so a TTM
   figure exists alongside the fiscal years and can be compared against a
   TTM-based P/E — returns `None` if fewer than 4 quarters are available.
   Also pulls peer trailing P/E (`yf.Industry(...).top_companies`) and a
   per-fiscal-year historical P/E (year-end close ÷ that year's diluted EPS),
   both best-effort and empty on failure. Segment data is fetched separately
   (see `agent/data/segments.py` below) and attached to `CompanyData.segments`.

2. **`agent/data/segments.py`** — business-segment revenue (e.g. Apple's
   iPhone vs. Services, Tesla's Automotive vs. Energy), which yfinance doesn't
   expose at all. Looks up the ticker's CIK, finds the latest 10-K, and parses
   the filing's own inline-XBRL document for `ProductOrServiceAxis` /
   `StatementBusinessSegmentsAxis` context dimensions on revenue facts — must
   be parsed as XML (`etree.XMLParser`), not HTML, or the namespace prefixes
   (`ix:`, `xbrli:`, `xbrldi:`) get lowercased/mangled and nothing matches.
   Each axis is an independent ~100%-of-revenue breakdown, so they're never
   pooled together (that would double the denominator); `ProductOrServiceAxis`
   is preferred when present since it speaks to the business/moat question.
   Some filers tag a coarse rollup member (e.g. "Product") alongside the finer
   members it's built from — dropped only when its value matches the sum of
   the other finer members, since a rollup with no finer breakdown (e.g.
   "Service" alone) is a real line, not a duplicate. Entirely best-effort:
   any failure anywhere in this chain returns `None` and the report says
   "segment split unavailable" rather than the whole run failing. Requires
   `SEC_USER_AGENT` in `.env`; responses are cached under `SEC_CACHE_DIR`
   (gitignored) to stay well under SEC's rate limits.

3. **`agent/analysis/`** — pure Python, no LLM, fully deterministic:
   - `metrics.py` — CAGR (plus a CAGR excluding the latest year, and a
     `growth_concentrated_in_latest_year` flag, to catch a multi-year CAGR
     that's actually being pulled up by one strong year), margins, FCF, net
     debt (total debt minus cash *and short-term investments* — never gross
     debt alone, since gross debt flags a net-cash company as over-leveraged),
     Altman Z, Piotroski F-score. Altman Z returns `None` (with
     `altman_z_note` explaining why) for financial-sector companies and for
     market caps above `ALTMAN_MARKET_CAP_CEILING` — above that size the
     formula's market-cap/liabilities term dominates the score, making it
     circular ("the market likes this stock") rather than a distress signal.
     Piotroski is always reported against the fixed 9-criteria scale, as
     `{score, evaluable, not_evaluable, max_possible}` — "no new shares
     issued" is never evaluable (needs multi-year shares-outstanding history
     yfinance doesn't provide) and `not_evaluable` must be surfaced, never
     silently dropped into a smaller denominator that reads as "perfect."
   - `flags.py` — rule-based red/green flag detection from the metrics. Each
     flag carries `durability` (0-100, how likely the trend persists) and
     `impact` (0-100, how much it should move the thesis).
   - `valuation.py` — translates raw multiples (P/E, EV/EBITDA, PEG, P/B) into
     a "years to earn it back" framing, with peer-relative gauge zones when
     peer P/E data came through (fixed broad-market zones otherwise — and
     `is_heuristic_not_sector_adjusted` must stay truthful about which one is
     in effect). `reverse_dcf_implied_growth()` bisects for the FCF growth
     rate that justifies the current market cap via `_dcf_present_value()`
     (10-year explicit forecast + Gordon-growth terminal value); flags
     implausibly high implied growth (the DCF has reached the limit of what a
     single-business model can value, e.g. Tesla's optionality beyond autos)
     rather than presenting it as a real target.

4. **`agent/llm/`** — narration only, via a local Ollama server.
   - `client.py` — thin wrapper: one retry, then a safe fallback string. A
     flaky or not-yet-pulled model degrades the report, never crashes it.
     Calls use `think=False` because reasoning models (Qwen3.x and similar)
     default to a hidden chain-of-thought that can take minutes and leave
     `content` empty for a narration task that doesn't need it.
     `generate_checked()` wraps `generate()` with the fact-check below.
   - `guard.py` — deterministic fact-check of a narration draft against the
     same facts dict it was given: catches calling an actual reported period
     "projected"/"forecasted", calling an incomplete score "perfect", buy/
     sell/price-target language, and any %/x/$ number in the text that
     doesn't match (within ~1%) a number in the flattened facts. This exists
     because a small local model makes exactly these mistakes — they're
     checkable with plain string/number matching, so they're checked rather
     than trusted.
   - `narrate.py` — fills the five per-section prompt templates in
     `agent/llm/prompts/*.md` with computed facts (as JSON) and calls
     `client.generate_checked()` with that same facts dict. Uses plain string
     replacement, not `str.format`, so a business summary containing a
     literal `{`/`}` can never break template filling. Any fact-check
     violations are collected into module-level `last_audit`, which
     `report/builder.py` reads into `report["narration_audit"]` after
     clearing it at the start of each run.
   - `builder.py` narration order is sequential, not parallel: the verdict
     stage is handed the already-written moat and flags narratives so it can
     stay consistent with them.

5. **`agent/report/`** — assembles everything `build_report()` returns into
   output:
   - `render_markdown.py` — printed to the terminal via Rich.
   - `render_html.py` — interactive HTML with inline-JS-drawn SVG charts,
     written to `reports/<TICKER>_<date>.html` and auto-opened in the browser.
   - `render_pdf.py` — drives a real Chromium engine via Playwright (pointed
     at the user's installed Chrome/Edge via `channel=`) to export the HTML
     report to PDF pixel-for-pixel, since the charts are drawn by JS at load
     time and a non-JS HTML->PDF converter would print empty chart boxes.

6. **`agent/__main__.py`** — CLI entrypoint (argparse). Forces UTF-8 on
   stdout/stderr on Windows before Rich touches them, since the legacy cp1252
   console codepage can't represent characters that show up in business
   summaries or flag text (em dashes, "x" multipliers, etc).

## Testing

All test files are known-input/known-output and rule-trigger checks against
fixture `YearFinancials`/`CompanyData` objects (and, for `test_segments.py`, a
small inline-XBRL HTML fixture) — no network calls, no LLM. `conftest.py` just
puts the repo root on `sys.path`. `lxml` and `requests` (for
`agent/data/segments.py`) must be installed into the venv, not just listed in
`requirements.txt` — `pip install -r requirements.txt` after pulling changes
that touch dependencies.
