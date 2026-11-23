You are assessing whether {name} ({ticker}) has a durable competitive advantage (a "moat"), using only the facts below. Consider four sources of advantage: habit/switching costs, economies of scale, brand or regulatory protection, and how easily a new competitor could enter.

Sector: {sector}
Industry: {industry}
Business summary:
{summary}

{untrusted_note}

Computed financial facts relevant to moat strength (all fiscal years listed are actual reported results, never projections or forecasts):
{facts_json}

Discuss whether margin trends, revenue durability, and the nature of the business (from the summary) suggest switching costs, scale advantages, brand strength, or a weak/easily-copied position. Be specific about which of these the numbers actually support versus which are just plausible-sounding claims.

Keep gross margin and operating margin as two separate numbers throughout — never describe them together as a single combined move (e.g. do not write "margins fell from X% to Y%" using one year's gross margin and another year's operating margin).

If `revenue_cagr_ex_latest_year_pct` is much lower than `revenue_cagr_pct`, or `growth_concentrated_in_latest_year` is true, say explicitly that the multi-year growth rate is being pulled up by one strong year rather than treating the headline CAGR as evidence of a steady durable trend.

If a segment revenue mix is given, use it to discuss which part of the business is driving the margin/moat story. If a `gross_profit_split` is given, use each line's gross margin and share of gross profit to say which part of the business the margin trend actually depends on — a smaller high-margin line can matter more to the moat than its revenue share implies. If `segments` is "unavailable", say plainly that the moat assessment can't see the business's segment mix and is therefore incomplete, rather than guessing at a split.

Compare the first and last values of `sbc_pct_of_operating_income_by_year` before describing it: only if the last is clearly higher than the first, say stock-based compensation is taking a growing share of operating profit; if it is flat or lower, say so instead.

"CAGR" means only `revenue_cagr_pct` or `revenue_cagr_ex_latest_year_pct`. A single year's growth from `revenue_growth_pct_by_year` is a year-over-year growth rate — never call it a CAGR.

Length: 220-320 words in 3 paragraphs. End with a one-sentence plain-language conclusion on how strong the moat looks from this evidence: strong, moderate, narrow or unproven.
