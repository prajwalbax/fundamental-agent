# Narration model benchmark: final report, Ollama and Groq (rerun after fixes)

_Rerun on 2026-11-22. Detailed reports: `RESULTS_OLLAMA.md` and `RESULTS_GROQ.md`. First-round
reports and data: `v1/`. Tables: `report.py results.json groq_results.json --after-fix` and
`compare.py`._

## The question

Which model should write the report's five narrative sections, given the production
grounding check and this laptop (RTX 3050, 6 GB)? The same four frozen golden records
(AAPL, MSFT, JPM, TSLA) went to each model, 20 narrated sections per model.

The first round found four bugs in the production code that held reports whatever the
model. All four were fixed, and this rerun measures the models under the fixed code.

## Answer

| If you need | Use | Why |
|---|---|---|
| The best narration available | Groq `qwen/qwen3.8-27b` | 20 of 20 sections, all on the first try, 12 seconds of model time a report, about 7.5 figures cited a section, and a correct reading of TSLA's slowing growth. |
| Everything on this machine | `qwen3.5:4b` for all five sections | The only local model that was perfect (20 of 20, all first try), fully on the GPU, 44 seconds a report, and right on the TSLA trend. |
| A local fallback | `llama3.1:8b` | Also 20 of 20, but three times slower and it misread the TSLA trend. |

Moving narration to Groq conflicts with the design's rule that no data leaves the machine,
and would need the licensing and data review the design lists as a release gate. That is a
policy decision. The data sent in this test was public market data only.

**This reverses two first-round conclusions.** `qwen3.5:4b` ranked last locally before the
fixes, because most of its failures were the production bugs, not the model. And
`qwen3.8-27b` now edges out `gpt-oss-20b`, which made a real CAGR error.

## Before and after the fixes

| Provider | Configuration | Reports released (before → after) | Sections passed (before → after) | Passed first try (before → after) | Median s/report (before → after) |
|---|---|---|---|---|---|
| ollama | `qwen3.5:4b` | 1/4 → 4/4 | 15/20 → 20/20 | 14/20 → 20/20 | 49.4 → 44.0 |
| ollama | `llama3.1:8b-instruct-q4_K_M` | 3/4 → 4/4 | 18/20 → 20/20 | 16/20 → 18/20 | 145.4 → 144.9 |
| ollama | `qwen3.5:4b + llama3.1:8b-instruct-q4_K_M` | 3/4 → dropped | 19/20 → 10/10 (partial) | 18/20 → 10/10 (partial) | 141.3 → 153.2 (partial) |
| ollama | `llama3.2:3b` | 3/4 → 3/4 | 19/20 → 19/20 | 18/20 → 19/20 | 31.2 → 29.5 |
| ollama | `phi4-mini` | 3/4 → 3/4 | 19/20 → 19/20 | 19/20 → 19/20 | 36.5 → 34.9 |
| ollama | `qwen3:4b` | 0/1 → 0/1 | 0/5 → 0/5 | 0/5 → 0/5 | 592.9 → 322.2 |
| ollama | `gemma3:4b` | 1/4 → 4/4 | 16/20 → 20/20 | 15/20 → 19/20 | 37.0 → 39.8 |
| groq | `openai/gpt-oss-20b` | 3/4 → 3/4 | 19/20 → 19/20 | 18/20 → 18/20 | 11.2 → 14.4 |
| groq | `openai/gpt-oss-120b` | 3/4 → 4/4 | 18/20 → 20/20 | 17/20 → 19/20 | 18.1 → 13.8 |
| groq | `qwen/qwen3.8-27b` | 3/4 → 4/4 | 19/20 → 20/20 | 17/20 → 20/20 | 13.5 → 12.2 |
| groq | `allam-2-7b` | 0/4 → 0/4 | 8/20 → 6/20 | 5/20 → 4/20 | 17.4 → 22.4 |

## Summary (ranked by reports released, then sections passed, then speed)

| Rank | Configuration | GPU share | Loaded GB | Reports released | Sections passed | Passed first try | Median tok/s | Median s/report | Median words/section |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `groq · qwen/qwen3.8-27b` | cloud | cloud | 4/4 | 20/20 | 20/20 | 504.8 | 12.2 | 150 |
| 2 | `groq · openai/gpt-oss-120b` | cloud | cloud | 4/4 | 20/20 | 19/20 | 480.4 | 13.8 | 189 |
| 3 | `ollama · gemma3:4b` | 100% | 2.89 | 4/4 | 20/20 | 19/20 | 34.8 | 39.8 | 144 |
| 4 | `ollama · qwen3.5:4b` | 100% | 3.36 | 4/4 | 20/20 | 20/20 | 31.6 | 44.0 | 162 |
| 5 | `ollama · llama3.1:8b-instruct-q4_K_M` | 68% | 6.19 | 4/4 | 20/20 | 18/20 | 9.4 | 144.9 | 142 |
| 6 | `groq · openai/gpt-oss-20b` | cloud | cloud | 3/4 | 19/20 | 18/20 | 942.5 | 14.4 | 170 |
| 7 | `ollama · llama3.2:3b` | 100% | 3.12 | 3/4 | 19/20 | 19/20 | 46.1 | 29.5 | 132 |
| 8 | `ollama · phi4-mini` | 100% | 3.64 | 3/4 | 19/20 | 19/20 | 37.8 | 34.9 | 166 |
| 9 | `groq · allam-2-7b` | cloud | cloud | 0/4 | 6/20 | 4/20 | 1395.6 | 22.4 | 264 |
| 10 | `ollama · qwen3:4b` | 100% | 3.88 | 0/1 | 0/5 | 0/5 | 34.4 | 322.2 | 711 |

## Depth and stability

| Configuration | Median figures cited per released section | Business/moat sections citing a 10-K segment figure | Slowest single section (s) |
|---|---|---|---|
| `groq · qwen/qwen3.8-27b` | 7.5 | 6/6 | 4.6 |
| `groq · openai/gpt-oss-120b` | 8.0 | 6/6 | 6.1 |
| `ollama · gemma3:4b` | 3.5 | 6/6 | 14.7 |
| `ollama · qwen3.5:4b` | 3.0 | 4/6 | 13.2 |
| `ollama · llama3.1:8b-instruct-q4_K_M` | 4.0 | 6/6 | 68.5 |
| `groq · openai/gpt-oss-20b` | 8 | 6/6 | 5.7 |
| `ollama · llama3.2:3b` | 2 | 5/5 | 9.3 |
| `ollama · phi4-mini` | 2 | 4/5 | 15.9 |
| `groq · allam-2-7b` | 0.5 | 0/1 | 10.2 |
| `ollama · qwen3:4b` | 0 | — | 87.7 |

## Sections passed, by section (out of reports run)

| Configuration | business | moat | flags | valuation | verdict |
|---|---|---|---|---|---|
| `groq · qwen/qwen3.8-27b` | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `groq · openai/gpt-oss-120b` | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `ollama · gemma3:4b` | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `ollama · qwen3.5:4b` | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `ollama · llama3.1:8b-instruct-q4_K_M` | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `groq · openai/gpt-oss-20b` | 4/4 | 4/4 | 4/4 | 4/4 | 3/4 |
| `ollama · llama3.2:3b` | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `ollama · phi4-mini` | 4/4 | 3/4 | 4/4 | 4/4 | 4/4 |
| `groq · allam-2-7b` | 2/4 | 0/4 | 3/4 | 1/4 | 0/4 |
| `ollama · qwen3:4b` | 0/1 | 0/1 | 0/1 | 0/1 | 0/1 |

## Why sections failed (final attempt, count of failed sections per reason)

| Configuration | advice language | field names quoted | mislabeled CAGR | no output | overstated score | payback framing | ungrounded number |
|---|---|---|---|---|---|---|---|
| `groq · qwen/qwen3.8-27b` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `groq · openai/gpt-oss-120b` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `ollama · gemma3:4b` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `ollama · qwen3.5:4b` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `ollama · llama3.1:8b-instruct-q4_K_M` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `groq · openai/gpt-oss-20b` | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| `ollama · llama3.2:3b` | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `ollama · phi4-mini` | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| `groq · allam-2-7b` | 0 | 2 | 1 | 4 | 0 | 0 | 10 |
| `ollama · qwen3:4b` | 2 | 2 | 0 | 0 | 2 | 1 | 1 |

## First-draft problems (count of sections per reason, before the corrective retry)

| Configuration | advice language | direction contradicts numbers | field names quoted | mislabeled CAGR | no output | overstated score | payback framing | refusal | segments claimed missing | ungrounded number |
|---|---|---|---|---|---|---|---|---|---|---|
| `groq · qwen/qwen3.8-27b` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `groq · openai/gpt-oss-120b` | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `ollama · gemma3:4b` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `ollama · qwen3.5:4b` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `ollama · llama3.1:8b-instruct-q4_K_M` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| `groq · openai/gpt-oss-20b` | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| `ollama · llama3.2:3b` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `ollama · phi4-mini` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| `groq · allam-2-7b` | 0 | 0 | 1 | 3 | 4 | 0 | 0 | 0 | 0 | 12 |
| `ollama · qwen3:4b` | 2 | 0 | 1 | 0 | 0 | 1 | 1 | 1 | 0 | 1 |

## Per ticker (sections passed / seconds)

| Configuration | AAPL |
|---|---|
| `groq · qwen/qwen3.8-27b` | 5/5 · 7.9s |
| `groq · openai/gpt-oss-120b` | 5/5 · 10.3s |
| `ollama · gemma3:4b` | 5/5 · 47.5s |
| `ollama · qwen3.5:4b` | 5/5 · 42.5s |
| `ollama · llama3.1:8b-instruct-q4_K_M` | 5/5 · 117.3s |
| `groq · openai/gpt-oss-20b` | 5/5 · 8.7s |
| `ollama · llama3.2:3b` | 5/5 · 29.0s |
| `ollama · phi4-mini` | 5/5 · 34.2s |
| `groq · allam-2-7b` | 1/5 · 21.1s |
| `ollama · qwen3:4b` | 0/5 · 322.2s |

## Not run

- `ollama · qwen3.5:4b + llama3.1:8b-instruct-q4_K_M`: dropped from the rerun by request after 2 tickers (AAPL 5/5, JPM 5/5); first-round result: 19/20 sections, 3/4 reports

## What the pass rate still misses

TSLA's growth slowed in the latest year: its CAGR excluding that year (9.5%) is higher than
the full CAGR (5.2%). Reading that correctly is a good test of reasoning.

| Model | TSLA growth reading | Passed grounding |
|---|---|---|
| Groq `qwen3.8-27b`, Groq `gpt-oss-120b`, `qwen3.5:4b` | Correct | Yes |
| Groq `gpt-oss-20b` | Correct conclusion, but calls FY2023's 18.8% "the latest year's" | Yes |
| `llama3.2:3b` | States the numbers without interpreting them | Yes |
| `llama3.1:8b`, `gemma3:4b` | Backwards: "pulled up by one strong year" | Yes |
| `phi4-mini`, `allam-2-7b` | Backwards | No, failed for other reasons |

Three models passed the check with the conclusion backwards. The moat prompt invites it: it
says to write "pulled up by one strong year" when the ex-latest CAGR is lower, and never
covers the opposite case.

## Follow-up notes: fixes recommended but not yet made

Status as of 2026-11-22. None of these is in the code yet; listed in priority order.

1. **Compute the growth direction in Python and have the guard enforce it.** Add a "growth
   slowed in the latest year" flag to the record, cover both cases in the moat prompt, and
   have the guard reject "pulled up by" when the flag says growth slowed. This follows the
   design's core rule that the model never derives a conclusion from numbers. It addresses the
   backwards TSLA reading by `llama3.1:8b`, `gemma3:4b` and `phi4-mini`.
2. **Cap answer length.** The client sets no `num_predict`. A rambling model held one call for
   3 minutes in the first round, and `qwen3:4b` wrote up to 937 words where 3 to 5 sentences
   were asked for.
3. **Handle models that ignore `think=False`.** `qwen3:4b` writes its reasoning into the answer
   on Ollama 0.40.17, so it fails every section.
4. **Add "slipped", "dipped" and "eased" to the guard's falling words.** Without them, a
   sentence such as "operating margin has risen, while gross margin slipped from 68.9% to
   67.9%" is judged by "risen" and wrongly flagged. This may explain `gpt-oss-120b`'s one
   retry, which couldn't be verified.

Also worth doing if a two-model setup is kept: **order sections by model**, so the GPU loads
each model once a report instead of four times.

Fixed already: the Ollama context size, the "Microsoft 365" false alarm, the noun "growth" in
the direction rule, and hyphens read as minus signs.

## Limits

- Four tickers, one deterministic run each, so a one-section difference is within noise.
- With a fixed seed, unchanged sections repeat word for word, so the rerun measures the fixes,
  not new samples of each model.
- Pass rates measure grounding, not analytical quality. Quality was judged from hand-read
  samples.
- Groq timings exclude free-tier rate-limit waits of about 52 to 56 seconds a report for the
  top three models.
- The production pair was dropped from the rerun after 2 of 4 tickers, both 5 of 5.
- Six local models that fit this hardware were not tested to save download time.
