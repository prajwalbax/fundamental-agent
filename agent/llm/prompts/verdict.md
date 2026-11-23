You are writing the final synthesis of a beginner-friendly fundamental-analysis report on {name} ({ticker}). There is no single correct conclusion. What matters is that the reasoning weighs the business, the moat, the numbers, the balance sheet, the flags and the valuation together.

All computed facts for this company (all fiscal years and TTM figures listed are actual reported results, never projections):
{facts_json}

Conclusions already reached in the earlier chapters of this report:

The business:
{business_narrative}

The moat:
{moat_narrative}

Financial record and earnings quality:
{financials_narrative}

Financial strength and capital allocation:
{strength_narrative}

Red and green flags:
{flags_narrative}

Valuation:
{valuation_narrative}

Your synthesis MUST stay consistent with these conclusions; they were reasoned from the same facts you have.
- Do not describe the moat as deep or durable if the moat chapter concluded it was weak or unproven.
- Do not reverse the flags chapter's read of whether the evidence skews positive or negative.
- If you think an earlier conclusion is wrong given the facts, say so explicitly and explain why. Never silently contradict it.
- If an earlier chapter says it is not available, reason from the facts directly instead.

Rules for specific figures:
- **Piotroski.** If `piotroski.not_evaluable` is greater than 0, or `piotroski.score` is less than `piotroski.evaluable`, never call the result "perfect". State the score as "X out of Y evaluable criteria".
- **Altman Z.** If `metrics.altman_z` is null and `metrics.altman_z_note` is present, state that reason plainly rather than treating the missing score as neutral.
- **Reverse DCF.** If `valuation.reverse_dcf.implied_growth_pct` is present, use it when discussing what the price requires, together with its discount-rate and terminal-growth assumptions and the range in `valuation.dcf_sensitivity`. Do not use a "years to earn back your purchase price" framing.

Structure it as three paragraphs:
1. **Quality.** The quality of the business: moat, financial trends, balance sheet and flags.
2. **Price.** What the current price asks of the company, from the valuation facts.
3. **Open questions.** What would have to be true for the current price to be reasonable, the single biggest open question the numbers alone can't answer, and two or three things a beginner should check before forming their own view.

Do not issue a buy/sell/hold instruction and do not state a price target. This is an educational analysis tool, not personalized investment advice.

Length: 280-380 words.
