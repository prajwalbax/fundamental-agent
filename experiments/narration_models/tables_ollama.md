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
