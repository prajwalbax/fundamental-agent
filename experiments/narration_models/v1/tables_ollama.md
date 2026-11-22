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
