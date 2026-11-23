"""Exports the already-rendered HTML report to PDF, pixel-for-pixel.

The HTML report draws its charts with inline JS (building SVG elements at
load time), so a non-JS HTML->PDF converter (weasyprint, wkhtmltopdf) would
just print empty chart boxes. We drive a real Chromium engine instead, via
Playwright, and point it at the user's already-installed Chrome/Edge
(`channel=`) so no separate browser download is required.
"""
from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright

# Tried in order; None = Playwright's own bundled Chromium, if ever installed.
_CHANNELS = ("msedge", "chrome", None)


def _launch(playwright):
    last_err: Exception | None = None
    for channel in _CHANNELS:
        try:
            kwargs = {"channel": channel} if channel else {}
            return playwright.chromium.launch(**kwargs)
        except Exception as e:
            last_err = e
    raise RuntimeError(
        "Could not launch a Chromium-based browser to export the PDF. "
        "Install Google Chrome or Microsoft Edge."
    ) from last_err


_HEADER = """<div style="width:100%;font-family:Arial,sans-serif;font-size:8px;color:#6b675e;padding:0 15mm;
display:flex;justify-content:space-between"><span>{title}</span><span>{right}</span></div>"""
_FOOTER = """<div style="width:100%;font-family:Arial,sans-serif;font-size:8px;color:#6b675e;padding:0 15mm;
display:flex;justify-content:space-between"><span>{left}</span>
<span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>"""


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render_pdf(html_path: Path, pdf_path: Path, header_title: str = "", header_right: str = "",
               footer_left: str = "Educational research. Not investment advice.") -> None:
    with sync_playwright() as p:
        browser = _launch(p)
        try:
            page = browser.new_page(viewport={"width": 900, "height": 1200})
            page.emulate_media(media="print", color_scheme="light")
            page.goto(html_path.resolve().as_uri(), wait_until="load")
            # Charts are drawn by inline JS; webfonts change text metrics. Wait for both
            # (bounded, so an offline machine still gets a PDF with fallback fonts).
            try:
                page.wait_for_function("window.__chartsDone === true", timeout=10_000)
                page.evaluate("document.fonts ? document.fonts.ready.then(() => true) : true")
            except Exception:
                pass
            page.pdf(
                path=str(pdf_path), format="A4", print_background=True, prefer_css_page_size=True,
                display_header_footer=True,
                header_template=_HEADER.format(title=_esc(header_title), right=_esc(header_right)),
                footer_template=_FOOTER.format(left=_esc(footer_left)),
            )
        finally:
            browser.close()
