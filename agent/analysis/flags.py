"""Rule-based green/red flag detection. Deterministic — the LLM only narrates these, never invents them.

Each flag carries `durability` (0-100: how likely the underlying trend is to
persist) and `impact` (0-100: how much it should move the thesis), mirroring
the Lab's stage-4 scatter plot, so the same chart type works on real data.
"""
from __future__ import annotations

from typing import Optional

from agent.data.schemas import CompanyData
from agent.analysis.metrics import (
    current_ratio,
    fmt_money,
    net_debt_to_ebit,
    interest_coverage,
)


def _non_none(values: list[Optional[float]]) -> list[float]:
    return [v for v in values if v is not None]


def _by_year(labels: list[str], values: list[Optional[float]], money: bool = False) -> str:
    """"FY2023 29.8%, FY2024 31.5%" rather than two raw Python lists."""
    parts = []
    for label, v in zip(labels, values):
        shown = "n/a" if v is None else (fmt_money(v) if money else f"{v}%")
        parts.append(f"{label} {shown}")
    return ", ".join(parts)


def _trend(values: list[Optional[float]]) -> Optional[str]:
    clean = _non_none(values)
    if len(clean) < 2:
        return None
    if clean[-1] > clean[0]:
        return "up"
    if clean[-1] < clean[0]:
        return "down"
    return "flat"


def build_flags(data: CompanyData, metrics: dict) -> list[dict]:
    flags: list[dict] = []
    years = data.years
    latest = years[-1]

    def add(title: str, tag: str, durability: int, impact: int, basis: str):
        flags.append({"title": title, "tag": tag, "durability": durability, "impact": impact, "basis": basis})

    op_margin_trend = _trend(metrics["operating_margin_pct"])
    if op_margin_trend == "up":
        add(
            "Operating margin has expanded over the period",
            "green", 80, 85,
            f"Operating margin by year: {_by_year(metrics['labels'], metrics['operating_margin_pct'])}.",
        )
    elif op_margin_trend == "down":
        add(
            "Operating margin has contracted over the period",
            "red", 75, 85,
            f"Operating margin by year: {_by_year(metrics['labels'], metrics['operating_margin_pct'])}.",
        )

    fcf = metrics["free_cash_flow"]
    fcf_clean = _non_none(fcf)
    if fcf_clean:
        if all(v > 0 for v in fcf_clean) and _trend(fcf) == "up":
            add("Free cash flow is positive and growing", "green", 75, 80, f"Free cash flow by year: {_by_year(metrics['labels'], fcf, money=True)}.")
        elif any(v < 0 for v in fcf_clean):
            add("Free cash flow has been negative in at least one recent year", "red", 60, 75, f"Free cash flow by year: {_by_year(metrics['labels'], fcf, money=True)}.")

    sbc_pct = metrics["sbc_pct_of_operating_income"]
    if sbc_pct is not None:
        if sbc_pct > 50:
            add(
                "Stock-based comp is eating most of operating profit",
                "red", 70, 75,
                f"SBC is {sbc_pct}% of reported operating income in {latest.label} — real cash-equivalent profit is well below the reported figure.",
            )
        elif sbc_pct < 15:
            add(
                "Stock-based comp is a small share of operating profit",
                "green", 70, 55,
                f"SBC is only {sbc_pct}% of reported operating income in {latest.label}.",
            )

    nd = metrics.get("net_debt")
    nd_ebit = metrics.get("net_debt_to_ebit")
    if nd is not None and nd < 0:
        add(
            "Net cash position", "green", 55, 45,
            f"Cash and marketable securities exceed total debt by {fmt_money(-nd)} in {latest.label} "
            "— gross debt alone would overstate leverage risk.",
        )
    elif nd_ebit is not None:
        if nd_ebit > 3:
            add("Leverage is high relative to earnings", "red", 55, 70, f"Net debt / EBIT ~ {nd_ebit}x in {latest.label}.")
        elif nd_ebit < 1:
            add("Leverage is low relative to earnings", "green", 55, 50, f"Net debt / EBIT ~ {nd_ebit}x in {latest.label}.")

    icr = interest_coverage(latest)
    if icr is not None:
        if icr < 0:
            add(
                "EBIT is negative, so it doesn't cover interest expense at all",
                "red", 55, 70,
                f"EBIT is negative in {latest.label}, giving an interest-coverage ratio of {icr}x — operating losses, not just thin coverage.",
            )
        elif icr < 3:
            add("Interest coverage is thin", "red", 55, 65, f"EBIT covers interest expense {icr}x in {latest.label}.")
        elif icr > 10:
            add("Interest coverage is comfortable", "green", 55, 40, f"EBIT covers interest expense {icr}x in {latest.label}.")

    cr = current_ratio(latest)
    if cr is not None:
        if cr < 1:
            add("Short-term liquidity looks tight", "red", 50, 60, f"Current ratio is {cr} in {latest.label} (below 1.0).")
        elif cr > 1.5:
            add("Short-term liquidity has healthy cushion", "green", 50, 35, f"Current ratio is {cr} in {latest.label}.")

    insider = data.holders.insider_pct
    if insider is not None:
        if insider > 0.05:
            add(
                "Meaningful insider ownership",
                "green", 60, 45,
                f"Insiders hold {round(insider * 100, 1)}% of shares.",
            )
        elif insider < 0.01:
            add(
                "Very low insider ownership",
                "red", 60, 35,
                f"Insiders hold only {round(insider * 100, 1)}% of shares.",
            )

    piotroski = metrics.get("piotroski")
    if piotroski and piotroski["evaluable"] >= 5:
        ratio = piotroski["score"] / piotroski["evaluable"]
        if ratio >= 0.75:
            add(
                "Piotroski quality score is strong among evaluable criteria",
                "green", 65, 60,
                f"{piotroski['score']}/{piotroski['evaluable']} evaluable quality criteria met "
                f"({piotroski['not_evaluable']} of the standard 9 criteria couldn't be evaluated from this data source).",
            )
        elif ratio <= 0.35:
            add(
                "Piotroski quality score is weak among evaluable criteria",
                "red", 65, 60,
                f"Only {piotroski['score']}/{piotroski['evaluable']} evaluable quality criteria met "
                f"({piotroski['not_evaluable']} of the standard 9 criteria couldn't be evaluated from this data source).",
            )

    z = metrics.get("altman_z")
    if z is not None:
        if z < 1.81:
            add("Altman Z-score signals elevated financial distress risk", "red", 60, 80, f"Altman Z = {z} (distress zone is below 1.81).")
        elif z > 2.99:
            add("Altman Z-score signals low financial distress risk", "green", 60, 45, f"Altman Z = {z} (safe zone is above 2.99).")

    if metrics.get("growth_concentrated_in_latest_year"):
        add(
            "Revenue growth is concentrated in the most recent year",
            "red", 40, 55,
            f"Latest-year revenue growth was {metrics['revenue_growth_pct'][-1]}%, well above the "
            f"{metrics['revenue_cagr_ex_latest_year_pct']}% CAGR of the prior years — the multi-year CAGR "
            "is being pulled up by one strong year, not a steady trend.",
        )

    splits = getattr(data, "splits", None) or {}
    if splits:
        listed = ", ".join(f"{ratio:g}-for-1 on {when}" for when, ratio in sorted(splits.items()))
        add(
            "A stock split falls inside the analysis window",
            "red", 30, 20,
            f"Split(s): {listed}. Per-share history (EPS, historical P/E, dividends per share) must be "
            "split-adjusted to compare across years; Yahoo's per-share figures usually are, but verify.",
        )

    sbc_series = metrics.get("sbc_pct_of_operating_income_series") or []
    sbc_clean = _non_none(sbc_series)
    if len(sbc_clean) >= 2 and _trend(sbc_series) == "up" and sbc_clean[-1] > sbc_clean[0] * 1.3:
        add(
            "Stock-based comp is rising as a share of operating income",
            "red", 55, 60,
            f"SBC as a share of operating income by year: {_by_year(metrics['labels'], sbc_series)} — "
            "a static end-of-period ratio would understate how fast this is accelerating.",
        )

    return flags
