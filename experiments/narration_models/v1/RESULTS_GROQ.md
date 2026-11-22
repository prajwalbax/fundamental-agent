# Narration model benchmark: Groq API models

_Run on 2026-11-22. Raw data: `groq_results.json`. Harness: `groq_bench.py`. Tables: `report.py groq_results.json`._

## What was tested

The same experiment as the Ollama benchmark, against the chat models the Groq API key can
reach. Only the model call changes. The prompts, the shared instructions, the one
corrective retry and the grounding check are the production ones.

| Item | Value |
|---|---|
| Inputs | The 4 frozen golden records: AAPL, MSFT, JPM, TSLA |
| Per model | 4 reports × 5 sections = 20 narrated sections |
| Settings | Production prompts, temperature 0.2, seed 42, one corrective retry |
| Reasoning | Hidden or disabled where supported (`gpt-oss`: low effort, reasoning not returned; `qwen`: reasoning off). This is the Groq equivalent of `think=False`. |
| Account | Free tier. Rate-limit waits are timed separately and **excluded** from report times. |

**Models tested:** `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.8-27b`, `allam-2-7b`.

**Not tested, because they don't write text:** `openai/gpt-oss-safeguard-20b` (a
safety-policy classifier), `meta-llama/llama-prompt-guard-2-22m` and `-86m`
(prompt-injection classifiers), `whisper-large-v3` and `-turbo` (speech-to-text), and the two
`canopylabs/orpheus` models (text-to-speech).

**Data leaving the machine:** this test sent the golden records and prompts to Groq. They
hold public market data only. Production use would conflict with the design's
"no data leaves the machine" principle and needs the licensing and data review the design
lists as a release gate.

## Headline findings

1. **`gpt-oss-20b` and `qwen3.8-27b` are the best narrators in either experiment.** Both
   passed 19 of 20 sections. Ignoring the Microsoft 365 false alarm (below), both would
   release all 4 reports.
2. **They are also the deepest writers.** A released section cites a median of 7 to 8
   computed figures, against 2 to 4 for every local model. Both cited 10-K segment figures
   in every business and moat section.
3. **Model time is about 11 to 14 seconds per report.** That is roughly 10 times faster
   than the local production pair. On the free tier, though, rate limits added 39 to 74
   seconds of waiting per report, more than the model time itself.
4. **The bigger model was not better.** `gpt-oss-120b` passed 18 of 20 and was slower than
   `gpt-oss-20b`. One of its sections took 80 seconds on a single attempt, which is
   server-side latency.
5. **`allam-2-7b` is unusable for this task.** Its 4,096-token window is too small: Groq
   rejected all 4 verdict prompts as too long. It also failed grounding on most other
   sections, passing 8 of 20 overall.

## The Microsoft 365 false alarm

Most MSFT failures in both experiments are the guard's mistake, not the model's. Models
correctly write the product name "Microsoft 365". The segment name read from the 10-K
comes out as "Microsoft Three Six Five", so "365" isn't a figure in the record and the
grounding check rejects it. The summary table has a column showing each model's result
with only that false alarm ignored.

## Summary (ranked by reports released, then sections passed, then speed)

| Rank | Configuration | GPU share | Loaded GB | Reports released | Released, ignoring the Microsoft 365 false alarm | Sections passed | Passed first try | Median tok/s | Median s/report | Median words/section |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `openai/gpt-oss-20b` | cloud | cloud | 3/4 | 4/4 | 19/20 | 18/20 | 957.0 | 11.2 | 166 |
| 2 | `qwen/qwen3.8-27b` | cloud | cloud | 3/4 | 4/4 | 19/20 | 17/20 | 502.1 | 13.5 | 150 |
| 3 | `openai/gpt-oss-120b` | cloud | cloud | 3/4 | 3/4 | 18/20 | 17/20 | 478.6 | 18.1 | 182 |
| 4 | `allam-2-7b` | cloud | cloud | 0/4 | 0/4 | 8/20 | 5/20 | 1395.8 | 17.4 | 264 |

## Depth and stability

| Configuration | Median figures cited per released section | Business/moat sections citing a 10-K segment figure | Slowest single section (s) |
|---|---|---|---|
| `openai/gpt-oss-20b` | 8 | 5/5 | 5.6 |
| `qwen/qwen3.8-27b` | 7 | 5/5 | 5.3 |
| `openai/gpt-oss-120b` | 8.0 | 4/4 | 80.0 |
| `allam-2-7b` | 0.5 | 0/3 | 7.1 |

## Sections passed, by section (out of reports run)

| Configuration | business | moat | flags | valuation | verdict |
|---|---|---|---|---|---|
| `openai/gpt-oss-20b` | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `qwen/qwen3.8-27b` | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `openai/gpt-oss-120b` | 3/4 | 3/4 | 4/4 | 4/4 | 4/4 |
| `allam-2-7b` | 3/4 | 1/4 | 3/4 | 1/4 | 0/4 |

## Why sections failed (final attempt, count of failed sections per reason)

| Configuration | field names quoted | no output | ungrounded number |
|---|---|---|---|
| `openai/gpt-oss-20b` | 0 | 0 | 1 |
| `qwen/qwen3.8-27b` | 0 | 0 | 1 |
| `openai/gpt-oss-120b` | 0 | 0 | 2 |
| `allam-2-7b` | 1 | 4 | 8 |

## First-draft problems (count of sections per reason, before the corrective retry)

| Configuration | direction contradicts numbers | field names quoted | mislabeled CAGR | no output | ungrounded number |
|---|---|---|---|---|---|
| `openai/gpt-oss-20b` | 0 | 0 | 0 | 0 | 2 |
| `qwen/qwen3.8-27b` | 2 | 0 | 0 | 0 | 1 |
| `openai/gpt-oss-120b` | 0 | 0 | 1 | 0 | 2 |
| `allam-2-7b` | 0 | 1 | 3 | 4 | 11 |

## Per ticker (sections passed / seconds)

| Configuration | AAPL | JPM | MSFT | TSLA |
|---|---|---|---|---|
| `openai/gpt-oss-20b` | 5/5 · 8.3s | 5/5 · 7.4s | 4/5 · 18.5s | 5/5 · 14.2s |
| `qwen/qwen3.8-27b` | 5/5 · 7.8s | 5/5 · 11.5s | 4/5 · 15.5s | 5/5 · 16.0s |
| `openai/gpt-oss-120b` | 5/5 · 9.6s | 5/5 · 14.0s | 3/5 · 22.2s | 5/5 · 95.8s |
| `allam-2-7b` | 1/5 · 17.0s | 2/5 · 14.8s | 4/5 · 17.9s | 1/5 · 20.5s |

## Rate-limit cost on the free tier

| Model | Model time, 4 reports (s) | Rate-limit wait, 4 reports (s) | HTTP 429 responses |
|---|---|---|---|
| `openai/gpt-oss-20b` | 48 | 154 | 13 |
| `qwen/qwen3.8-27b` | 51 | 294 | 21 |
| `openai/gpt-oss-120b` | 142 | 190 | 17 |
| `allam-2-7b` | 70 | 556 | 33 |

Each report sends roughly 9,000 to 13,000 prompt tokens across five sections and any
retries, which exhausts a free-tier per-minute token allowance quickly. A paid tier or a
batch queue would remove most of the waiting.

## Quality spot checks (AAPL and TSLA moat, read by hand)

| Model | What it got right | Problems found |
|---|---|---|
| `gpt-oss-20b` | Services carry 40.2% of gross profit on 25.8% of revenue at a 76.2% margin. Says the CAGR is pulled up by the latest year. Ties TSLA's margin decline to the lower-margin automotive line. | None found. |
| `qwen3.8-27b` | Same Services reading for AAPL. For TSLA, gives Energy's 22.2% gross-profit share against 13.5% of revenue, and the rising stock-based compensation share. | None found. |

## Limits of this test

- Four tickers, one run each. A one-section difference is within noise.
- Groq's fixed seed is best-effort; reruns may differ slightly.
- Free-tier rate limits make wall-clock time unrepresentative of a paid account.
- Hand review covered a small sample of sections, not a scored rubric.
