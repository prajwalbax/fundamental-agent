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
