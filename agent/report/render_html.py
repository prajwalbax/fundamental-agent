from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, Undefined
from markupsafe import Markup, escape

TEMPLATES_DIR = Path(__file__).parent / "templates"
DASH = "—"


def _missing(v) -> bool:
    return v is None or isinstance(v, Undefined)


def _fmt_money(v) -> str:
    if _missing(v):
        return DASH
    abs_v = abs(v)
    sign = "−" if v < 0 else ""
    if abs_v >= 1e12:
        return f"{sign}${abs_v / 1e12:.2f}T"
    if abs_v >= 1e9:
        return f"{sign}${abs_v / 1e9:.1f}B"
    if abs_v >= 1e6:
        return f"{sign}${abs_v / 1e6:.1f}M"
    return f"{sign}${abs_v:,.0f}"


def _fmt_pct(v) -> str:
    return DASH if _missing(v) else f"{v:g}%"


def _fmt_x(v) -> str:
    return DASH if _missing(v) else f"{v:g}×"


def _fmt_count(v) -> str:
    if _missing(v):
        return DASH
    return f"{v / 1e9:.2f}B" if abs(v) >= 1e9 else f"{v / 1e6:.1f}M"


def _fmt_eps(v) -> str:
    return DASH if _missing(v) else (f"−${abs(v):.2f}" if v < 0 else f"${v:.2f}")


def fmt(v, kind: str) -> str:
    return {"money": _fmt_money, "pct": _fmt_pct, "x": _fmt_x, "count": _fmt_count, "eps": _fmt_eps}.get(
        kind, lambda x: DASH if _missing(x) else f"{x:g}")(v)


def paragraphs(text) -> Markup:
    """Narrative text -> <p> per blank-line-separated paragraph, escaped."""
    if not text:
        return Markup("")
    parts = [p.strip() for p in str(text).replace("\r\n", "\n").split("\n\n") if p.strip()]
    return Markup("".join(f"<p>{escape(p).replace(chr(10), Markup(' '))}</p>" for p in parts))


def render_html(report: dict) -> str:
    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=False)
    env.globals.update(fmt_money=_fmt_money, fmt=fmt)
    env.filters.update(paragraphs=paragraphs, money=_fmt_money, pct=_fmt_pct, x=_fmt_x, eps=_fmt_eps)
    template = env.get_template("html_template.html")

    js_payload = {
        "metrics": report["metrics"],
        "flags": report["flags"],
        "valuation": report["valuation"],
        "segments": report["segments"].model_dump(mode="json") if report.get("segments") else None,
    }

    return template.render(
        **{k: v for k, v in report.items() if k not in ("narration_audit",)},
        narration_audit=report.get("narration_audit") or {},
        report_json=json.dumps(js_payload, default=str).replace("</", "<\\/"),
    )
