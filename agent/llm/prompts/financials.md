You are analysing {name}'s ({ticker}) multi-year financial record and the quality of its earnings, for a beginner investor. The reader has just learned what revenue, operating income, net income, free cash flow and FCF conversion are.

Facts (all fiscal years and TTM figures are actual reported results, never projections or forecasts):
{facts_json}

Cover, one bullet each:
1. **Growth.** How fast revenue grew. Use the CAGR (which means only `revenue_cagr_pct` or `revenue_cagr_ex_latest_year_pct`). If `growth_concentrated_in_latest_year` is true, or the CAGR excluding the latest year is much lower, say that one strong year is pulling the average up.
2. **Margins.** Whether operating margin rose or fell, comparing the first and last year. Keep each margin as its own number; never mix two margins into one "from X to Y" statement.
3. **Profit into cash.** Whether net income turned into free cash flow, using the conversion figures. If a data-quality note is given, repeat its caution here.

Write exactly 3 bullets, each at most 24 words. Pick the one number that tells each story rather than repeating the table.
