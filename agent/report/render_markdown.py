from __future__ import annotations

from agent.analysis.metrics import fmt_money
from agent.report.render_html import fmt, split_bullets


def md_bullets(text: str) -> str:
    """Narration bullets -> Markdown list items with a bold lead-in label."""
    lead, items = split_bullets(text)
    if not items:
        return text or ""
    out = list(lead)
    out += [f"- **{label}:** {body}" if label else f"- {body}" for label, body in items]
    return "\n".join(out)


def _money(v) -> str:
    return "—" if v is None else fmt_money(v)


def _segments_lines(segments) -> list[str]:
    if not segments or not segments.lines:
        return ["_Segment revenue split unavailable from this data source._"]
    out = [f"**Revenue by segment** ({segments.source}, {segments.fiscal_year_label}):"]
    for line in segments.lines:
        out.append(f"- {line.name}: {_money(line.revenue.get(segments.fiscal_year_label))} ({line.pct_of_revenue_latest}% of revenue)")
    if segments.total_revenue:
        status = "reconciles" if segments.reconciles else "does NOT reconcile"
        out.append(f"- _Sum {_money(segments.segment_sum)} vs reported revenue {_money(segments.total_revenue)} — {status}._")
    if segments.gross_split:
        out.append("")
        out.append("**Gross profit split:**")
        for s in segments.gross_split:
            out.append(
                f"- {s.name}: {s.gross_margin_pct}% gross margin — {s.pct_of_revenue}% of revenue, "
                f"{s.pct_of_gross_profit}% of gross profit"
            )
    return out


def _dcf_lines(v: dict) -> list[str]:
    dcf = v.get("reverse_dcf")
    if not dcf or dcf.get("implied_growth_pct") is None:
        return [f"- Reverse DCF: {dcf['note']}"] if dcf and dcf.get("note") else []
    a = v["dcf_assumptions"]
    out = [
        f"- Reverse DCF: today's {a['valued_against']} implies ~{dcf['implied_growth_pct']}%/yr FCF growth for "
        f"{a['years']} years at a {a['discount_rate_pct']}% discount rate and {a['terminal_growth_pct']}% terminal growth. "
        f"The terminal value is {dcf['terminal_value_share_pct']}% of that valuation.",
    ]
    if dcf.get("note"):
        out.append(f"  ⚠ {dcf['note']}")
    grid = v.get("dcf_sensitivity")
    if grid:
        header = " | ".join(f"g={t}%" for t in grid["terminal_growth_pct"])
        out.append("")
        out.append(f"| Discount rate | {header} |")
        out.append("|---|" + "---|" * len(grid["terminal_growth_pct"]))
        for d, row in zip(grid["discount_rates_pct"], grid["implied_growth_pct"]):
            cells = " | ".join("—" if g is None else f"{g}%" for g in row)
            out.append(f"| {d}% | {cells} |")
        out.append("")
    return out


def render_markdown(report: dict) -> str:
    p = report["profile"]
    m = report["metrics"]
    v = report["valuation"]
    flags = report["flags"]
    n = report["narratives"]

    lines = []
    lines.append(f"# {p.name} ({p.ticker}) · {report.get('brand') or 'fundanalyst.in'}")
    lines.append(f"_{p.sector or 'unknown sector'} · {p.industry or 'unknown industry'} · generated {report['generated_at']} · model: {report['model_name']}_")
    lines.append("")
    lines.append(f"> **{report.get('watermark', 'Not investment advice.')}** Data as of {report.get('as_of') or 'unknown'}."
                 + (f" Run `{report['run_id']}`." if report.get("run_id") else ""))
    if report.get("stale"):
        lines.append(">")
        lines.append("> ⚠ **Stale data:** the live fetch failed, so this report uses the newest cached snapshot shown above.")
    if report.get("status") == "held":
        lines.append(">")
        lines.append("> ⛔ **HELD FOR REVIEW:** at least one narrative section failed the grounding check. "
                     "This draft is not a released report.")
    lines.append("")

    skipped = report.get("skipped_text")

    def learn(name: str, title: str) -> None:
        t = n.get(name)
        if t and t != skipped:
            lines.append(f"> **Learn the concept: {title}**")
            lines.append(">")
            for line in md_bullets(t).split("\n"):
                lines.append("> " + line)
            lines.append("")

    def narr(name: str) -> None:
        lines.append(md_bullets(n.get(name) or ""))
        lines.append("")

    def table(rows, with_ttm: bool) -> None:
        head = ["USD"] + list(m["labels"]) + (["TTM"] if with_ttm else [])
        lines.append("| " + " | ".join(head) + " |")
        lines.append("|---" * len(head) + "|")
        for row in rows:
            cells = [fmt(x, row["kind"]) for x in row["values"]]
            if with_ttm:
                cells.append(fmt(row.get("ttm"), row["kind"]))
            lines.append(f"| {row['label']} | " + " | ".join(cells) + " |")
        lines.append("")

    questions = {q["key"]: q for q in (report.get("story") or {}).get("questions") or []}
    # Which of the eleven questions each block of analysis answers (builder.QUESTIONS).
    answers_for = {"business": ["sells"], "moat": ["moat"], "financials": ["growth", "cash"],
                   "strength": ["safety", "owners"], "flags": ["flags"], "valuation": ["price"],
                   "scenarios": ["worth"], "risks": ["risks"], "verdict": ["verdict"]}

    def heading(key: str) -> None:
        keys = [k for k in answers_for.get(key, []) if k in questions]
        if not keys:
            lines.append(f"## {key.capitalize()}")
            lines.append("")
            return
        nums = [str(questions[k]["number"]) for k in keys]
        lines.append(f"## {'–'.join((nums[0], nums[-1])) if len(nums) > 1 else nums[0]}. "
                     + " ".join(questions[k]["question"] for k in keys))
        lines.append("")
        for k in keys:
            if questions[k].get("recap"):
                lines.append(f"**Short answer:** {questions[k]['recap']}.")
        lines.append("")


    fv = v.get("fair_value") or {}

    heading("business")
    learn("learn_business", "revenue, segments and gross margin")
    narr("business")
    lines.extend(_segments_lines(report.get("segments")))
    lines.append("")

    heading("moat")
    learn("learn_moat", "economic moats")
    for r in report.get("moat_evidence") or []:
        first = fmt(r["first"], r["kind"]) if r["first"] is not None else "—"
        lines.append(f"- {r['name']} ({r['span']}): {first} → {fmt(r['last'], r['kind'])}. {r['meaning']}")
    lines.append("")
    narr("moat")

    heading("financials")
    learn("learn_financials", "from revenue to free cash flow")
    table(report.get("financial_rows") or [], bool(m.get("ttm")))
    if m.get("ttm"):
        lines.append(f"_TTM = {m['ttm']['label']}: the last four reported quarters summed._")
        lines.append("")
    for note in m.get("verified_against_filing", []):
        lines.append(f"- ✓ {note}")
    for note in m.get("data_quality_notes", []):
        lines.append(f"- ⚠ Data quality: {note}")
    lines.append("")
    narr("financials")

    heading("strength")
    learn("learn_strength", "balance sheets and capital allocation")
    if m["altman_z"] is not None:
        lines.append(f"- Altman Z-score: {m['altman_z']}")
    else:
        lines.append(f"- Altman Z-score: n/a — {m['altman_z_note'] or 'insufficient data'}")
    if m.get("piotroski"):
        pz = m["piotroski"]
        lines.append(f"- Piotroski F-score: {pz['score']} / {pz['evaluable']} evaluable ({pz['not_evaluable']} of the standard 9 criteria not evaluable)")
    nd = m["net_debt"]
    if m.get("net_debt_note"):
        leverage = f"Net debt: n/a — {m['net_debt_note']}"
    elif nd is None:
        leverage = "Net debt: n/a"
    elif nd < 0:
        leverage = f"Net cash: {_money(-nd)}"
    else:
        leverage = f"Net debt: {_money(nd)}  |  Net debt/EBIT: {m['net_debt_to_ebit']}"
    lines.append(f"- Current ratio: {m['current_ratio']}  |  {leverage}  |  Interest coverage: {m['interest_coverage']}")
    b = m.get("owner_cash_bridge")
    if b:
        lines.append(f"- Owner-cash bridge ({b['label']}): operating cash flow {_money(b['operating_cash_flow'])} − capex {_money(b['capex'])} "
                     f"= free cash flow {_money(b['free_cash_flow'])}"
                     + (f" − stock-based comp {_money(b['stock_based_comp'])} = owner cash {_money(b['owner_cash'])}" if b.get("stock_based_comp") is not None else ""))
    lines.append("")
    if report.get("ownership_rows"):
        table(report["ownership_rows"], False)
    narr("strength")

    heading("flags")
    for f in flags:
        lines.append(f"- **[{f['tag'].upper()}]** {f['title']} _(durability {f['durability']}, impact {f['impact']})_ — {f['basis']}")
    if not flags:
        lines.append("_No rule-based flags triggered on the available data._")
    lines.append("")
    narr("flags")

    heading("valuation")
    learn("learn_valuation", "price, value and discounted cash flow")
    lines.append(f"- Trailing P/E: {v['trailing_pe']}  |  Forward P/E: {v['forward_pe']}  |  EV/EBITDA: {v['ev_to_ebitda']}  |  PEG: {v['peg_ratio']}  |  P/B: {v['price_to_book']}")
    lines.extend(_dcf_lines(v))
    if v.get("historical_pe_range"):
        hr = v["historical_pe_range"]
        lines.append(f"- This company's own historical P/E range: {hr['min']}–{hr['max']} (median {hr['median']})")
    if v.get("peer_median_pe"):
        lines.append(f"- Peer median trailing P/E: {v['peer_median_pe']} ({len(v['peer_pes'])} peers: {', '.join(v['peer_pes'])})")
    elif v.get("peer_note"):
        lines.append(f"- {v['peer_note']}")
    if v.get("earnings_yield_pct") is not None:
        lines.append(f"- Earnings yield: {v['earnings_yield_pct']}%" + (f"  |  Shareholder yield (buybacks+dividends): {v['shareholder_yield_pct']}%" if v.get("shareholder_yield_pct") else ""))
    if m.get("fcf_yield_pct") is not None:
        lines.append(f"- Free-cash-flow yield: {m['fcf_yield_pct']}%")
    if v.get("payback_years_note"):
        lines.append(f"- {v['payback_years_note']}")
    lines.append("")
    narr("valuation")


    heading("scenarios")
    learn("learn_scenarios", "fair value ranges, margin of safety and yearly return")
    if fv.get("cases"):
        lines.append("| Case | Assumptions | Value per share |")
        lines.append("|---|---|---|")
        for c in fv["cases"]:
            lead = f"ROE {c['roe_pct']}%" if fv.get("method") == "justified_pb" else f"start growth {c['growth_pct']}%"
            lines.append(f"| {c['name']} | {lead}, discount {c['discount_rate_pct']}%, long-run growth {c['terminal_growth_pct']}% | "
                         f"{fmt(c['value_per_share'], 'usd')} |")
        lines.append("")
        ec = fv.get("earnings_check")
        if ec:
            lines.append(f"- Earnings cross-check ({ec['label']} EPS {fmt(ec['eps'], 'usd')} × own P/E {ec['pe_low']}–{ec['pe_high']}): "
                         f"{fmt(ec['value_low'], 'usd')}–{fmt(ec['value_high'], 'usd')}")
            lines.append("")
    elif fv.get("note"):
        lines.append(f"_{fv['note']}_")
        lines.append("")
    sc = v.get("scenarios") or {}
    if sc.get("cases"):
        lines.append(f"| Five-year path | EPS growth | Exit P/E | Price in year {sc['years']} | Yearly return |")
        lines.append("|---|---|---|---|---|")
        for c in sc["cases"]:
            lines.append(f"| {c['name']} | {c['eps_growth_pct']}% | {c['exit_pe']}× | {fmt(c['price_end'], 'usd')} | {fmt(c['irr_pct'], 'pct')} |")
        lines.append("")
        if sc.get("note"):
            lines.append(f"_{sc['note']}_")
            lines.append("")
    narr("scenarios")

    heading("risks")
    monitor = (report.get("assessment") or {}).get("risk_monitor") or []
    if monitor:
        lines.append("| Risk | Now | Reassess if | Status |")
        lines.append("|---|---|---|---|")
        for r in monitor:
            lines.append(f"| {r['name']} ({r['measure']}) | {fmt(r['value'], r['kind'])} | {r['direction']} {fmt(r['trigger'], r['kind'])} | {r['status']} |")
        lines.append("")
    narr("risks")

    # The climax: question 11 weighs the ten answers before it.
    heading("verdict")
    fv = v.get("fair_value") or {}
    if fv.get("base_value"):
        lines.append("### Price vs estimated value")
        lines.append("")
        lines.append(f"**{fv['rating']}.** Price {fmt(fv['price'], 'usd')} against bear {fmt(fv['bear_value'], 'usd')}, "
                     f"base {fmt(fv['base_value'], 'usd')} and bull {fmt(fv['bull_value'], 'usd')} per share. Entry level "
                     f"{fmt(fv['entry_price'], 'usd')} (base value less a {fv['margin_of_safety_pct']:g}% margin of safety). "
                     "Model estimates, not predictions.")
        lines.append("")
    card = (report.get("assessment") or {}).get("scorecard") or []
    if card:
        lines.append("| Check | Result | Measure |")
        lines.append("|---|---|---|")
        for row in card:
            value = fmt(row["value"], row["kind"]) if row["value"] is not None else "n/a"
            lines.append(f"| {row['question']} | {row['status']} | {row['measure']}: {value}"
                         + (f" ({row['note']})" if row.get("note") else "") + " |")
        lines.append("")
    lines.append("### The verdict")
    lines.append("")
    narr("verdict")

    gloss = report.get("glossary") or []
    if gloss:
        heading("glossary")
        for g in gloss:
            lines.append(f"- **{g['term']}**: {g['definition']}")
        lines.append("")

    audit = report.get("narration_audit")
    if audit:
        lines.append("---")
        lines.append("**Narration audit** (the automated fact-check flagged the first draft of these sections; the corrected version shown above passed on the retry):")
        for section, violations in audit.items():
            lines.append(f"- {section}: {len(violations)} issue(s) flagged")

    methodology = report.get("methodology") or []
    if methodology:
        lines.append("---")
        lines.append("## Methodology")
        lines.append("Every figure above is computed in Python from the data snapshot; the model only narrates them, "
                     "and every number in the narrative was traced to one of these before release.")
        lines.append("")
        lines.append("| Formula | Unit | How it is computed |")
        lines.append("|---|---|---|")
        for row in methodology:
            lines.append(f"| `{row['formula_id']}` | {row['unit']} | {row['description']} |")
        lines.append("")
        if report.get("snapshot_sha256"):
            lines.append(f"_Snapshot `{report['snapshot_sha256'][:12]}` · analysis record `{report['analysis_sha256'][:12]}`._")
            lines.append("")

    lines.append("---")
    lines.append(
        "_This report is generated analysis for educational purposes, produced by a language model "
        "narrating deterministically-computed numbers. It is not investment advice. Data sources: "
        f"{report['data_sources']}; Yahoo's figures may lag or differ from official filings._"
    )
    return "\n".join(lines)
