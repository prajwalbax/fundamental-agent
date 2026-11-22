"""Market-data source adapters.

The design calls yfinance the largest external risk, so ingestion talks to a
`DataSource` rather than to yfinance directly. A licensed feed (Phase 2) only needs
to implement `fetch()` returning the same `CompanyData`; analysis and narration
don't change.
"""
from __future__ import annotations

from typing import Protocol

from agent.contracts.snapshot import SourceInfo
from agent.data.schemas import CompanyData


class DataSource(Protocol):
    name: str

    def fetch(self, ticker: str) -> CompanyData:
        """Fetch and normalize one ticker. Raises TickerNotFoundError for unknown symbols
        and any other exception for a source outage."""

    def describe(self, data: CompanyData) -> list[SourceInfo]:
        """What this fetch actually drew on, for the snapshot's `sources` list."""


class YFinanceSource:
    name = "yfinance"

    def fetch(self, ticker: str) -> CompanyData:
        from agent.data.fetch import fetch_company

        return fetch_company(ticker)

    def describe(self, data: CompanyData) -> list[SourceInfo]:
        try:
            import yfinance

            version = getattr(yfinance, "__version__", None)
        except Exception:
            version = None
        out = [SourceInfo(name="yfinance", version=version)]
        if data.filing:
            out.append(SourceInfo(name="sec-edgar", reference=f"10-K {data.filing.fiscal_year_label}"))
        return out


def default_source() -> DataSource:
    return YFinanceSource()
