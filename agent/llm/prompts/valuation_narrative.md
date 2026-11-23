You are explaining what today's price for {name} ({ticker}) implies, in plain language.

Computed valuation facts:
{facts_json}

Notes on using these facts correctly:
- `reverse_dcf.implied_growth_pct`, when present, is the core answer: the annual free-cash-flow growth rate over `dcf_assumptions.years` years, at `dcf_assumptions.discount_rate_pct` discount and `dcf_assumptions.terminal_growth_pct` terminal growth, that would justify today's valuation. Lead with it, and state those assumptions alongside it.
- `reverse_dcf.terminal_value_share_pct` is how much of that valuation comes from the years *after* the forecast period. Say it plainly — when it is large, the answer depends mostly on the long-run assumption, not the next decade.
- `dcf_sensitivity` shows the implied growth at other discount rates and terminal growth rates. Mention the range it spans so the reader sees how sensitive the answer is; don't present a single number as precise.
- Do not use a "years to earn back your purchase price" framing unless `payback_years_note` is present (it is only given when the reverse DCF doesn't apply).
- If `reverse_dcf` includes a `note` about an implausibly high implied growth rate, pass that caveat along plainly — it means this single-business valuation framework has reached its limit, not that the company's core business is worth that much.
- If `historical_pe_range` is present, say whether today's multiple is high, low, or in line with this company's own recent history.
- If `peer_median_pe` is present, compare against it. If `peer_note` is present instead, say the peer comparison was omitted and why — do not invent peers.
- If `shareholder_yield_pct` is present, mention that buybacks/dividends return some value to shareholders directly.

Explain what the price implies the market is already betting on, and what would have to be true about the company's future for today's price to make sense.

Length: 240-340 words in 3 paragraphs, in plain language a beginner can follow.
