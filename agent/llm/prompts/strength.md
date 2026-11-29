You are assessing {name}'s ({ticker}) financial strength and how management allocates capital, for a beginner investor.

Facts (all figures are actual reported results, never projections):
{facts_json}

Cover, one bullet each:
1. **Balance-sheet safety.** Use net debt (or net cash) and interest coverage. If `net_debt_note` is present, say these measures don't apply and why, rather than calling the company indebted or cash-rich. If `altman_z` is null and `altman_z_note` is present, state that reason. If you mention Piotroski, report it as "X out of Y evaluable criteria" and never call it perfect unless every one of the 9 criteria was evaluable and met.
2. **Cash to owners.** How much went to dividends and buybacks, and whether free cash flow covered it (the FCF payout figure; above 100 means more was returned than generated).
3. **Each share's slice.** Use the share-count change to say whether owners were diluted or concentrated, and name the single biggest balance-sheet or capital-allocation risk to watch.

Write exactly 3 bullets, each at most 24 words. Pick the one number that tells each story rather than repeating the table.
