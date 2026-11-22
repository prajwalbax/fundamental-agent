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
