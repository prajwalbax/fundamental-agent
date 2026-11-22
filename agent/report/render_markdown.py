from __future__ import annotations

from agent.analysis.metrics import fmt_money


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

    lines.append("## 1. The business")
    lines.append(n["business"])
    lines.append("")
    lines.extend(_segments_lines(report.get("segments")))
    lines.append("")

    lines.append("## 2. The moat")
    lines.append(n["moat"])
    lines.append("")

    lines.append("## 3. The numbers")
    lines.append(f"- Revenue by year ({', '.join(m['labels'])}): {_money_list(m['revenue'])}")
    lines.append(f"- Revenue YoY growth %: {m['revenue_growth_pct']}")
    lines.append(f"- Gross margin %: {m['gross_margin_pct']}")
    lines.append(f"- Operating margin %: {m['operating_margin_pct']}")
    lines.append(f"- Operating income before stock-based comp: {_money_list(m['operating_income_before_sbc'])}")
    lines.append(f"- Free cash flow: {_money_list(m['free_cash_flow'])}")
    lines.append(f"- Revenue CAGR: {m['revenue_cagr_pct']}%  (ex-latest-year: {m['revenue_cagr_ex_latest_year_pct']}%)")
    if m["ttm"]:
        t = m["ttm"]
        lines.append(f"- TTM ({t['label']}): revenue {_money(t['revenue'])}, gross margin {t['gross_margin_pct']}%, operating margin {t['operating_margin_pct']}%, FCF {_money(t['free_cash_flow'])}")
    else:
        lines.append("- TTM: unavailable (fewer than 4 reported quarters) — fiscal-year figures above may lag the current period.")
    if m["altman_z"] is not None:
        lines.append(f"- Altman Z-score: {m['altman_z']}")
    else:
        lines.append(f"- Altman Z-score: n/a — {m['altman_z_note'] or 'insufficient data'}")
    if m.get("piotroski"):
        pz = m["piotroski"]
        lines.append(f"- Piotroski F-score: {pz['score']} / {pz['evaluable']} evaluable ({pz['not_evaluable']} of the standard 9 criteria not evaluable)")
    nd = m["net_debt"]
    if nd is None:
        leverage = "Net debt: n/a"
    elif nd < 0:
        leverage = f"Net cash: {_money(-nd)}"
    else:
        leverage = f"Net debt: {_money(nd)}  |  Net debt/EBIT: {m['net_debt_to_ebit']}"
    lines.append(f"- Current ratio: {m['current_ratio']}  |  {leverage}  |  Interest coverage: {m['interest_coverage']}")
    for note in m.get("verified_against_filing", []):
        lines.append(f"- ✓ {note}")
    for note in m.get("data_quality_notes", []):
        lines.append(f"- ⚠ Data quality: {note}")
    lines.append("")

    lines.append("## 4. The flags")
    for f in flags:
        lines.append(f"- **[{f['tag'].upper()}]** {f['title']} _(durability {f['durability']}, impact {f['impact']})_ — {f['basis']}")
    if not flags:
        lines.append("_No rule-based flags triggered on the available data._")
    lines.append("")
    lines.append(n["flags"])
    lines.append("")

    lines.append("## 5. The price")
    lines.append(f"- Trailing P/E: {v['trailing_pe']}  |  Forward P/E: {v['forward_pe']}  |  EV/EBITDA: {v['ev_to_ebitda']}  |  PEG: {v['peg_ratio']}")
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
    if v.get("payback_years_note"):
        lines.append(f"- {v['payback_years_note']}")
    lines.append("")
    lines.append(n["valuation"])
    lines.append("")

    lines.append("## 6. Verdict")
    lines.append(n["verdict"])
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
        "_This report is generated analysis for educational purposes, produced by a locally-run LLM "
        "narrating deterministically-computed numbers. It is not investment advice. Data sources: "
        f"{report['data_sources']}; Yahoo's figures may lag or differ from official filings._"
    )
    return "\n".join(lines)
