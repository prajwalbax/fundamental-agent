# Narration model benchmark: final report, Ollama and Groq

_Run on 2026-11-22. Detailed reports: `RESULTS_OLLAMA.md` and `RESULTS_GROQ.md`. Tables: `report.py results.json groq_results.json`._

## The question

Which model should write the report's five narrative sections, given the production
grounding check and this laptop (RTX 3050, 6 GB)? Eleven configurations were run on the
same four frozen golden records (AAPL, MSFT, JPM, TSLA), 20 narrated sections each:
seven local through Ollama and four in the cloud through Groq.

## Answer

| If you need | Use | Why |
|---|---|---|
| The best narration available | Groq `openai/gpt-oss-20b` | Released every report once the false alarm is set aside, cited the most figures (median 8 a section), had no reasoning errors in spot checks, and took 11 seconds of model time a report. |
| Everything to stay on this machine | The current production pair (`qwen3.5:4b` + `llama3.1:8b`) | The most careful local writer, and the best local user of 10-K segment data (6 of 6), but about 141 seconds a report. |
| A fast local option to evaluate next | `phi4-mini` | Matched the production pair's pass rate in a quarter of the time and used segment data in 5 of 5 sections, but made a mislabeling error in a spot check. |

Moving narration to Groq conflicts with the design's rule that no data leaves the machine.
It would also need the licensing and data review the design lists as a release gate. That
is a policy decision, not a technical one. The data sent in this test was public market
data only.

## Summary (ranked by reports released, then sections passed, then speed)

| Rank | Configuration | GPU share | Loaded GB | Reports released | Released, ignoring the Microsoft 365 false alarm | Sections passed | Passed first try | Median tok/s | Median s/report | Median words/section |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `groq · openai/gpt-oss-20b` | cloud | cloud | 3/4 | 4/4 | 19/20 | 18/20 | 957.0 | 11.2 | 166 |
| 2 | `groq · qwen/qwen3.8-27b` | cloud | cloud | 3/4 | 4/4 | 19/20 | 17/20 | 502.1 | 13.5 | 150 |
| 3 | `ollama · llama3.2:3b` | 100% | 2.56 | 3/4 | 4/4 | 19/20 | 18/20 | 45.2 | 31.2 | 156 |
| 4 | `ollama · phi4-mini` | 100% | 3.1 | 3/4 | 4/4 | 19/20 | 19/20 | 37.7 | 36.5 | 156 |
| 5 | `ollama · qwen3.5:4b + llama3.1:8b-instruct-q4_K_M` | 75%/100% | 5.63/3.14 | 3/4 | 3/4 | 19/20 | 18/20 | 10.2 | 141.3 | 138 |
| 6 | `groq · openai/gpt-oss-120b` | cloud | cloud | 3/4 | 3/4 | 18/20 | 17/20 | 478.6 | 18.1 | 182 |
| 7 | `ollama · llama3.1:8b-instruct-q4_K_M` | 75% | 5.63 | 3/4 | 4/4 | 18/20 | 16/20 | 10.4 | 145.4 | 138 |
| 8 | `ollama · gemma3:4b` | 100% | 2.88 | 1/4 | 1/4 | 16/20 | 15/20 | 34.8 | 37.0 | 134 |
| 9 | `ollama · qwen3.5:4b` | 100% | 3.14 | 1/4 | 1/4 | 15/20 | 14/20 | 31.5 | 49.4 | 137 |
| 10 | `groq · allam-2-7b` | cloud | cloud | 0/4 | 0/4 | 8/20 | 5/20 | 1395.8 | 17.4 | 264 |
| 11 | `ollama · qwen3:4b` | 100% | 3.18 | 0/1 | 0/1 | 0/5 | 0/5 | 33.2 | 592.9 | 2211 |

## Depth and stability

| Configuration | Median figures cited per released section | Business/moat sections citing a 10-K segment figure | Slowest single section (s) |
|---|---|---|---|
| `groq · openai/gpt-oss-20b` | 8 | 5/5 | 5.6 |
| `groq · qwen/qwen3.8-27b` | 7 | 5/5 | 5.3 |
| `ollama · llama3.2:3b` | 2 | 1/5 | 16.4 |
| `ollama · phi4-mini` | 4 | 5/5 | 15.1 |
| `ollama · qwen3.5:4b + llama3.1:8b-instruct-q4_K_M` | 3 | 6/6 | 81.2 |
| `groq · openai/gpt-oss-120b` | 8.0 | 4/4 | 80.0 |
| `ollama · llama3.1:8b-instruct-q4_K_M` | 2.5 | 4/4 | 81.4 |
| `ollama · gemma3:4b` | 3.5 | 5/5 | 184.0 |
| `ollama · qwen3.5:4b` | 2 | 2/3 | 21.8 |
| `groq · allam-2-7b` | 0.5 | 0/3 | 7.1 |
| `ollama · qwen3:4b` | 0 | — | 224.4 |

## Sections passed, by section (out of reports run)

| Configuration | business | moat | flags | valuation | verdict |
|---|---|---|---|---|---|
| `groq · openai/gpt-oss-20b` | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `groq · qwen/qwen3.8-27b` | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `ollama · llama3.2:3b` | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `ollama · phi4-mini` | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `ollama · qwen3.5:4b + llama3.1:8b-instruct-q4_K_M` | 4/4 | 4/4 | 4/4 | 3/4 | 4/4 |
| `groq · openai/gpt-oss-120b` | 3/4 | 3/4 | 4/4 | 4/4 | 4/4 |
| `ollama · llama3.1:8b-instruct-q4_K_M` | 3/4 | 3/4 | 4/4 | 4/4 | 4/4 |
| `ollama · gemma3:4b` | 3/4 | 4/4 | 4/4 | 4/4 | 1/4 |
| `ollama · qwen3.5:4b` | 3/4 | 2/4 | 4/4 | 3/4 | 3/4 |
| `groq · allam-2-7b` | 3/4 | 1/4 | 3/4 | 1/4 | 0/4 |
| `ollama · qwen3:4b` | 0/1 | 0/1 | 0/1 | 0/1 | 0/1 |

## Why sections failed (final attempt, count of failed sections per reason)

| Configuration | advice language | field names quoted | no output | period called projected | ungrounded number |
|---|---|---|---|---|---|
| `groq · openai/gpt-oss-20b` | 0 | 0 | 0 | 0 | 1 |
| `groq · qwen/qwen3.8-27b` | 0 | 0 | 0 | 0 | 1 |
| `ollama · llama3.2:3b` | 0 | 0 | 0 | 0 | 1 |
| `ollama · phi4-mini` | 0 | 0 | 0 | 0 | 1 |
| `ollama · qwen3.5:4b + llama3.1:8b-instruct-q4_K_M` | 0 | 0 | 0 | 0 | 1 |
| `groq · openai/gpt-oss-120b` | 0 | 0 | 0 | 0 | 2 |
| `ollama · llama3.1:8b-instruct-q4_K_M` | 0 | 0 | 0 | 0 | 2 |
| `ollama · gemma3:4b` | 0 | 0 | 3 | 0 | 1 |
| `ollama · qwen3.5:4b` | 0 | 0 | 1 | 1 | 3 |
| `groq · allam-2-7b` | 0 | 1 | 4 | 0 | 8 |
| `ollama · qwen3:4b` | 1 | 3 | 0 | 0 | 5 |

## First-draft problems (count of sections per reason, before the corrective retry)

| Configuration | advice language | direction contradicts numbers | field names quoted | mislabeled CAGR | no output | period called projected | segments claimed missing | ungrounded number |
|---|---|---|---|---|---|---|---|---|
| `groq · openai/gpt-oss-20b` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| `groq · qwen/qwen3.8-27b` | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 1 |
| `ollama · llama3.2:3b` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| `ollama · phi4-mini` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `ollama · qwen3.5:4b + llama3.1:8b-instruct-q4_K_M` | 0 | 0 | 1 | 0 | 0 | 1 | 0 | 0 |
| `groq · openai/gpt-oss-120b` | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 2 |
| `ollama · llama3.1:8b-instruct-q4_K_M` | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 3 |
| `ollama · gemma3:4b` | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 2 |
| `ollama · qwen3.5:4b` | 0 | 0 | 0 | 0 | 1 | 2 | 0 | 3 |
| `groq · allam-2-7b` | 0 | 0 | 1 | 3 | 4 | 0 | 0 | 11 |
| `ollama · qwen3:4b` | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 5 |

## Per ticker (sections passed / seconds)

| Configuration | AAPL | JPM | MSFT | TSLA |
|---|---|---|---|---|
| `groq · openai/gpt-oss-20b` | 5/5 · 8.3s | 5/5 · 7.4s | 4/5 · 18.5s | 5/5 · 14.2s |
| `groq · qwen/qwen3.8-27b` | 5/5 · 7.8s | 5/5 · 11.5s | 4/5 · 15.5s | 5/5 · 16.0s |
| `ollama · llama3.2:3b` | 5/5 · 28.5s | 5/5 · 32.9s | 4/5 · 45.2s | 5/5 · 29.5s |
| `ollama · phi4-mini` | 5/5 · 34.4s | 5/5 · 35.7s | 4/5 · 50.2s | 5/5 · 37.2s |
| `ollama · qwen3.5:4b + llama3.1:8b-instruct-q4_K_M` | 5/5 · 192.4s | 5/5 · 122.8s | 5/5 · 148.7s | 4/5 · 133.9s |
| `groq · openai/gpt-oss-120b` | 5/5 · 9.6s | 5/5 · 14.0s | 3/5 · 22.2s | 5/5 · 95.8s |
| `ollama · llama3.1:8b-instruct-q4_K_M` | 5/5 · 112.6s | 5/5 · 115.3s | 3/5 · 184.3s | 5/5 · 175.5s |
| `ollama · gemma3:4b` | 4/5 · 213.3s | 5/5 · 37.0s | 3/5 · 37.1s | 4/5 · 29.8s |
| `ollama · qwen3.5:4b` | 4/5 · 52.5s | 5/5 · 46.2s | 3/5 · 53.6s | 3/5 · 44.6s |
| `groq · allam-2-7b` | 1/5 · 17.0s | 2/5 · 14.8s | 4/5 · 17.9s | 1/5 · 20.5s |
| `ollama · qwen3:4b` | 0/5 · 592.9s | — | — | — |

## Bugs this experiment found in production code

These cause held reports regardless of which model is chosen, so they come first.

> **Update, 2026-11-22:** bugs 1 and 2 are fixed. Ollama calls now send `num_ctx` 8192, and
> a number written as part of a company or segment name is no longer graded as a figure.
> Re-checking the saved MSFT narratives, 9 of the 10 sections that failed only on "365" now
> pass; the tenth also has a genuinely untraceable "30%". The tables below are from the
> runs before the fix.

1. **The Ollama context size is never set.** The client inherits Ollama's 4,096-token
   default. A verdict prompt with the model's earlier narratives reached 4,274 tokens and
   Ollama rejected it, which caused 3 of `gemma3:4b`'s failures. The production models fit
   today only because their earlier sections are shorter. Fix: set `num_ctx` to 8192 in
   `agent/llm/client.py`.
2. **The grounding check rejects "Microsoft 365".** The 10-K segment name is humanized as
   "Microsoft Three Six Five", so a correctly written "365" doesn't trace. That caused 10 of
   the 13 MSFT section failures across all models. Fix: keep digits in segment names in
   `agent/data/segments.py`, or index numbers in segment names as citable labels.
3. **The "segments claimed missing" rule misses reversed wording.** `phi4-mini` wrote
   "cannot see the business's segment mix" after using it, and the rule didn't catch it.
4. **There is no output-length cap.** A rambling model held one call for 3 minutes. Fix: set
   `num_predict`, for example to 600 tokens.
5. **`think=False` is not enough for `qwen3:4b`.** It ignores the flag on Ollama 0.40.17 and
   writes its reasoning into the answer.

## Cheaper speed-ups for the local production pair

- **Order sections by model.** Flags and valuation first on the 4B model, then moat,
  business and verdict on the 8B model. The two models currently evict each other from GPU
  memory four times per report, which cost about 80 seconds on AAPL.
- **Fit the 8B model fully on the GPU.** It is 5.6 GB loaded, so a quarter runs on the CPU.
  Ollama's 8-bit key-value cache may bring it under 6 GB.

## What the pass rate does not show

Every model's numbers were real, but the smaller local models made reasoning errors the
check cannot see: a revenue share attached to the wrong segment, a CAGR comparison read
backwards, claims about "regulatory protection" that appear in no fact. The Groq models and
the local production pair had none in the sections read. Before switching models, a human
should review a larger sample against a scored rubric.

## Limits

Four tickers, one run each, so a one-section difference is within noise. Pass rates measure
grounding, not analytical quality. Groq timings exclude free-tier rate-limit waits, which
added 39 to 139 seconds a report. Six local models that fit this hardware were left out to
save download time: `mistral:7b`, `qwen2.5:7b`, `qwen3:8b`, `granite3.3:8b`,
`deepseek-r1:8b` and `qwen3.5:9b`.
