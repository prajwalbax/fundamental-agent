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
python -m agent serve [--port 8000]   # web front end: type a request, get a report
python -m agent themes [RUN|TICKER] [--only glass midnight]  # one run in every report theme
python -m agent AAPL --theme research   # per-run theme; default REPORT_THEME

# Tests
pytest
pytest tests/test_metrics.py
pytest tests/test_metrics.py::test_cagr_basic
```

`.env` (copy from `.env.example`) sets `GROQ_API_KEY` / `PRIMARY_MODEL` /
`FALLBACK_MODEL` / `FALLBACK_MODEL_DIGEST` / `OLLAMA_HOST` / `REPORTS_DIR` / `REPORT_THEME` /
`SEC_USER_AGENT` / `SEC_CACHE_DIR` (see `agent/config.py`). `SEC_USER_AGENT`
must identify you/your app with a contact email — SEC EDGAR requires this on
every request (`agent/data/segments.py`).

Models are `groq:<id>` tags or plain Ollama tags. `PRIMARY_MODEL` (default
`groq:qwen/qwen3.8-27b`) writes every narrated section. The one allowed model swap is the
configured fallback chain (`models.fallback_chain()`): `FALLBACK_MODELS` (hosted, in order;
default `groq:openai/gpt-oss-120b,groq:openai/gpt-oss-20b`) and then `FALLBACK_MODEL`
(default `gemma3:4b`, a local Ollama tag). The chain exists so a live server never stops
because one model's daily quota ran out: each Groq model has its own daily quota (the free
tier gives Qwen 200,000 tokens/day, about seven reports), so the next model still has its
full allowance, and the hosted links keep a server without Ollama working. The run moves to
the first usable model in the chain for the whole report when the current one can't be used
at resolve time (no key, Groq unreachable, model missing, quota known to be used up) or
returns no output at all mid-run, and keeps going down the chain if that one stops too; a
report never mixes models. A grounding failure never triggers it. A daily-quota 429 (the text
says "per day", or the wait is over `GROQ_MAX_RATE_WAIT_S`) is remembered for the process
until Groq's stated reset (`client.mark_quota_exhausted`), so `groq_problem()` reports it
without a network call, the next report skips that model at resolve time, and parallel calls
stop hitting it at once. Every switch is recorded (`models_tried`, `model_fallback_used`,
`model_fallback_reason`, each section's model), printed, and shown on the web page; never
make a switch silent. `python -m agent models` lists the chain with each model's live
status. A model chosen with `--model` / `--interpretive-model` never falls back, and
`--no-model-fallback` turns the chain off. A local model with an empty or changed digest
can't be used unless `--allow-unpinned` (in the chain it is skipped with its reason); a
hosted model can't be pinned. Never add any other fallback.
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
     the newest cached one is used and the run is marked stale. Fields added to
     `YearFinancials` after snapshot.v1 shipped are listed in `schemas.V2_FIELDS` and
     left out of the serialized form while `None`, so older snapshots (and the golden
     set) keep their hashes; add any future statement field the same way. A reused
     snapshot predates new fields, so use `--refresh` to see them.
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
     Report-v2 metrics: ROE (average equity; `None` when equity isn't positive), net
     margin, EPS, owner cash (FCF minus SBC) and `owner_cash_bridge`, FCF conversion,
     capex intensity, FCF per share and yield, `capital_returns` (dividend/buyback
     yield, payout ratios), share-count change, and `teach` (per-$1 restatements so a
     beginner example like "each $1 of revenue left $0.33" still grounds). Banks,
     insurers and brokers (`is_balance_sheet_lender()`, by industry, so Visa-style
     payment networks are excluded) get no net debt and a `net_debt_note` instead:
     their deposits are raw material, not leverage.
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
   - `fair_value.py` — bear/base/bull value per share, stored in `valuation.fair_value`
     with every assumption printed beside it. Operating companies: a 10-year DCF on
     owner cash, growth fading linearly to the terminal rate, starting from the lower of
     the revenue CAGR and the CAGR excluding the latest year (clamped 0–15%). Lenders get a
     justified price-to-book instead. Also the earnings cross-check (EPS × own historical
     P/E), the entry level (base × (1 − margin of safety): 15% for the higher-quality
     tier, 25% otherwise) and the price-position `rating`. The rating has no buy/sell
     wording: "Within entry zone", "Below base value", "Watchlist: above base value",
     "Priced above bull case". `build_scenarios()` writes `valuation.scenarios`: five-year
     EPS paths with exit P/E from the company's own history (capped at 40×, with a note),
     plus the IRR against the 9% hurdle. No positive cash flow or equity means a `note`
     and no number.
   - `assessment.py` — the scorecard (six pass/mixed/fail checks with printed thresholds,
     each the short answer to one of the eleven questions) and the risk monitor (current value vs a reassessment trigger), stored in
     the record's optional `assessment` field. Text fields carry no digits; every number
     is its own field, so the record indexes it.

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
     "$100" / "$1,000" written as a teaching base amount ("for every $100 of sales")
     is exempt from grounding; "$100 billion" is still checked. A negated perfection
     phrase ("not a perfect score") passes.
     Known gap: it can't catch a real number attached to the wrong label
     (e.g. a revenue share described as a gross-profit share).
     Narration is written as labelled bullets ("- Label: text", required by
     `FACT_DISCIPLINE`), so the direction, CAGR and projection rules treat a line break
     as the end of a clause: a word in one bullet never governs numbers in the next.
   - `narrate.py` — fills the per-section prompt templates in
     `agent/llm/prompts/*.md` with facts from the record (as JSON) and calls
     `client.generate_checked()` with that same facts dict and the record's
     figures. Uses plain string replacement, not `str.format`, and fills the
     summary last, so a summary containing a literal `{`/`}` or a placeholder
     name can never break template filling. Each section returns a
     `CheckedResult`; no module-level state, so batch threads are safe.
     `prompt_versions()` hashes the templates for the manifest.
   - `SECTIONS` (16): six `learn_*` boxes that teach a concept with the company's own
     figures; eight analysis sections (business, moat, financials, strength, flags,
     valuation, scenarios, risks); the verdict; and the glossary. Every prompt fixes an
     exact bullet count and a per-bullet word cap: three short bullets per section and per
     concept box (20-26 words each), four for the verdict, so a beginner is never faced
     with a wall of text; keep it that way. The report's page budget (under 20 A4
     pages; AAPL prints 17) depends on them, so add a bullet only with a cut elsewhere.
     The glossary is `NON_BLOCKING`: if it fails grounding it is dropped (never shown)
     instead of holding the run.
   - `narrate_all()` runs every section except the verdict in parallel
     (`NARRATION_CONCURRENCY`, default 4), then the verdict, which is handed the eight analysis
     narratives so it can stay consistent with them. Each section is written and checked
     exactly as it would be alone, so finishing order never changes a result. The six
     `learn_*` boxes are written by one grouped call (`NARRATION_GROUP_CONCEPTS`): the shared
     instructions go once instead of six times, each box is cut out at its `[[learn_x]]` marker
     and checked on its own, a failing box gets its single re-prompt with its own prompt, and a
     missing one is written alone. Concept boxes get latest-year example facts
     (`learn_*_facts`), not the analysis sections' multi-year tables; facts JSON is compact.
   - Speed is bound by the provider's tokens-per-minute limit, not generation (Groq Qwen
     writes a section in ~0.2 s; on an 8,000 TPM key the old sequential narration spent 147 of
     177 s sleeping on 429s). Every Groq call goes through `client._GroqPacer`, a process-wide
     token bucket synced from the `x-ratelimit-*-tokens` headers: callers book tokens and sleep
     their turn instead of bursting into 429s. It sends one probe until the limit is known,
     recalibrates characters per token from real counts and the answer allowance from a 429's
     "Requested N", and keeps bookings of callers still waiting across a server sync. A wait in
     this queue is capped by `GROQ_MAX_QUEUE_WAIT_S` (600), separately from the 120 s
     `GROQ_MAX_RATE_WAIT_S` that marks a 429 as a daily quota: a long queue is not a quota and
     must never trigger the model fallback. The free Groq tier also caps tokens per day
     (200,000 for Qwen, about seven reports). Each section's prompt/output/reasoning tokens,
     rate-limit wait and seconds are in the manifest (`SectionResult`; a grouped call's usage
     sits on its first section) and the CLI prints a narration summary. Reasoning tokens
     should be 0 on Qwen; gpt-oss spends about two-thirds of its output on reasoning even at
     "low".
   - The verdict's facts are headline
     figures only (including the fair-value rating and scenario IRRs), to fit an 8k local
     context. Business, moat, financials, strength, scenarios and verdict go to the
     interpretive model, the rest to the base model. Both default to the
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
     Layout: the report is eleven questions, one printed page each, told as a story with a
     clean start and a climax (`builder.QUESTIONS`, phases "The setup", "The evidence",
     "The tension", "The climax"):
     - the cover is the hook: metric tiles and the list of the eleven questions (no
       verdict, so the story keeps its climax);
     - questions 1-10 each open with "Question NN / 11", the phase, a tracker that
       colours every earlier answer (green/amber/red), the question, why it matters and a
       short answer, then the evidence and the narrative;
     - question 11, "So, is it worth owning at this price?", is the climax: the fair-value
       rating, the price-vs-value strip, the ten earlier answers and the verdict narrative;
     - then the appendix: "The detail behind the answers" (segment table, Piotroski
       checklist, valuation multiples, P/E gauge and history, five-year paths and their
       returns, base-value sensitivity), the glossary and the methodology.

     `builder.questions()` is deterministic and adds no model text: each answer comes from
     the scorecard (`QUESTION_CHECKS`; all six checks are phrased so pass means "Yes"), the
     segment split, the reverse DCF against revenue CAGR, the flag count, the risk monitor
     or the fair-value rating. Print CSS gives every question `break-before: page`, so each
     must fit one A4 page: a concept box sits beside a chart where a page is tight, and
     secondary tables live in the appendix. Check the PDF page count after any change to
     a question page; a question that spills leaves a near-empty page.

     The `bullets` filter (`split_bullets()`, shared with Markdown) renders each narrative
     as aligned cards in a grid (`ul.pts.n3`: three across; `n4`: two by two), each with its
     label as a small heading. Charts use one visual language: blue is what is
     kept, orange is what is taken out (the $100-of-sales waterfall, the cash-vs-debt and
     owner-cash waterfalls).

     Print CSS targets under 20 A4 pages at ~10pt:
     - Text may split across pages.
     - Charts, table rows and bullets (`.keep`) may not split.
     - Charts sit two to a row in a 380-unit-wide box; full-width range charts use 760
       units.
     - A breakable block (the flag list) leads a chapter whose first chart is tall, so
       no half page is left empty. Nothing may be wider than the printable
     width: one unbreakable line (once, `nowrap` contents spans with no space between
     them) makes Chrome shrink the whole PDF to fit.
   - `themes.py` + `templates/themes/<name>.css` — visual themes (`classic`, `glass`,
     `midnight`, `research`, `research-dark`, `editorial`). A theme only restyles: it overrides the CSS
     custom properties (the chart script reads them with `getComputedStyle`, so every theme
     must define the series/status colours; `tests/test_themes.py` checks) and is scoped
     `:root.t-<name>` so it beats the base palette. `research-dark` is the default
     (REPORT_THEME). The compact print density shared by every theme lives in the base
     stylesheet (`@page` margins 15/13/14 mm). AAPL prints 17 pages in every theme (budget:
     under 20). Branding: `builder.BRAND` ("fundanalyst.in") sits top right on the cover and
     in every page's running header; `builder.WATERMARK` is the one-sentence disclaimer,
     shown in a callout on the cover and in every page's footer (`render_pdf.labels()`).
     The PDF must be vector-only: Chromium rasterises CSS it cannot express as PDF vectors
     (a gradient in a rounded or clipped box, gradient text, a blurred shadow, a translucent
     gradient layer) into image tiling patterns and soft masks, which bloat the file and which
     Edge's Acrobat engine draws with hairlines. So `midnight` and `glass` redraw their effects
     with flat fills under `@media print` (glass's orbs become opaque circular gradients in
     separate boxes). `python -m agent themes` prints a Raster column (`preview.raster_objects`):
     keep it at 0 for every theme. Separately, Edge's built-in viewer shows faint tile-gap
     lines on any dark page zoomed above ~100%, even a hand-written one-rectangle PDF; that is
     the viewer, not the file (Chrome and pdfium render it clean), so don't chase it in CSS. Chromium print facts the themes rely on: `@page`
     background-color fills the whole sheet including margins, but a gradient there is
     ignored; a `position:fixed` layer (`.bg-art`) repeats on every page but is clipped to
     the content area, so glass orbs are inset and fade out before the edge. The theme is
     recorded in the manifest (`report_theme`) and `regenerate` reuses it.
     `preview.py` rebuilds a finished run's report from `runs/<id>/` (no fetch, no LLM)
     and renders every theme into `theme-previews/<TICKER>_<theme>.pdf` (gitignored;
     HTML copies in its `html/` subfolder), apart from released reports.
   - `render_pdf.py` — drives a real Chromium engine via Playwright (pointed
     at the user's installed Chrome/Edge via `channel=`) to export the HTML
     report to PDF pixel-for-pixel, since the charts are drawn by JS at load
     time and a non-JS HTML->PDF converter would print empty chart boxes. It
     emulates print media, waits for `window.__chartsDone` and webfonts, and adds
     a running header and a page-numbered footer.

6. **`agent/web/`** — the web front end (`python -m agent serve`, FastAPI on localhost, no
   auth, so never bind it publicly). One search page; nothing in it computes or narrates.
   - `resolver.py` turns a typed request into a ticker. `RESOLVER_MODEL` (Groq
     `allam-2-7b`) names the company and a guessed ticker, then Yahoo Finance search
     (`yf.Search`, equities only) decides: the model's ticker is used only if Yahoo lists
     it ("Reliance Industries" came back as `REJEL`). If the model is unusable the request's
     own words are searched and the result says so in `note` (shown in the UI, never
     silent). A typed ticker (`TSLA`, `$ko`) skips the model. Tickers become file paths, so
     anything run must match `resolver.TICKER_RE`.
   - `jobs.py` runs `orchestrator.run()` unchanged on one worker thread (requests queue)
     and tracks the stage through `RunOptions.on_stage` and narration progress (sections done of
     16) through `RunOptions.on_section`, which `narrate_all(on_section=)` calls as each
     section finishes; a fallback rewrite restarts the count. Jobs are in memory only.
   - `server.py` routes: `/api/resolve`, `/api/reports` (start + poll), `/api/tape` (live
     index/stock prices for the ticker strip, cached 5 min, hidden on failure, never
     faked), `/reports/<file>` (confined to `REPORTS_DIR`).
   - `static/`: `scene.js` is the Three.js background (candle lanes, price line, bloom);
     its candles are a random walk and show no numbers. `app.js` drives the page.
     `sides.js` puts two cards beside a running report (stacked under it below 1240px):
     one investor alert at a time (a teaching red/green flag or "watch out", colour-coded,
     swapping every 12 s; never real tickers or prices) and a flash card that flips on its own
     from a term to a one-line meaning and an illustrative example ($100 − $60 = 40%), then
     moves on; tap flips early. Keep both to one focal point each: simple, not busy. The cards appear only when `styles.css` is in force (`--side-ready`), and static
     files are served `no-cache` with a `?v=` tag in index.html: bump it when they change.
     Three.js loads from jsDelivr, so the 3D background needs internet; the page works
     without it.

7. **`agent/__main__.py`** — CLI entrypoint (argparse). Forces UTF-8 on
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
