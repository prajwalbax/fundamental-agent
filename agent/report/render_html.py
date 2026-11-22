from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

TEMPLATES_DIR = Path(__file__).parent / "templates"


def _fmt_money(v) -> str:
    if v is None:
        return "—"
    abs_v = abs(v)
    if abs_v >= 1e12:
        return f"${v / 1e12:.2f}T"
    if abs_v >= 1e9:
        return f"${v / 1e9:.1f}B"
    if abs_v >= 1e6:
        return f"${v / 1e6:.1f}M"
    return f"${v:,.0f}"


def render_html(report: dict) -> str:
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))
    env.globals["fmt_money"] = _fmt_money
    template = env.get_template("html_template.html")

    js_payload = {
        "metrics": report["metrics"],
        "flags": report["flags"],
        "valuation": report["valuation"],
    }

    return template.render(
        profile=report["profile"],
        metrics=report["metrics"],
        flags=report["flags"],
        valuation=report["valuation"],
        narratives=report["narratives"],
        segments=report.get("segments"),
        narration_audit=report.get("narration_audit") or {},
        data_sources=report["data_sources"],
        generated_at=report["generated_at"],
        model_name=report["model_name"],
        as_of=report.get("as_of"),
        stale=report.get("stale", False),
        status=report.get("status", "ok"),
        run_id=report.get("run_id"),
        watermark=report.get("watermark", "Not investment advice."),
        methodology=report.get("methodology") or [],
        snapshot_sha256=report.get("snapshot_sha256"),
        analysis_sha256=report.get("analysis_sha256"),
        report_json=json.dumps(js_payload, default=str).replace("</", "<\\/"),
    )
