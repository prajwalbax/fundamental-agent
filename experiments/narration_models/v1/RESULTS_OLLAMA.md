# Narration model benchmark: local Ollama models

_Run on 2026-11-22. Raw data: `results.json`. Harness: `bench.py`. Tables: `report.py results.json`._

## What was tested

The question: which local model should write the five narrative sections (business, moat,
flags, valuation, verdict) on this laptop, under the production grounding check?

| Item | Value |
|---|---|
| GPU | NVIDIA RTX 3050 Laptop, 6 GB |
| CPU / RAM | AMD Ryzen 7 7445HS / 15 GB |
| Ollama | 0.40.17, default 4,096-token context |
| Inputs | The 4 frozen golden records: AAPL, MSFT, JPM, TSLA |
| Per configuration | 4 reports × 5 sections = 20 narrated sections |
| Settings | Production prompts, temperature 0.2, seed 42, one corrective retry |

Each model ran as a single-model configuration that writes all five sections. The current
production pair (`qwen3.5:4b` for flags and valuation, `llama3.1:8b` for the rest) ran as
the baseline. A report counts as **released** only if all five sections pass the
grounding check; otherwise production would hold it.

**Out of scope by choice:** `mistral:7b`, `qwen2.5:7b`, `qwen3:8b`, `granite3.3:8b`,
`deepseek-r1:8b` and `qwen3.5:9b` fit this hardware but were dropped to save download
time at about 3.5 MB/s.

## Headline findings

1. **`llama3.2:3b` and `phi4-mini` match the production pair's pass rate at about a
   quarter of the time.** All three released 3 of 4 reports and passed 19 of 20
   sections. The small models took 31 to 37 seconds per report against 141 seconds.
2. **Passing the grounding check is not the same as being right.** The small models write
   fewer substantive sections. `llama3.2:3b` cited a 10-K segment figure in only 1 of 5
   business and moat sections, against 6 of 6 for the production pair. Spot checks found
   reasoning errors with correct numbers, which the check cannot catch (examples below).
3. **The production pair is still the most careful writer, and it is slow because of
   hardware.** `llama3.1:8b` is 5.6 GB loaded, so a quarter of it runs on the CPU
   (10 tokens/sec). The two models also evict each other from GPU memory between sections.
4. **`qwen3:4b` is unusable as configured.** It ignores `think=False` on this Ollama
   version, so its hidden reasoning lands in the answer (median 2,211 words a section).
   It passed 0 of 5 sections on AAPL in 593 seconds and was stopped after one ticker.
5. **`gemma3:4b` exposed a production bug.** Three of its four verdicts failed in about
   one second with no output. The client never sets Ollama's context size, so the
   4,096-token default applies. The verdict prompt plus the model's own earlier
   narratives reached 4,274 tokens, and Ollama rejected it. The same prompt works at
   8,192. The production models fit today only because their earlier sections are shorter.
6. **Most MSFT failures are the guard's false alarm.** Models correctly write "Microsoft
   365", but the 10-K segment name comes out as "Microsoft Three Six Five", so "365" doesn't
   trace to the record. Ignoring only that, `llama3.2:3b`, `phi4-mini` and `llama3.1:8b`
   alone would release all 4 reports. The production pair stays at 3 of 4, because its one
   failure, TSLA valuation, is a real one.

## Recommendation

- **Keep the production pair for now** if accuracy matters more than speed. It had the
  fewest reasoning errors in spot checks and the most thorough use of segment data.
- **Fix the context-size bug first** (`num_ctx` 8192 in `agent/llm/client.py`). It is a
  latent cause of held reports for every model.
- **Speed up the production pair cheaply** by ordering sections by model so the GPU loads
  each model once per report, not four times.
- **`phi4-mini` is the best small candidate** to evaluate further. It passed 19 of 19 on
  first try where it passed, cited the most figures per section (median 4), and used
  segment data in 5 of 5 business and moat sections. Its reasoning errors need a larger
  sample and a human review before it replaces the 8B model.

## Summary (ranked by reports released, then sections passed, then speed)

| Rank | Configuration | GPU share | Loaded GB | Reports released | Released, ignoring the Microsoft 365 false alarm | Sections passed | Passed first try | Median tok/s | Median s/report | Median words/section |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `llama3.2:3b` | 100% | 2.56 | 3/4 | 4/4 | 19/20 | 18/20 | 45.2 | 31.2 | 156 |
| 2 | `phi4-mini` | 100% | 3.1 | 3/4 | 4/4 | 19/20 | 19/20 | 37.7 | 36.5 | 156 |
| 3 | `qwen3.5:4b + llama3.1:8b-instruct-q4_K_M` | 75%/100% | 5.63/3.14 | 3/4 | 3/4 | 19/20 | 18/20 | 10.2 | 141.3 | 138 |
| 4 | `llama3.1:8b-instruct-q4_K_M` | 75% | 5.63 | 3/4 | 4/4 | 18/20 | 16/20 | 10.4 | 145.4 | 138 |
| 5 | `gemma3:4b` | 100% | 2.88 | 1/4 | 1/4 | 16/20 | 15/20 | 34.8 | 37.0 | 134 |
| 6 | `qwen3.5:4b` | 100% | 3.14 | 1/4 | 1/4 | 15/20 | 14/20 | 31.5 | 49.4 | 137 |
| 7 | `qwen3:4b` | 100% | 3.18 | 0/1 | 0/1 | 0/5 | 0/5 | 33.2 | 592.9 | 2211 |

## Depth and stability

| Configuration | Median figures cited per released section | Business/moat sections citing a 10-K segment figure | Slowest single section (s) |
|---|---|---|---|
| `llama3.2:3b` | 2 | 1/5 | 16.4 |
| `phi4-mini` | 4 | 5/5 | 15.1 |
| `qwen3.5:4b + llama3.1:8b-instruct-q4_K_M` | 3 | 6/6 | 81.2 |
| `llama3.1:8b-instruct-q4_K_M` | 2.5 | 4/4 | 81.4 |
| `gemma3:4b` | 3.5 | 5/5 | 184.0 |
| `qwen3.5:4b` | 2 | 2/3 | 21.8 |
| `qwen3:4b` | 0 | — | 224.4 |

## Sections passed, by section (out of reports run)

| Configuration | business | moat | flags | valuation | verdict |
|---|---|---|---|---|---|
| `llama3.2:3b` | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `phi4-mini` | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `qwen3.5:4b + llama3.1:8b-instruct-q4_K_M` | 4/4 | 4/4 | 4/4 | 3/4 | 4/4 |
| `llama3.1:8b-instruct-q4_K_M` | 3/4 | 3/4 | 4/4 | 4/4 | 4/4 |
| `gemma3:4b` | 3/4 | 4/4 | 4/4 | 4/4 | 1/4 |
| `qwen3.5:4b` | 3/4 | 2/4 | 4/4 | 3/4 | 3/4 |
| `qwen3:4b` | 0/1 | 0/1 | 0/1 | 0/1 | 0/1 |

## Why sections failed (final attempt, count of failed sections per reason)

| Configuration | advice language | field names quoted | no output | period called projected | ungrounded number |
|---|---|---|---|---|---|
| `llama3.2:3b` | 0 | 0 | 0 | 0 | 1 |
| `phi4-mini` | 0 | 0 | 0 | 0 | 1 |
| `qwen3.5:4b + llama3.1:8b-instruct-q4_K_M` | 0 | 0 | 0 | 0 | 1 |
| `llama3.1:8b-instruct-q4_K_M` | 0 | 0 | 0 | 0 | 2 |
| `gemma3:4b` | 0 | 0 | 3 | 0 | 1 |
| `qwen3.5:4b` | 0 | 0 | 1 | 1 | 3 |
| `qwen3:4b` | 1 | 3 | 0 | 0 | 5 |

## First-draft problems (count of sections per reason, before the corrective retry)

| Configuration | advice language | field names quoted | no output | period called projected | segments claimed missing | ungrounded number |
|---|---|---|---|---|---|---|
| `llama3.2:3b` | 0 | 0 | 0 | 0 | 0 | 2 |
| `phi4-mini` | 0 | 0 | 0 | 0 | 0 | 1 |
| `qwen3.5:4b + llama3.1:8b-instruct-q4_K_M` | 0 | 1 | 0 | 1 | 0 | 0 |
| `llama3.1:8b-instruct-q4_K_M` | 0 | 1 | 0 | 0 | 1 | 3 |
| `gemma3:4b` | 0 | 0 | 3 | 0 | 0 | 2 |
| `qwen3.5:4b` | 0 | 0 | 1 | 2 | 0 | 3 |
| `qwen3:4b` | 1 | 1 | 0 | 0 | 0 | 5 |

## Per ticker (sections passed / seconds)

| Configuration | AAPL | JPM | MSFT | TSLA |
|---|---|---|---|---|
| `llama3.2:3b` | 5/5 · 28.5s | 5/5 · 32.9s | 4/5 · 45.2s | 5/5 · 29.5s |
| `phi4-mini` | 5/5 · 34.4s | 5/5 · 35.7s | 4/5 · 50.2s | 5/5 · 37.2s |
| `qwen3.5:4b + llama3.1:8b-instruct-q4_K_M` | 5/5 · 192.4s | 5/5 · 122.8s | 5/5 · 148.7s | 4/5 · 133.9s |
| `llama3.1:8b-instruct-q4_K_M` | 5/5 · 112.6s | 5/5 · 115.3s | 3/5 · 184.3s | 5/5 · 175.5s |
| `gemma3:4b` | 4/5 · 213.3s | 5/5 · 37.0s | 3/5 · 37.1s | 4/5 · 29.8s |
| `qwen3.5:4b` | 4/5 · 52.5s | 5/5 · 46.2s | 3/5 · 53.6s | 3/5 · 44.6s |
| `qwen3:4b` | 0/5 · 592.9s | — | — | — |

## Quality spot checks (AAPL and TSLA, read by hand)

These sections all **passed** the grounding check.

| Model | Section | Problem |
|---|---|---|
| `llama3.2:3b` | AAPL moat | Ignores the segment and gross-profit split the prompt asks for. Asserts "regulatory protection" and "significant market share", which are in no fact given. |
| `llama3.2:3b` | AAPL valuation | 69 words. Skips the sensitivity range and the historical P/E context. |
| `phi4-mini` | AAPL moat | Attaches iPhone's 53.1% revenue share to Services. Then says it "cannot see the business's segment mix" after using it. |
| `gemma3:4b` | TSLA moat | Says a 5.2% CAGR is "inflated by" the 9.5% ex-latest-year CAGR. That is backwards: growth slowed in the latest year. |
| Production pair | AAPL moat | No errors found. Correctly ties the margin story to Services' 76.2% gross margin and 40.2% share of gross profit. |

The phi4-mini contradiction also shows a gap in the guard. Its "segments claimed missing"
rule looks for "segment" before "cannot see", so it misses "cannot see the business's
segment mix".

## Other observations

- **No output-length cap.** The client sets no `num_predict`. Single calls ran for 1.5 to
  3 minutes when `qwen3:4b` and `gemma3:4b` rambled. One AAPL section by `gemma3:4b`
  took 184 seconds.
- **Model swapping costs time.** The production pair took 192 seconds on AAPL against
  113 seconds for `llama3.1:8b` alone on the same record.
- **Load times** ranged from 5 seconds (`llama3.2:3b`) to 38 seconds (`gemma3:4b`) from
  disk. They are excluded from report times because each model was loaded once first.

## Limits of this test

- Four tickers, one run each. A one-section difference is within noise.
- The fixed seed makes runs repeatable on this machine, not across hardware.
- Pass rates measure grounding, not analytical quality. Quality was judged from a small
  hand-read sample, not a scored rubric.
- "Figures cited" counts numbers in released sections only, so a model that writes
  briefly and passes can look shallow and still be accurate.
