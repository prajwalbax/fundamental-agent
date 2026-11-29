You are writing the "what to monitor" notes for {name} ({ticker}) for a beginner investor who already owns or is watching the shares.

Computed facts:
- `risk_monitor`: each row has a risk, the measure to watch, its current value, and the level that should trigger a reassessment (`trigger`, with `direction` saying whether falling below or rising above it is the warning sign). `status` is "watch" when the current value is already past the trigger.
- `red_flags`: the red flags this report found.
- `data_quality_notes`: cautions about the data itself.

{facts_json}

Cover, one bullet each:
1. **Already flashing.** Any risk whose status is "watch": what it means and why it matters. If none is, say that no monitored risk is past its trigger today.
2. **The two to watch.** The two monitored risks that matter most for this company, each with its current value and its trigger level.
3. **What would change the thesis.** What would make a reasonable owner reassess the whole thesis, including any red flag the monitor tracks. Repeat any data-quality caution here too.

Write exactly 3 bullets, each at most 26 words. Use only the numbers given. Do not give buy or sell instructions.
