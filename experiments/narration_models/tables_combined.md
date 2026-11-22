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
