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
