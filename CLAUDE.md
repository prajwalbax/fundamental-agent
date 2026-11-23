# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A local CLI that runs a company through a six-step fundamental-analysis method
(business model, moat, financial trends, red/green flags, valuation, verdict),
using free `yfinance` data for the numbers and an LLM only for narrative prose:
Groq `qwen/qwen3.8-27b` by default, with local Ollama `gemma3:4b` as the fallback.
The default path sends the analysis record (public market data plus the scraped
business summary) to Groq, which departs from the design's "no data leaves the
machine" rule and is a release-gate item in the design doc. `--model gemma3:4b` keeps
everything local.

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
python -m agent AAPL --no-pdf      # PDF is written by default
python -m agent AAPL --allow-unpinned   # dev run without model digests in .env

python -m agent batch AAPL MSFT --workers 4
python -m agent regenerate <run_id> [--narrate]
python -m agent golden capture|approve|diff|review [TICKERS]
python -m agent runs stats --since 1d
python -m agent prune [--dry-run]
python -m agent models             # prints the .env digest lines
python -m agent schemas            # re-export schemas/*.json after a contract change

# Tests
pytest
pytest tests/test_metrics.py
pytest tests/test_metrics.py::test_cagr_basic
```

`.env` (copy from `.env.example`) sets `GROQ_API_KEY` / `PRIMARY_MODEL` /
`FALLBACK_MODEL` / `FALLBACK_MODEL_DIGEST` / `OLLAMA_HOST` / `REPORTS_DIR` /
`SEC_USER_AGENT` / `SEC_CACHE_DIR` (see `agent/config.py`). `SEC_USER_AGENT`
must identify you/your app with a contact email — SEC EDGAR requires this on
every request (`agent/data/segments.py`).

Models are `groq:<id>` tags or plain Ollama tags. `PRIMARY_MODEL` (default
`groq:qwen/qwen3.8-27b`) writes all five sections. The one allowed model swap is the
configured fallback, `FALLBACK_MODEL` (default `gemma3:4b`, an Ollama tag): it replaces the
primary for the whole report when the primary can't be used at resolve time (no key, Groq
unreachable, model missing) or when it returns no output at all mid-run. A grounding
failure never triggers it. It is recorded in the manifest (`model_fallback_used`,
`model_fallback_reason`, each section's model) and printed. A model chosen with
`--model` / `--interpretive-model` never falls back, and `--no-model-fallback` turns it
off. A local model with an empty or changed digest stops the run unless
`--allow-unpinned`; a hosted model can't be pinned. Never add any other silent fallback.
Ollama is contacted only when a local model is in play.

## Architecture

`Fundamental Analysis Agent Enterprise System Design.md` is the target design; Phase 1
is implemented. Pipeline, driven by `agent/orchestrator.py: run(RunOptions)`:

0. **Orchestrator and contracts.** `run()` executes ingest → analyze → narrate+ground →
   render, times each stage and always writes `runs/<run_id>/manifest.json` (plus
   `record.json`, `narratives.json`). Run status is `ok` (all sections grounded; MD,
   HTML, PDF to `reports/<run_id>.*`), `held` (a section failed grounding twice; nothing
   in `reports/`, a review bundle in `reports/held/<run_id>/`) or `failed` (no data and
   no cache, or model unavailable). PDF failure is non-fatal. Contracts live in
   `agent/contracts/` (`snapshot.v1`, `analysis.v1`, `manifest.v1`, canonical SHA-256
   hashing); `tests/test_contracts.py` fails if `schemas/*.json` drift from the models,
   so run `python -m agent schemas` after changing one, and bump the version if a
   required field changed.
   - **Ingestion** (`agent/data/ingest.py`) goes through a `DataSource`
     (`agent/data/sources.py`, the licensed-feed seam) and writes an immutable snapshot
     (`agent/data/snapshot_store.py`, `snapshots/<TICKER>/<ts>_<hash>.json`, never
     overwritten). A snapshot within `SNAPSHOT_TTL_HOURS` is reused; on a fetch failure
     the newest cached one is used and the run is marked stale.
   - **Analysis record** (`agent/analysis/record.py: build_record(snapshot)`) runs the
     builders below unchanged and indexes every number into `figures` with a formula ID
     from `agent/analysis/formulas.py`. **A new metric must be registered there**, or
     `build_record` raises `UnregisteredFigureError`. The record must not read the clock:
     the same snapshot must always give the same hash (`regenerate` and the golden set
     depend on it).

Steps 1-5 below are the stages it calls:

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
   both best-effort and empty on failure. 10-K figures are fetched separately
   (see `agent/data/segments.py` below) into `CompanyData.filing`
   (`CompanyData.segments` is a shortcut to `filing.segments`).

2. **`agent/data/segments.py`** — reads the latest 10-K's own inline-XBRL
   document into `FilingFacts`: segment revenue (Apple's iPhone vs. Services),
   the cost-of-sales split (`gross_split`: Products vs. Services gross margin
   and share of gross profit), the filing's consolidated revenue, capex and
   non-current marketable securities. yfinance has none of the segment data,
   and SEC's `companyfacts` API drops dimensional facts. Things that matter:
   - Parse as XML (`etree.XMLParser`), not HTML, or the `ix:`/`xbrli:`/
     `xbrldi:` prefixes get lowercased and nothing matches.
   - A 10-K carries three years of comparatives. Only contexts whose period
     ends on the filing's `reportDate` and spans ~1 year count; taking the
     largest value per member silently mixed in prior years.
   - Only contexts with exactly one segment-axis member (plus, optionally,
     `ConsolidationItemsAxis`) count; a segment sliced by geography or
     fair-value level is a slice of a slice.
   - Filers tag several granularities on one axis at once (Apple's "Product"
     next to iPhone/Mac/iPad/Wearables; Tesla's Energy total next to its
     sales/leasing parts). `_reconciling_subset()` picks the largest set of
     members that sums to the filing's reported revenue within
     `RECONCILE_TOLERANCE` (0.1% — looser let an overlapping Tesla set win by
     coincidence). Percentages are of reported revenue, never forced to 100%;
     `reconciles` is surfaced, and a non-reconciling split is flagged.
   - `ProductOrServiceAxis` is preferred over `StatementBusinessSegmentsAxis`
     (geography) when both reconcile.
   Entirely best-effort: any failure returns `None` and the report says
   "segment split unavailable". Responses are cached under `SEC_CACHE_DIR`
   (gitignored) to stay under SEC's rate limits.

3. **`agent/analysis/`** — pure Python, no LLM, fully deterministic:
   - `metrics.py` — CAGR (plus a CAGR excluding the latest year, and a
     `growth_concentrated_in_latest_year` flag, to catch a multi-year CAGR
     that's actually being pulled up by one strong year), margins, FCF, net
     debt (total debt minus cash, short-term investments *and* long-term
     marketable securities — Apple holds most of its liquidity in multi-year
     bonds and looks indebted without them), Altman Z, Piotroski F-score.
     `filing_checks()` cross-checks yfinance against the 10-K (capex, segment
     reconciliation) into `verified_against_filing` / `data_quality_notes`. Altman Z returns `None` (with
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
   - `valuation.py` — `reverse_dcf_implied_growth()` bisects for the FCF
     growth rate that justifies enterprise value (market cap + net debt):
     10-year explicit forecast + Gordon-growth terminal value, base 9%
     discount / 3% terminal. Always report its assumptions alongside it: the
     terminal value is typically ~2/3 of the result (`terminal_value_share_pct`),
     and `sensitivity_grid()` shows implied growth across discount 8–10% ×
     terminal 2–3%. Implausibly high implied growth gets a "framework has
     reached its limit" note (e.g. Tesla), not a growth target. Peer P/E is
     used only with at least `MIN_PEERS` (4) usable peers — Yahoo's industry
     list often yields one irrelevant company (Apple vs. Sonos), which looks
     rigorous and isn't; otherwise `peer_note` says it was omitted and the
     gauge uses fixed broad-market zones (`is_heuristic_not_sector_adjusted`
     must stay truthful). The "years to earn it back" `payback_years_note`
     is only set when no reverse DCF applies — it duplicates the DCF and the
     small model kept inverting it.

4. **`agent/llm/`** — narration only, via Groq or a local Ollama server. Narration
   receives only the analysis record, never the snapshot.
   - `client.py` — `generate()` dispatches on the tag: `groq:` goes to Groq's
     chat-completions API (reasoning hidden per model family, `<think>` blocks stripped,
     short 429 waits honoured, a wait over `GROQ_MAX_RATE_WAIT_S` treated as a daily
     quota and failed); anything else goes to Ollama. Both return a `GenerationResult`
     (one transport retry, fixed seed, tokens/sec) instead of raising. Ollama calls use `think=False` because
     reasoning models (Qwen3.x and similar) default to a hidden chain-of-thought
     that can take minutes and leave `content` empty for a narration task that
     doesn't need it. `generate_checked()` fact-checks and grounds the draft,
     re-prompts once, and on a second failure returns `passed=False`, which holds
     the run. Calls share a semaphore sized by `OLLAMA_NUM_PARALLEL`.
   - `models.py` — model resolution and digest pinning (see Commands).
   - `untrusted.py` — the business summary is scraped web text; it is fenced in
     `<source_quote>` tags and its numbers are never figures, so the model can't
     cite them. This is a documented deviation from the design's "no web text".
   - `guard.py` — `ground()` traces every number in prose to record figure IDs
     (dollar figures also match at millions/billions/trillions scale; tolerance is
     half a unit of written precision or 1%). A number written as part of a name
     from `record.labels()` (company and segment names, e.g. "Microsoft 365") is
     exempt; a bare number is still checked. `evaluate()` = rules + grounding.
     Segment names pass through `segments.normalize_label()` (filers spell some
     digits out, e.g. Microsoft's `ThreeSixFive`), both at fetch and in
     `build_record`, so old snapshots get the fix too.
   - Every Ollama call sends `num_ctx` (`OLLAMA_NUM_CTX`, default 8192): the 4,096
     default is too small once the verdict prompt carries the earlier narratives,
     and Ollama rejects the call. It costs GPU memory (the 8B model goes from 75% to
     68% on a 6 GB GPU).
     The rules are a deterministic fact-check of a narration draft against the
     same facts dict it was given. Each rule exists because a local model
     actually made that mistake: an actual period called "projected"; an
     incomplete score called "perfect"; buy/sell/price-target language;
     refusing to answer a qualitative prompt; the payback framing when a
     reverse DCF exists; a direction word contradicting its own numbers
     ("rising from 9.5% to 8.7%"); a single year's growth called a "CAGR";
     quoted snake_case field names; "segments unavailable" when they were
     given; and any number not matching (within ~1%) a number in the facts.
     Known gap: it can't catch a real number attached to the wrong label
     (e.g. a revenue share described as a gross-profit share).
   - `narrate.py` — fills the five per-section prompt templates in
     `agent/llm/prompts/*.md` with facts from the record (as JSON) and calls
     `client.generate_checked()` with that same facts dict and the record's
     figures. Uses plain string replacement, not `str.format`, and fills the
     summary last, so a summary containing a literal `{`/`}` or a placeholder
     name can never break template filling. Each section returns a
     `CheckedResult`; no module-level state, so batch threads are safe.
     `prompt_versions()` hashes the templates for the manifest.
   - `narrate_all()` order is sequential, not parallel: the verdict
     stage is handed the already-written moat and flags narratives so it can
     stay consistent with them. Business, moat and verdict go to the
     interpretive model and flags and valuation to the base model. Both default to the
     same primary model; `PRIMARY_INTERPRETIVE_MODEL` can split them (the old local setup
     needed a larger model for those stages because the 4B model failed the moat
     fact-check twice and mislabeled revenue share as gross-profit share).

5. **`agent/report/`** — `builder.py: assemble_report()` builds the one report object
   (record + narratives + manifest summary: as-of time, stale/held banners,
   watermark, methodology appendix from the formula registry) that all three
   renderers read. Bump `RENDERER_VERSION` in `agent/report/__init__.py` when
   output changes. Rendered files are immutable; the run ID is in the filename.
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
small inline-XBRL HTML fixture) — no network calls, no LLM. `tests/fixtures.py` holds
a realistic `CompanyData`/snapshot; `tests/test_orchestrator.py` runs the whole
pipeline with a fake `DataSource` and a monkeypatched `client.generate`.
`tests/test_golden.py` rebuilds every frozen snapshot under `tests/golden/` and fails
on any figure change: if the change is intended, `python -m agent golden approve`.
`conftest.py` just puts the repo root on `sys.path`. `lxml` and `requests` (for
`agent/data/segments.py`) must be installed into the venv, not just listed in
`requirements.txt` — `pip install -r requirements.txt` after pulling changes
that touch dependencies.
