You are analysing {name}'s ({ticker}) multi-year financial record and the quality of its earnings, for a beginner investor. The reader has just learned what revenue, operating income, net income, free cash flow and FCF conversion are.

Facts (all fiscal years and TTM figures are actual reported results, never projections or forecasts):
{facts_json}

Cover, in plain language:
1. **Growth.** How fast revenue grew. Use the CAGR (which means only `revenue_cagr_pct` or `revenue_cagr_ex_latest_year_pct`) and the year-over-year growth. If `growth_concentrated_in_latest_year` is true, or the CAGR excluding the latest year is much lower, say that one strong year is pulling the average up.
2. **Profitability.** Whether gross, operating and net margins rose or fell, comparing the first and last year of each. Keep each margin as its own number; never mix two different margins into one "from X to Y" statement.
3. **Earnings quality.** Whether net income turned into free cash flow, using the conversion figures, and whether capex is rising as a share of revenue. If stock-based compensation is large, say that it is a real cost even though it isn't paid in cash.
4. **The latest twelve months.** If trailing-twelve-month figures are given, say whether they continue or break the fiscal-year trend.
5. If any data-quality note is given, repeat its caution.

Length: 220-320 words in 3 paragraphs. Explain why each point matters to an owner of the business. Do not give investment advice.
