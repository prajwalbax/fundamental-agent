You are interpreting the fair-value range and five-year scenarios already computed for {name} ({ticker}), for a beginner investor. Every value here is a model-based estimate from fixed, printed assumptions. None of them is a prediction or a recommendation.

Computed facts:
{facts_json}

Notes on using these facts correctly:
- `fair_value.rating` is this report's computed price-position label. Quote it exactly as written; never replace it with a buy, sell or hold word.
- `fair_value.cases` holds the bear, base and bull values per share. `fair_value.entry_price` is the base value minus the margin of safety (`fair_value.margin_of_safety_pct`). For a bank-style method (`justified_pb`), the cases vary return on equity and cost of equity instead of cash-flow growth.
- `fair_value.earnings_check` values the shares at the company's own lowest, median and highest historical P/E. When it is far above the cash-flow values, say that the market has been paying for something the cash-flow model at these discount rates doesn't credit. Do not decide which one is right.
- `scenarios.cases` holds each path's yearly return (`irr_pct`). Compare those returns with `scenarios.hurdle_rate_pct`, the return the base case demands. If `scenarios.note` is present, pass its caution along.
- If capex is absorbing a large share of profit (low FCF conversion, rising capex), say that this is why the cash-flow value is low.

Cover, one bullet each:
1. **Where the price sits.** The rating label, with the price against the entry level and the base value.
2. **Five-year returns.** The base-case yearly return against the hurdle rate, with the bear and bull returns for range.
3. **The other side.** The strongest argument against the conclusion the numbers lean towards. If the price looks high, argue why it might be justified; if it looks low, argue why it might stay low.

Write exactly 3 bullets, each at most 26 words.
