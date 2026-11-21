from __future__ import annotations


def _fmt_money_list(values: list) -> str:
    def fmt(v):
        if v is None:
            return "—"
        abs_v = abs(v)
        if abs_v >= 1e9:
            return f"${v / 1e9:.1f}B"
        if abs_v >= 1e6:
            return f"${v / 1e6:.1f}M"
        return f"${v:,.0f}"

    return "[" + ", ".join(fmt(v) for v in values) + "]"


def render_markdown(report: dict) -> str:
    p = report["profile"]
    m = report["metrics"]
    v = report["valuation"]
    flags = report["flags"]
    n = report["narratives"]
    segments = report.get("segments")

    lines = []
    lines.append(f"# {p.name} ({p.ticker})")
    lines.append(f"_{p.sector or 'unknown sector'} · {p.industry or 'unknown industry'} · generated {report['generated_at']} · model: {report['model_name']}_")
    lines.append("")

    lines.append("## 1. The business")
    lines.append(n["business"])
    if segments and segments.lines:
        lines.append("")
        lines.append(f"**Segments** (source: {segments.source}, {segments.fiscal_year_label}):")
        for line in segments.lines:
            rev = line.revenue.get(segments.fiscal_year_label)
            lines.append(f"- {line.name}: {rev} ({line.pct_of_revenue_latest}% of revenue)")
    else:
        lines.append("")
        lines.append("_Segment revenue split unavailable from this data source._")
    lines.append("")

    lines.append("## 2. The moat")
    lines.append(n["moat"])
    lines.append("")

    lines.append("## 3. The numbers")
    lines.append(f"- Revenue by year ({', '.join(m['labels'])}): {m['revenue']}")
    lines.append(f"- Revenue YoY growth %: {m['revenue_growth_pct']}")
    lines.append(f"- Gross margin %: {m['gross_margin_pct']}")
    lines.append(f"- Operating margin %: {m['operating_margin_pct']}")
    lines.append(f"- Operating income before stock-based comp: {m['operating_income_before_sbc']}")
    lines.append(f"- Free cash flow: {_fmt_money_list(m['free_cash_flow'])}")
    lines.append(f"- Revenue CAGR: {m['revenue_cagr_pct']}%  (ex-latest-year: {m['revenue_cagr_ex_latest_year_pct']}%)")
    if m["ttm"]:
        t = m["ttm"]
        lines.append(f"- TTM ({t['label']}): revenue {t['revenue']}, gross margin {t['gross_margin_pct']}%, operating margin {t['operating_margin_pct']}%, FCF {t['free_cash_flow']}")
    else:
        lines.append("- TTM: unavailable (fewer than 4 reported quarters) — fiscal-year figures above may lag the current period.")
    if m["altman_z"] is not None:
        lines.append(f"- Altman Z-score: {m['altman_z']}")
    else:
        lines.append(f"- Altman Z-score: n/a — {m['altman_z_note'] or 'insufficient data'}")
    if m.get("piotroski"):
        pz = m["piotroski"]
        lines.append(f"- Piotroski F-score: {pz['score']} / {pz['evaluable']} evaluable ({pz['not_evaluable']} of the standard 9 criteria not evaluable)")
    lines.append(f"- Current ratio: {m['current_ratio']}  |  Net debt: {m['net_debt']}  |  Net debt/EBIT: {m['net_debt_to_ebit']}  |  Interest coverage: {m['interest_coverage']}")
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
    if v.get("peer_median_pe"):
        lines.append(f"- Peer median trailing P/E: {v['peer_median_pe']} (peers: {v['peer_pes']})")
    if v.get("historical_pe_range"):
        hr = v["historical_pe_range"]
        lines.append(f"- This company's own historical P/E range: {hr['min']}–{hr['max']} (median {hr['median']})")
    if v.get("reverse_dcf") and v["reverse_dcf"].get("implied_growth_pct") is not None:
        lines.append(f"- Reverse DCF implied FCF growth needed to justify market cap: {v['reverse_dcf']['implied_growth_pct']}%/yr")
        if v["reverse_dcf"].get("note"):
            lines.append(f"  ⚠ {v['reverse_dcf']['note']}")
    if v.get("earnings_yield_pct") is not None:
        lines.append(f"- Earnings yield: {v['earnings_yield_pct']}%" + (f"  |  Shareholder yield (buybacks+dividends): {v['shareholder_yield_pct']}%" if v.get("shareholder_yield_pct") else ""))
    lines.append(v["payback_years_note"])
    lines.append("")
    lines.append(n["valuation"])
    lines.append("")

    lines.append("## 6. Verdict")
    lines.append(n["verdict"])
    lines.append("")

    audit = report.get("narration_audit")
    if audit:
        lines.append("---")
        lines.append("**Narration audit** (automated fact-check flagged the first draft of these sections; a corrected or withheld version is shown above):")
        for section, violations in audit.items():
            lines.append(f"- {section}: {len(violations)} issue(s) flagged")

    lines.append("---")
    lines.append(
        "_This report is generated analysis for educational purposes, produced by a locally-run LLM "
        "narrating deterministically-computed numbers. It is not investment advice. Data source: "
        "Yahoo Finance via yfinance, which may lag or differ from official filings._"
    )
    return "\n".join(lines)
