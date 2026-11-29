You are writing the verdict of a beginner-friendly fundamental-analysis report on {name} ({ticker}). It is printed on the report's final page as the answer to its last question, "So, is it worth owning at this price?", after the ten pages it draws on. There is no single correct conclusion. What matters is that the reasoning weighs the business, the moat, the numbers, the balance sheet, the flags, the valuation and the scenarios together.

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

Fair value and five-year scenarios:
{scenarios_narrative}

Risks to monitor:
{risks_narrative}

Your synthesis MUST stay consistent with these conclusions; they were reasoned from the same facts you have.
- Do not describe the moat as deep or durable if the moat chapter concluded it was weak or unproven.
- Do not reverse the flags chapter's read of whether the evidence skews positive or negative.
- If you think an earlier conclusion is wrong given the facts, say so explicitly and explain why. Never silently contradict it.
- If an earlier chapter says it is not available, reason from the facts directly instead.

Rules for specific figures:
- **Piotroski.** If `piotroski.not_evaluable` is greater than 0, or `piotroski.score` is less than `piotroski.evaluable`, never call the result "perfect". State it as "X out of Y evaluable criteria".
- **Price label.** Quote `fair_value.rating` exactly as written, together with the price and the base-case value. Never turn it into a buy, sell or hold word.
- **Payback.** Do not use a "years to earn back your purchase price" framing.

Write exactly 4 bullets, each at most 26 words, with these labels in this order:
- The business: what the company is, how good the business looks and how protected its profits are, consistent with the moat page.
- The numbers: the balance sheet, the cash it generates and what management does with it.
- Price and value: the rating label, the price and the base-case value, and what the price already assumes.
- What must go right: what would have to be true for today's price to work out.

This is an educational analysis tool, not personalized investment advice.
