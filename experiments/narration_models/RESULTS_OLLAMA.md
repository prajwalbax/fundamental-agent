# Narration model benchmark: local Ollama models (rerun after fixes)

_Rerun on 2026-11-22. Raw data: `results.json`. First-round report and data: `v1/`.
Harness: `bench.py`. Tables: `report.py results.json --after-fix`._

## What changed since the first round

The models, inputs and settings are the same. The production code under test is not:

| Fix | What it removed |
|---|---|
| Ollama context window set to 8,192 tokens (was the 4,096 default) | Verdict prompts rejected as too long once they carry the earlier narratives |
| A number inside a company or segment name is not graded as a figure | "Microsoft 365" failing MSFT sections |
| The noun "growth" is not a direction word; the nearest direction word governs a "from X to Y" | Correct sentences flagged as contradicting their own numbers |
| A hyphen after a letter or digit is not a minus sign | "FY2024-2025" and "3-for-1" read as negative numbers |

The harness's warm-up now loads each model at the same 8,192-token context as the real
calls, so placement and timing reflect production.

**Runs are deterministic.** With a fixed seed, a section whose prompt and model are unchanged
produces the same text as in the first round. The rerun therefore measures the fixes, not a
fresh sample of each model's behaviour.

**Scope:** the production pair (`qwen3.5:4b` + `llama3.1:8b`) was dropped from the rerun by
request after 2 of 4 tickers, both passing 5 of 5. Its first-round result was 19 of 20
sections and 3 of 4 reports. `qwen3:4b` ran on AAPL only, as before.

| Item | Value |
|---|---|
| GPU | NVIDIA RTX 3050 Laptop, 6 GB |
| Ollama | 0.40.17, context 8,192 tokens |
| Inputs | The 4 frozen golden records: AAPL, MSFT, JPM, TSLA |
| Per configuration | 4 reports × 5 sections = 20 narrated sections |
| Settings | Production prompts, temperature 0.2, seed 42, one corrective retry |

## Headline findings

1. **The fixes lifted three models to a perfect pass rate.** `qwen3.5:4b` went from 15 to 20
   of 20, `gemma3:4b` from 16 to 20, and `llama3.1:8b` from 18 to 20. All three would now
   release every report.
2. **`qwen3.5:4b` is now the strongest local model.** It passed all 20 sections on the first
   try, runs fully on the GPU, and took 44 seconds a report, about a third of `llama3.1:8b`'s
   time. It was also the only local model to read TSLA's growth trend correctly (finding 3).
3. **A passing section can still be wrong.** TSLA's CAGR excluding the latest year (9.5%) is
   higher than the full CAGR (5.2%), so growth slowed. `llama3.1:8b`, `gemma3:4b` and
   `phi4-mini` all wrote that the CAGR is "pulled up by one strong year", which is backwards.
   The grounding check can't see this because every number is real.
4. **The cause is partly the prompt.** The moat prompt tells the model to say "pulled up by
   one strong year" when the ex-latest CAGR is *lower*, and never covers the opposite case.
   Smaller models apply the phrase anyway.
5. **`llama3.2:3b` and `phi4-mini` still lose one section each, for real reasons.**
   `llama3.2:3b` wrote "Dynamics 365", a real Microsoft product that is not in the 10-K's
   segment names, so the number comes from the model's own knowledge. `phi4-mini` quoted an
   internal field name.
6. **The bigger context costs the 8B model GPU space.** `llama3.1:8b` now loads at 6.2 GB with
   68% on the GPU (was 5.6 GB and 75%). Its median report time held at 145 seconds.

7. **`qwen3:4b` is still unusable.** It ignores `think=False`, so its reasoning lands in the
   answer (455 to 937 words a section). It passed 0 of 5 sections on AAPL in 322 seconds,
   failing on field names, advice language and overstated scores.

## Recommendation

- **Use `qwen3.5:4b` for all five sections** as the local default, pending a larger review. It
  is the only local model that was perfect, fast and right on the TSLA trend test.
- **Keep `llama3.1:8b` as the fallback,** not the default. It also passes everything, but it is
  three times slower and misread the TSLA trend.
- **Compute the growth direction in Python.** Add a "growth slowed in the latest year" flag to
  the record, state both cases in the moat prompt, and let the guard reject "pulled up by"
  when the flag says otherwise. This follows the design's rule that the model never derives a
  conclusion from numbers.

## Summary (ranked by reports released, then sections passed, then speed)

| Rank | Configuration | GPU share | Loaded GB | Reports released | Sections passed | Passed first try | Median tok/s | Median s/report | Median words/section |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `gemma3:4b` | 100% | 2.89 | 4/4 | 20/20 | 19/20 | 34.8 | 39.8 | 144 |
| 2 | `qwen3.5:4b` | 100% | 3.36 | 4/4 | 20/20 | 20/20 | 31.6 | 44.0 | 162 |
| 3 | `llama3.1:8b-instruct-q4_K_M` | 68% | 6.19 | 4/4 | 20/20 | 18/20 | 9.4 | 144.9 | 142 |
| 4 | `llama3.2:3b` | 100% | 3.12 | 3/4 | 19/20 | 19/20 | 46.1 | 29.5 | 132 |
| 5 | `phi4-mini` | 100% | 3.64 | 3/4 | 19/20 | 19/20 | 37.8 | 34.9 | 166 |
| 6 | `qwen3:4b` | 100% | 3.88 | 0/1 | 0/5 | 0/5 | 34.4 | 322.2 | 711 |

## Depth and stability

| Configuration | Median figures cited per released section | Business/moat sections citing a 10-K segment figure | Slowest single section (s) |
|---|---|---|---|
| `gemma3:4b` | 3.5 | 6/6 | 14.7 |
| `qwen3.5:4b` | 3.0 | 4/6 | 13.2 |
| `llama3.1:8b-instruct-q4_K_M` | 4.0 | 6/6 | 68.5 |
| `llama3.2:3b` | 2 | 5/5 | 9.3 |
| `phi4-mini` | 2 | 4/5 | 15.9 |
| `qwen3:4b` | 0 | — | 87.7 |

## Sections passed, by section (out of reports run)

| Configuration | business | moat | flags | valuation | verdict |
|---|---|---|---|---|---|
| `gemma3:4b` | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `qwen3.5:4b` | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `llama3.1:8b-instruct-q4_K_M` | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `llama3.2:3b` | 3/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| `phi4-mini` | 4/4 | 3/4 | 4/4 | 4/4 | 4/4 |
| `qwen3:4b` | 0/1 | 0/1 | 0/1 | 0/1 | 0/1 |

## Why sections failed (final attempt, count of failed sections per reason)

| Configuration | advice language | field names quoted | overstated score | payback framing | ungrounded number |
|---|---|---|---|---|---|
| `gemma3:4b` | 0 | 0 | 0 | 0 | 0 |
| `qwen3.5:4b` | 0 | 0 | 0 | 0 | 0 |
| `llama3.1:8b-instruct-q4_K_M` | 0 | 0 | 0 | 0 | 0 |
| `llama3.2:3b` | 0 | 0 | 0 | 0 | 1 |
| `phi4-mini` | 0 | 1 | 0 | 0 | 0 |
| `qwen3:4b` | 2 | 2 | 2 | 1 | 1 |

## First-draft problems (count of sections per reason, before the corrective retry)

| Configuration | advice language | field names quoted | overstated score | payback framing | refusal | segments claimed missing | ungrounded number |
|---|---|---|---|---|---|---|---|
| `gemma3:4b` | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `qwen3.5:4b` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `llama3.1:8b-instruct-q4_K_M` | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| `llama3.2:3b` | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| `phi4-mini` | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| `qwen3:4b` | 2 | 1 | 1 | 1 | 1 | 0 | 1 |

## Per ticker (sections passed / seconds)

| Configuration | AAPL |
|---|---|
| `gemma3:4b` | 5/5 · 47.5s |
| `qwen3.5:4b` | 5/5 · 42.5s |
| `llama3.1:8b-instruct-q4_K_M` | 5/5 · 117.3s |
| `llama3.2:3b` | 5/5 · 29.0s |
| `phi4-mini` | 5/5 · 34.2s |
| `qwen3:4b` | 0/5 · 322.2s |

## Not run

- `qwen3.5:4b + llama3.1:8b-instruct-q4_K_M`: dropped from the rerun by request after 2 tickers (AAPL 5/5, JPM 5/5); first-round result: 19/20 sections, 3/4 reports

## Limits of this test

- Four tickers, one deterministic run each. A one-section difference is within noise.
- Pass rates measure grounding, not analytical quality. Quality was judged from hand-read
  samples, mainly the AAPL and TSLA moat sections.
- Six local models that fit this hardware were not tested: `mistral:7b`, `qwen2.5:7b`,
  `qwen3:8b`, `granite3.3:8b`, `deepseek-r1:8b` and `qwen3.5:9b`.
