"""snapshot.v1: immutable raw data for one ticker at one fetch time."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from agent.contracts.hashing import canonical_hash, text_hash
from agent.data.schemas import CompanyData


class SourceInfo(BaseModel):
    name: str  # e.g. "yfinance", "sec-edgar"
    version: Optional[str] = None  # library version, where there is one
    reference: Optional[str] = None  # e.g. the 10-K fiscal year it was read from


class SnapshotV1(BaseModel):
    schema_version: Literal["snapshot.v1"] = "snapshot.v1"
    ticker: str
    fetched_at: str  # ISO-8601 UTC
    sources: list[SourceInfo]
    payload: CompanyData
    # period label -> statement fields the source didn't report (stored as null in payload)
    gaps: dict[str, list[str]] = Field(default_factory=dict)
    summary_sha256: Optional[str] = None
    sha256: str  # canonical hash of `payload`

    def verify(self) -> bool:
        return canonical_hash(self.payload) == self.sha256


_NON_STATEMENT_FIELDS = {"label", "period_end"}


def find_gaps(data: CompanyData) -> dict[str, list[str]]:
    periods = list(data.years) + list(data.quarters) + ([data.ttm] if data.ttm else [])
    gaps: dict[str, list[str]] = {}
    for p in periods:
        missing = [k for k, v in p.model_dump().items() if v is None and k not in _NON_STATEMENT_FIELDS]
        if missing:
            gaps[p.label] = missing
    return gaps


def make_snapshot(ticker: str, fetched_at: str, sources: list[SourceInfo], payload: CompanyData) -> SnapshotV1:
    summary = payload.profile.summary
    return SnapshotV1(
        ticker=ticker.upper(),
        fetched_at=fetched_at,
        sources=sources,
        payload=payload,
        gaps=find_gaps(payload),
        summary_sha256=text_hash(summary) if summary else None,
        sha256=canonical_hash(payload),
    )
