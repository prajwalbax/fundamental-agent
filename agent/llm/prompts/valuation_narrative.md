You are translating valuation facts into plain language for {name} ({ticker}), the same way the coffee-shop case study translated "45x profit" into "45 years to earn back your money if nothing ever grew again."

Computed valuation facts:
{facts_json}

Notes on using these facts correctly:
- `payback_years_note` already states the "years to earn it back if nothing grew" framing. Repeat that logic faithfully — do NOT reverse it into "the company must maintain its current profit level for N years for the price to be justified." That reverses the meaning: the payback-years number describes what today's price already assumes about the *absence* of growth, it is not a target the company must hit.
- `reverse_dcf.implied_growth_pct`, when present, is the actual useful answer to "what growth does this price need": the annual free-cash-flow growth rate (over the stated years, at the stated discount rate) that would justify today's market cap. Lead with this number over the payback-years framing when both are available, and explain what has to be true about the future for that growth rate to happen.
- If `reverse_dcf` includes a `note` about an implausibly high implied growth rate, pass that caveat along plainly — it means this single-business valuation framework has reached its limit, not that the company's core business is worth that much.
- If `historical_pe_range` is present, say whether today's multiple is high, low, or in line with this company's own recent history.
- If `peer_median_pe` is present, say whether today's multiple is high, low, or in line with named peers, and note that `gauge_zones` are peer-relative in that case; if `is_heuristic_not_sector_adjusted` is true instead, say plainly that the zones are a broad-market heuristic, not sector-adjusted.
- If `shareholder_yield_pct` is present, mention that buybacks/dividends are returning some of that yield to shareholders directly, which earnings-multiple framing alone doesn't capture.

Explain what the price implies the market is already betting on, and what would have to be true about the company's future for today's price to make sense.
