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
