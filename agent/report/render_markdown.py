from __future__ import annotations

from agent.analysis.metrics import fmt_money
from agent.report.render_html import fmt


def _money(v) -> str:
    return "—" if v is None else fmt_money(v)


def _money_list(values: list) -> str:
    return "[" + ", ".join(_money(v) for v in values) + "]"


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
    lines.append(f"# {p.name} ({p.ticker})")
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
            for para in t.split("\n\n"):
                lines.append("> " + para.strip().replace("\n", " "))
                lines.append(">")
            lines.pop()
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

    chapter_titles = dict(report.get("chapters") or ())

    def heading(key: str) -> None:
        keys = [k for k, _ in report.get("chapters") or ()]
        num = keys.index(key) + 1 if key in keys else 0
        lines.append(f"## {num}. {chapter_titles.get(key, key)}")
        lines.append("")

    heading("business")
    learn("learn_business", "revenue, segments and gross margin")
    lines.append(n["business"])
    lines.append("")
    lines.extend(_segments_lines(report.get("segments")))
    lines.append("")

    heading("moat")
    learn("learn_moat", "economic moats")
    for r in report.get("moat_evidence") or []:
        first = fmt(r["first"], r["kind"]) if r["first"] is not None else "—"
        lines.append(f"- {r['name']} ({r['span']}): {first} → {fmt(r['last'], r['kind'])}. {r['meaning']}")
    lines.append("")
    lines.append(n["moat"])
    lines.append("")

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
    lines.append(n["financials"])
    lines.append("")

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
    lines.append(n["strength"])
    lines.append("")

    heading("flags")
    learn("learn_flags", "red and green flags")
    for f in flags:
        lines.append(f"- **[{f['tag'].upper()}]** {f['title']} _(durability {f['durability']}, impact {f['impact']})_ — {f['basis']}")
    if not flags:
        lines.append("_No rule-based flags triggered on the available data._")
    lines.append("")
    lines.append(n["flags"])
    lines.append("")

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
    lines.append(n["valuation"])
    lines.append("")

    heading("verdict")
    lines.append(n["verdict"])
    lines.append("")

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
