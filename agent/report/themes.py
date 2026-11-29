"""Visual themes for the HTML/PDF report.

A theme only restyles: it overrides the template's CSS custom properties (which the chart
script also reads, so charts follow the theme) and adds surface, typography and PDF
header/footer styling. It never changes content, so every theme renders the same figures
and narratives. Spacing stays close to `classic` so the PDF keeps its page budget
(under 20 A4 pages).

Each theme's CSS lives in templates/themes/<name>.css and is injected after the base
stylesheet. Theme rules are scoped with `:root.t-<name>` so they win over the base
palette, including the base dark palette that `midnight` sits on.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

THEMES_DIR = Path(__file__).parent / "templates" / "themes"

_FONTS = "https://fonts.googleapis.com/css2?{families}&display=swap"


@dataclass(frozen=True)
class Theme:
    name: str
    label: str
    description: str
    fonts: str  # Google Fonts families query, e.g. "family=Inter:wght@400;700"
    mode: Optional[str] = None  # data-theme on <html>: "light", "dark", or None to follow the OS on screen
    pdf_ink: str = "#6b675e"  # header/footer text colour in the PDF
    pdf_strong: str = "#3d3a33"  # the footer disclaimer: readable, not faint
    pdf_accent: str = "#b4532a"  # the brand at the top right of every page
    pdf_band: Optional[str] = None  # a thin colour band along the top edge of every PDF page

    @property
    def fonts_url(self) -> str:
        return _FONTS.format(families=self.fonts)

    def css(self) -> str:
        path = THEMES_DIR / f"{self.name}.css"
        return path.read_text(encoding="utf-8") if path.exists() else ""


_BASE_FONTS = "family=Space+Grotesk:wght@500;700&family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;700"

THEMES: dict[str, Theme] = {t.name: t for t in (
    Theme("classic", "Classic", "The original warm-paper layout: blue and orange charts, rounded cards.",
          _BASE_FONTS),
    Theme("glass", "Frosted Glass",
          "Glassmorphism: soft colour orbs behind translucent frosted cards, indigo accents.",
          "family=Plus+Jakarta+Sans:wght@500;600;700;800&family=Inter:wght@400;500;600;700"
          "&family=JetBrains+Mono:wght@500;700",
          mode="light", pdf_ink="#5f6488", pdf_strong="#363b60", pdf_accent="#5443e6"),
    Theme("midnight", "Midnight Terminal",
          "Dark fintech dashboard: deep navy, neon teal accents, glowing panels. Best read on screen.",
          "family=Sora:wght@500;600;700&family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;700",
          mode="dark", pdf_ink="#8b95b5", pdf_strong="#d5deea", pdf_accent="#2fe0c4"),
    Theme("research", "Research Desk",
          "Institutional equity research: white page, navy bands, filled table headers, square edges.",
          "family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600",
          mode="light", pdf_ink="#5d6b7a", pdf_band="#0f2f57", pdf_strong="#2f3e4e", pdf_accent="#1a5aa6"),
    Theme("research-dark", "Research Desk Dark",
          "Institutional equity research on a deep slate page: steel-blue rules, filled table headers, square edges.",
          "family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600",
          mode="dark", pdf_ink="#8798ad", pdf_band="#3d7fd6", pdf_strong="#d5deea", pdf_accent="#5aa0f0"),
    Theme("editorial", "Editorial",
          "Annual-report magazine style: ivory paper, serif headlines, hairline rules, oxblood accents.",
          "family=Fraunces:opsz,wght@9..144,500;9..144,600;9..144,700&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600"
          "&family=Inter:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600",
          mode="light", pdf_ink="#756c5f", pdf_strong="#40392f", pdf_accent="#9b2d20"),
)}


def get_theme(name: Optional[str] = None) -> Theme:
    """The named theme, or the configured default (REPORT_THEME) when name is None."""
    if name is None:
        from agent.config import settings

        name = settings.report_theme
    try:
        return THEMES[name]
    except KeyError:
        raise ValueError(f"Unknown report theme '{name}'. Choose one of: {', '.join(THEMES)}.") from None
