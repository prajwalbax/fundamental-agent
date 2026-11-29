from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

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


def _fmt_usd(v) -> str:
    """A per-share price or value: $155.80."""
    return DASH if _missing(v) else (f"−${abs(v):,.2f}" if v < 0 else f"${v:,.2f}")


def fmt(v, kind: str) -> str:
    return {"money": _fmt_money, "pct": _fmt_pct, "x": _fmt_x, "count": _fmt_count, "eps": _fmt_eps, "usd": _fmt_usd}.get(
        kind, lambda x: DASH if _missing(x) else f"{x:g}")(v)


def paragraphs(text) -> Markup:
    """Narrative text -> <p> per blank-line-separated paragraph, escaped."""
    if not text:
        return Markup("")
    parts = [p.strip() for p in str(text).replace("\r\n", "\n").split("\n\n") if p.strip()]
    return Markup("".join(f"<p>{escape(p).replace(chr(10), Markup(' '))}</p>" for p in parts))


_BULLET_RE = re.compile(r"^\s*(?:[-*•–]|\d{1,2}[.)])\s+")
# "Label: text", tolerating the bold markers a model sometimes adds anyway.
_LABEL_RE = re.compile(r"^\*{0,2}([^:*\n]{2,48}?)\*{0,2}\s*:\s*\*{0,2}\s*(.+)$", re.S)


def split_bullets(text) -> tuple[list[str], list[tuple[Optional[str], str]]]:
    """(lead-in paragraphs, [(label or None, body)]). A line that isn't a bullet continues
    the bullet above it; lines before the first bullet are lead-in text."""
    lead: list[str] = []
    items: list[str] = []
    for line in str(text or "").replace("\r\n", "\n").split("\n"):
        line = line.strip()
        if not line:
            continue
        m = _BULLET_RE.match(line)
        if m:
            items.append(line[m.end():])
        elif items:
            items[-1] += " " + line
        else:
            lead.append(line.replace("**", ""))
    out = []
    for item in items:
        m = _LABEL_RE.match(item)
        if m and len(m.group(1).split()) <= 6:
            out.append((m.group(1).strip(), m.group(2).replace("**", "").strip()))
        else:
            out.append((None, item.replace("**", "").strip()))
    return lead, out


def bullets(text) -> Markup:
    """Bulleted narration -> <ul class="pts"> with a bold lead-in label per point, escaped.
    Text with no bullets at all falls back to paragraphs."""
    lead, items = split_bullets(text)
    if not items:
        return paragraphs(text)
    html = "".join(f"<p>{escape(p)}</p>" for p in lead)
    lis = "".join(
        f"<li><b>{escape(label)}</b> {escape(body)}</li>"  # label is a block heading: no colon if label else f"<li>{escape(body)}</li>"
        for label, body in items
    )
    return Markup(html + f'<ul class="pts n{len(items)}">{lis}</ul>')


def render_html(report: dict, theme: Optional[str] = None) -> str:
    """Render the report in a theme from agent/report/themes.py (default: REPORT_THEME)."""
    from agent.report.themes import get_theme

    th = get_theme(theme)
    env =Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)), autoescape=False)
    env.globals.update(fmt_money=_fmt_money, fmt=fmt)
    env.filters.update(paragraphs=paragraphs, bullets=bullets, money=_fmt_money, pct=_fmt_pct, x=_fmt_x,
                       eps=_fmt_eps, usd=_fmt_usd)
    template = env.get_template("html_template.html")

    js_payload = {
        "metrics": report["metrics"],
        "flags": report["flags"],
        "valuation": report["valuation"],
        "segments": report["segments"].model_dump(mode="json") if report.get("segments") else None,
        "assessment": report.get("assessment"),
    }

    return template.render(
        **{k: v for k, v in report.items() if k not in ("narration_audit",)},
        narration_audit=report.get("narration_audit") or {},
        report_json=json.dumps(js_payload, default=str).replace("</", "<\\/"),
        theme=th,
        theme_css=th.css(),
    )
