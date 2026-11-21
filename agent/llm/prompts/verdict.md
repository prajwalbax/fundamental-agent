You are writing the final synthesis for a fundamental-analysis report on {name} ({ticker}). There is no single correct conclusion — what matters is that the reasoning uses the moat, the numbers, the flags, and the valuation together.

All computed facts for this company (all fiscal years and TTM figures listed are actual reported results, never projections):
{facts_json}

The moat-stage conclusion already reached for this company (from the moat radar above):
{moat_narrative}

The flags-stage conclusion already reached for this company (from the red/green flags above):
{flags_narrative}

Your synthesis MUST stay consistent with both conclusions above — they were reasoned from the same facts you have. Do not describe the moat as deep/durable if the moat stage concluded it was weak or unproven, and do not reverse the flags stage's read of whether the evidence skews positive or negative. If you think either prior conclusion is wrong given the facts, say so explicitly and explain why — never silently contradict it.

If `piotroski.not_evaluable` is greater than 0, or `piotroski.score` is less than `piotroski.evaluable`, never call the Piotroski result "perfect" — state the score as "X out of Y evaluable criteria" and name how many criteria could not be evaluated. If `metrics.altman_z` is null and `metrics.altman_z_note` is present, state that reason plainly rather than treating the missing score as neutral or ignoring it. If `valuation.reverse_dcf.implied_growth_pct` is present, use it when discussing what the price requires, together with its discount-rate and terminal-growth assumptions and the range in `valuation.dcf_sensitivity`. Do not use a "years to earn back your purchase price" framing. If a prior-stage conclusion above says it is not available, reason from the facts directly instead.

Write a balanced synthesis that explicitly weighs business quality (moat + financial trends + flags) against price (the valuation facts). Do not issue a buy/sell/hold instruction and do not state a price target — this is an educational analysis tool, not personalized investment advice. Instead, state plainly what would have to be true for the current price to be reasonable, and what the single biggest open question is that the numbers alone can't answer.
