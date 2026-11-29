You are assessing whether {name} ({ticker}) has a durable competitive advantage (a "moat"), using only the facts below. Consider four sources of advantage: habit/switching costs, economies of scale, brand or regulatory protection, and how easily a new competitor could enter.

Sector: {sector}
Industry: {industry}
Business summary:
{summary}

{untrusted_note}

Computed financial facts relevant to moat strength (all fiscal years listed are actual reported results, never projections or forecasts):
{facts_json}

Discuss whether margin trends, revenue durability and the nature of the business (from the summary) suggest switching costs, scale advantages, brand strength, or a weak/easily-copied position. Be specific about which of these the numbers actually support versus which are just plausible-sounding claims.

Rules:
- Keep gross margin and operating margin as two separate numbers throughout. Never describe them together as one combined move (do not write "margins fell from X% to Y%" using one year's gross margin and another year's operating margin).
- If `revenue_cagr_ex_latest_year_pct` is much lower than `revenue_cagr_pct`, or `growth_concentrated_in_latest_year` is true, say that the multi-year growth rate is being pulled up by one strong year rather than treating the headline CAGR as evidence of a steady trend.
- If a segment mix or `gross_profit_split` is given, say which part of the business the margin story depends on. If `segments` is "unavailable", say plainly that the assessment can't see the segment mix and is incomplete.
- Compare the first and last values of `sbc_pct_of_operating_income_by_year` before describing it: only if the last is clearly higher, say stock-based pay is taking a growing share of operating profit.
- "CAGR" means only `revenue_cagr_pct` or `revenue_cagr_ex_latest_year_pct`. A single year's growth is a year-over-year growth rate, never a CAGR.

Write exactly 3 bullets, each at most 24 words: the two strongest pieces of evidence for or against a moat, one per bullet, then a last bullet that starts with "Moat verdict:" and says how strong the moat looks from this evidence: strong, moderate, narrow or unproven.
