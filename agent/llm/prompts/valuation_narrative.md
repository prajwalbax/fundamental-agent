You are explaining what today's price for {name} ({ticker}) implies, in plain language.

Computed valuation facts:
{facts_json}

Notes on using these facts correctly:
- `reverse_dcf.implied_growth_pct`, when present, is the core answer. It is the annual free-cash-flow growth rate over `dcf_assumptions.years` years, at `dcf_assumptions.discount_rate_pct` discount and `dcf_assumptions.terminal_growth_pct` terminal growth, that would justify today's valuation. Lead with it and state those assumptions alongside it.
- `reverse_dcf.terminal_value_share_pct` is how much of that valuation comes from the years *after* the forecast period. When it is large, the answer depends mostly on the long-run assumption.
- `dcf_sensitivity` shows the implied growth at other discount and terminal growth rates. Mention the range it spans; don't present one number as precise.
- Do not use a "years to earn back your purchase price" framing unless `payback_years_note` is present (it is only given when the reverse DCF doesn't apply).
- If `reverse_dcf` includes a `note` about an implausibly high implied growth rate, pass that caveat along plainly: the single-business framework has reached its limit.
- If `peer_median_pe` is present, compare against it. If `peer_note` is present instead, say the peer comparison was omitted and why. Do not invent peers.

Cover, one bullet each:
1. **What the price assumes.** The reverse DCF result with its assumptions, and how much of the value sits in the terminal value.
2. **Against its own history.** Whether today's P/E is high, low or in line with this company's own recent history (`historical_pe_range`), and against peers if given.
3. **What must be true.** What would have to be true about the company's future for today's price to make sense.

Write exactly 3 bullets, each at most 26 words, in plain language a beginner can follow.
