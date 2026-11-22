# Narration model benchmark: Groq API models (rerun after fixes)

_Rerun on 2026-11-22. Raw data: `groq_results.json`, merged from the four `groq_part_*.json`
files. First-round report and data: `v1/`. Harness: `groq_bench.py`. Tables:
`report.py groq_results.json --after-fix`._

## What changed since the first round

The same four models and inputs, under the fixed grounding check: "Microsoft 365" is read as
a name, the noun "growth" is not a direction word, and a hyphen in a range is not a minus
sign. The Ollama context fix doesn't apply to Groq. The four models ran in parallel, one
process each, because Groq's rate limits are per model.

| Item | Value |
|---|---|
| Inputs | The 4 frozen golden records: AAPL, MSFT, JPM, TSLA |
| Per model | 4 reports × 5 sections = 20 narrated sections |
| Settings | Production prompts, temperature 0.2, seed 42, one corrective retry |
| Reasoning | Hidden or off where supported, the equivalent of `think=False` |
| Account | Free tier. Rate-limit waits are excluded from report times. |

**Not tested, because they don't write text:** `openai/gpt-oss-safeguard-20b`,
`meta-llama/llama-prompt-guard-2-22m` and `-86m`, `whisper-large-v3` and `-turbo`, and the two
`canopylabs/orpheus` models.

**Data leaving the machine:** this test sent public market data and prompts to Groq. Using
Groq for real reports conflicts with the design's "no data leaves the machine" rule and needs
the licensing and data review the design lists as a release gate.

## Headline findings

1. **`qwen/qwen3.8-27b` is the best model in either experiment.** It passed all 20 sections on
   the first try, with no retries, in a median 12 seconds a report. No section took longer
   than 5 seconds.
2. **`gpt-oss-120b` is a close second.** It also passed 20 of 20, needing one retry.
3. **`gpt-oss-20b` dropped to third on a real error.** Its JPM verdict called 21.3% a CAGR when
   the computed CAGRs are 12.5% and 15.2%. The guard caught it correctly. On TSLA it also
   called FY2023's 18.8% "the latest year's" growth, which the guard can't see.
4. **All three read TSLA's slowing growth correctly,** where three local models did not.
5. **`allam-2-7b` is unusable.** Its 4,096-token window rejects every verdict prompt, and it
   invents numbers from its training data, such as a TSLA price of $1,880. It passed 6 of 20.
6. **The cloud models cite about twice the figures of local ones:** a median of 7.5 to 8 per
   section, and 10-K segment figures in every business and moat section.

## Summary (ranked by reports released, then sections passed, then speed)

| Rank | Configuration | GPU share | Loaded GB | Reports released | Sections passed | Passed first try | Median tok/s | Median s/report | Median words/section |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `qwen/qwen3.8-27b` | cloud | cloud | 4/4 | 20/20 | 20/20 | 504.8 | 12.2 | 150 |
| 2 | `openai/gpt-oss-120b` | cloud | cloud | 4/4 | 20/20 | 19/20 | 480.4 | 13.8 | 189 |
| 3 | `openai/gpt-oss-20b` | cloud | cloud | 3/4 | 19/20 | 18/20 | 942.5 | 14.4 | 170 |
| 4 | `allam-2-7b` | cloud | cloud | 0/4 | 6/20 | 4/20 | 1395.6 | 22.4 | 264 |

## Depth and stability

| Configuration | Median figures cited per released section | Business/moat sections citing a 10-K segment figure | Slowest single section (s) |
|---|---|---|---|
| `qwen/qwen3.8-27b` | 7.5 | 6/6 | 4.6 |
| `openai/gpt-oss-120b` | 8.0 | 6/6 | 6.1 |
| `openai/gpt-oss-20b` | 8 | 6/6 | 5.7 |
| `allam-2-7b` | 0.5 | 0/1 | 10.2 |

## Sections passed, by section (out of reports run)

| Configuration | business | moat | flags | valuation | verdict |
|---|---|---|---|---|---|
| `qwen/qwen3.8-27b` | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `openai/gpt-oss-120b` | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `openai/gpt-oss-20b` | 4/4 | 4/4 | 4/4 | 4/4 | 3/4 |
| `allam-2-7b` | 2/4 | 0/4 | 3/4 | 1/4 | 0/4 |

## Why sections failed (final attempt, count of failed sections per reason)

| Configuration | field names quoted | mislabeled CAGR | no output | ungrounded number |
|---|---|---|---|---|
| `qwen/qwen3.8-27b` | 0 | 0 | 0 | 0 |
| `openai/gpt-oss-120b` | 0 | 0 | 0 | 0 |
| `openai/gpt-oss-20b` | 0 | 1 | 0 | 0 |
| `allam-2-7b` | 2 | 1 | 4 | 10 |

## First-draft problems (count of sections per reason, before the corrective retry)

| Configuration | direction contradicts numbers | field names quoted | mislabeled CAGR | no output | ungrounded number |
|---|---|---|---|---|---|
| `qwen/qwen3.8-27b` | 0 | 0 | 0 | 0 | 0 |
| `openai/gpt-oss-120b` | 1 | 0 | 0 | 0 | 0 |
| `openai/gpt-oss-20b` | 0 | 1 | 1 | 0 | 0 |
| `allam-2-7b` | 0 | 1 | 3 | 4 | 12 |

## Per ticker (sections passed / seconds)

| Configuration | AAPL | JPM | MSFT | TSLA |
|---|---|---|---|---|
| `qwen/qwen3.8-27b` | 5/5 · 7.9s | 5/5 · 10.5s | 5/5 · 14.4s | 5/5 · 13.8s |
| `openai/gpt-oss-120b` | 5/5 · 10.3s | 5/5 · 13.9s | 5/5 · 17.2s | 5/5 · 13.7s |
| `openai/gpt-oss-20b` | 5/5 · 8.7s | 4/5 · 15.4s | 5/5 · 14.6s | 5/5 · 14.3s |
| `allam-2-7b` | 1/5 · 21.1s | 2/5 · 18.5s | 2/5 · 23.7s | 1/5 · 27.7s |

## Rate-limit cost on the free tier

| Model | Rate-limit wait per report (s) |
|---|---|
| `qwen/qwen3.8-27b` | 52 |
| `openai/gpt-oss-120b` | 52 |
| `openai/gpt-oss-20b` | 56 |
| `allam-2-7b` | 143 |

Waiting took four times longer than the model work itself. A paid tier or a batch queue
would remove most of it.

## Limits of this test

- `gpt-oss-120b`'s one retry came from a direction flag ("risen ... from 68.9% to 67.9%") that
  can't be verified, because the harness keeps only final text. It may be real, or a sentence
  such as "while gross margin slipped from 68.9% to 67.9%": the guard's falling-word list
  lacks "slipped", "dipped" and "eased". It cost a retry, not a failure.
- Four tickers, one run each. The gap between the top three is one or two sections.
- Groq's seed is best-effort; reruns may differ slightly.
- Hand review covered a small sample, mainly the AAPL and TSLA moat sections.
