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


def render_pdf(html_path: Path, pdf_path: Path) -> None:
    with sync_playwright() as p:
        browser = _launch(p)
        try:
            page = browser.new_page()
            page.goto(html_path.resolve().as_uri())
            page.wait_for_timeout(300)  # let the chart-drawing script finish
            page.pdf(path=str(pdf_path), format="A4", print_background=True)
        finally:
            browser.close()
