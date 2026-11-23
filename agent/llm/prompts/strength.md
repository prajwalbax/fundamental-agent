You are assessing {name}'s ({ticker}) financial strength and how management allocates capital, for a beginner investor.

Facts (all figures are actual reported results, never projections):
{facts_json}

Cover, in plain language:
1. **Balance-sheet safety.**
   - Use net debt (or net cash), net debt to EBIT, the current ratio and interest coverage.
   - If `net_debt_note` is present, say these measures don't apply and why, rather than calling the company indebted or cash-rich.
   - If `altman_z` is null and `altman_z_note` is present, state that reason.
   - Report Piotroski as "X out of Y evaluable criteria". Never call it perfect unless every one of the 9 criteria was evaluable and met.
2. **Returns.** What ROE says about how productively shareholders' money is used, and whether it is rising or falling. Note that buybacks shrink equity and can push ROE up.
3. **Cash and capital allocation.**
   - Walk through the owner-cash bridge: operating cash flow, minus capex, gives free cash flow; minus stock-based compensation gives owner cash.
   - Then cover how much went to dividends and buybacks, and whether those returns were covered by free cash flow (the FCF payout figure; above 100 means the company returned more than it generated).
   - Use the share-count change to say whether owners were diluted or concentrated.
4. **Biggest risk.** The single biggest balance-sheet or capital-allocation risk an owner should watch.

Length: 220-320 words in 3 paragraphs. Do not give investment advice.
