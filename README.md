# fundanalyst.in

Fundamental analysis of a listed company, answered in eleven questions.


A local CLI that answers eleven fundamental-analysis questions about a listed company,
one page each, from what it sells to whether it is worth owning at today's price. It uses
free `yfinance` data and the company's 10-K for the numbers, and a hosted model (Groq qwen/qwen3.8-27b) for the narrative, with a local Ollama model
(gemma3:4b) as the fallback. Only the computed analysis record (public market data and
the company business summary) is sent to Groq. Use --model gemma3:4b to keep
everything on your machine.

**Design principle:** the LLM never invents a number. Every financial figure,
ratio, and flag is computed in plain Python first; the LLM is only ever handed
already-computed facts and asked to interpret them.

## Setup

1. Put a Groq API key in `.env` as `GROQ_API_KEY`. The default model is
   `groq:qwen/qwen3.8-27b`; it writes every narrated section.

2. Install [Ollama](https://ollama.com) for the fallback and pull its model:
   ```bash
   ollama pull gemma3:4b
   ```
   If Groq cannot be used (no key, unreachable, model missing) or stops answering during a
   run, the whole report is re-narrated with `gemma3:4b`. The manifest records the
   fallback and why, and the run prints it. Pass `--no-model-fallback` to fail instead.
   A model chosen with `--model` never falls back. Ollama is only contacted when a local
   model is needed, and must be running (`ollama serve`) then.

3. Install Python dependencies:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

4. Copy `.env.example` to `.env` and adjust if your model name or Ollama host differs.
   Also set `SEC_USER_AGENT` to something identifying you/your app with a contact
   email — SEC EDGAR (used for segment data) requires this on every request.

5. Pin the models by digest. Run `python -m agent models` and paste the two
   `..._DIGEST=` lines it prints into `.env`. A narrated run refuses an unpinned
   or changed model; `--allow-unpinned` overrides that for development runs.

## Web front end

```bash
python -m agent serve          # opens http://127.0.0.1:8000
```

Type a request in plain words ("I want a fundamental analysis report on Tesla"). Groq's
`allam-2-7b` (`RESOLVER_MODEL`) picks out the company, Yahoo Finance search confirms the
ticker, you confirm the match, and the same pipeline as the CLI builds the report while the
page shows each stage. The finished HTML and PDF open from the page. The server listens on
localhost only and has no login, so don't expose it to a network.

## Usage

```bash
python -m agent AAPL
python -m agent AAPL --model llama3.1:8b-instruct-q4_K_M
python -m agent AAPL --no-browser --no-pdf
python -m agent AAPL --no-llm          # computed facts only, no Ollama needed
python -m agent AAPL --refresh         # ignore a cached snapshot younger than SNAPSHOT_TTL_HOURS

python -m agent batch AAPL MSFT JPM TSLA --workers 4
python -m agent regenerate <run_id> [--narrate]   # rebuild a past run, check the numbers match
python -m agent golden capture|approve|diff|review [TICKERS]
python -m agent runs stats --since 1d    # failure rates, latency, alert thresholds
python -m agent prune [--dry-run]        # delete snapshots past 400 days
python -m agent models                   # pulled models and the .env digest lines
python -m agent schemas                  # re-export schemas/*.json
python -m agent themes --list            # the report looks: research-dark (default), research, midnight, glass, classic, editorial
python -m agent themes AAPL              # render AAPL's newest run in every theme, to compare
python -m agent AAPL --theme glass       # one run in a chosen theme (default: REPORT_THEME in .env)
```

Each run goes through ingest, analyze, narrate (with a grounding check) and render,
and writes a manifest to `runs/<run_id>/`. A run ends in one of three states:

- **ok**: every number in the narrative traced to a computed figure. MD, HTML and PDF
  are written to `reports/<run_id>.*` and the HTML opens in your browser.
- **held**: a section failed the grounding check twice. Nothing is released; a draft
  and the violations go to `reports/held/<run_id>/` for a reviewer.
- **failed**: no data could be fetched and none was cached, or the model was unavailable.

The exit code is 0, 2 and 1 respectively.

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
  retry. A second failure now holds the whole report instead of shipping it.

## Enterprise Phase 1 (from the system design)

`Fundamental Analysis Agent Enterprise System Design.md` describes the target
architecture. Phase 1 is implemented:

- **Snapshots** (`agent/data/snapshot_store.py`): immutable, SHA-256-hashed raw data per
  ticker and fetch time under `snapshots/`, reused within `SNAPSHOT_TTL_HOURS`. If Yahoo
  fails, the newest cached snapshot is used and the report carries a stale-data banner.
- **Analysis record** (`agent/analysis/record.py`): every figure with a unit, formula ID
  (`agent/analysis/formulas.py`) and its snapshot inputs. The same snapshot always gives
  the same record hash.
- **Grounding** (`agent/llm/guard.py`): every number in the narrative must trace to a
  figure in the record, or the run is held.
- **Contracts** (`agent/contracts/`): `snapshot.v1`, `analysis.v1`, `manifest.v1`, exported
  as JSON Schema to `schemas/`.
- **Golden set** (`tests/golden/`): frozen snapshots whose records must not change.

Two documented deviations from the design: the business summary still reaches the
model, fenced as untrusted text whose numbers can't be cited; and the three renderers
share one report object rather than one Markdown source, so the HTML charts survive.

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
  orchestrator.py        # runs the stages, writes the manifest
  regenerate.py, golden.py, ops.py   # reproducibility, golden set, stats/prune
  contracts/             # snapshot.v1, analysis.v1, manifest.v1 + hashing
  data/
    fetch.py              # yfinance fetch (years, quarters, TTM, peer/historical P/E, splits)
    segments.py            # SEC EDGAR 10-K inline-XBRL segment revenue
    sources.py             # DataSource seam (licensed feed in Phase 2)
    snapshot_store.py, ingest.py   # immutable snapshots, TTL, stale fallback
    schemas.py             # Pydantic schemas
  analysis/               # pure Python: metrics, flags, valuation, formulas, record (no LLM)
  llm/
    client.py              # Groq + Ollama wrapper + grounded generation
    guard.py                # deterministic fact-check and grounding
    models.py               # model resolution, digest pinning, recorded fallback
    narrate.py              # per-section prompt filling from the record
    untrusted.py            # fencing for the business summary
    prompts/                 # per-section prompt templates
  report/                 # report object, renders Markdown + HTML + PDF
  __main__.py              # CLI entrypoint
schemas/                  # exported JSON Schemas
tests/
  golden/                 # frozen snapshots + approved records
  test_*.py               # known-input/known-output, rule-trigger and pipeline checks
```
