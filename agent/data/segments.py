"""Business-segment revenue (e.g. Apple's iPhone vs Services, Tesla's Automotive vs Energy),
pulled from the company's own most recent 10-K inline-XBRL filing on SEC EDGAR.

yfinance does not expose segment-level data at all, and SEC's `companyfacts` API
collapses dimensional facts (the segment breakdown lives only in the *contexts*
of the raw filing), so there's no shortcut: we fetch the filing's inline-XBRL
document and read the `ProductOrServiceAxis` / `StatementBusinessSegmentsAxis`
contexts ourselves.

Best-effort end to end: SEC rate limits, filing structure varies by company,
and some filers don't tag segments with these axes at all. Any failure at any
step returns None rather than raising — the report says "segment split
unavailable" rather than the whole run failing.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Optional

import requests
from lxml import etree

from agent.config import settings
from agent.data.schemas import SegmentData, SegmentLine

_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik10}.json"
_ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession_nodash}/{doc}"

_SEGMENT_AXES = ("ProductOrServiceAxis", "StatementBusinessSegmentsAxis")
_REVENUE_CONCEPTS = (
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
)
_REQUEST_DELAY_S = 0.15  # stay well under SEC's rate-limit guidance


def _headers() -> dict:
    return {"User-Agent": settings.sec_user_agent}


def _cache_path(name: str) -> Path:
    d = Path(settings.sec_cache_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d / name


def _cached_get(url: str, cache_name: str, max_age_s: int, timeout: int = 15) -> Optional[bytes]:
    path = _cache_path(cache_name)
    if path.exists() and (time.time() - path.stat().st_mtime) < max_age_s:
        return path.read_bytes()
    resp = requests.get(url, headers=_headers(), timeout=timeout)
    resp.raise_for_status()
    time.sleep(_REQUEST_DELAY_S)
    path.write_bytes(resp.content)
    return resp.content


def _lookup_cik(ticker: str) -> Optional[str]:
    raw = _cached_get(_TICKERS_URL, "company_tickers.json", max_age_s=7 * 24 * 3600)
    if raw is None:
        return None
    data = json.loads(raw)
    for row in data.values():
        if str(row.get("ticker", "")).upper() == ticker.upper():
            return f"{int(row['cik_str']):010d}"
    return None


def _latest_10k(cik10: str) -> Optional[dict]:
    raw = _cached_get(
        _SUBMISSIONS_URL.format(cik10=cik10), f"submissions_{cik10}.json", max_age_s=24 * 3600
    )
    if raw is None:
        return None
    filings = json.loads(raw).get("filings", {}).get("recent", {})
    forms = filings.get("form", [])
    for i, form in enumerate(forms):
        if form == "10-K":
            return {
                "accession": filings["accessionNumber"][i],
                "doc": filings["primaryDocument"][i],
                "fiscal_year_end": filings.get("reportDate", [None] * len(forms))[i],
            }
    return None


def _fetch_filing_doc(cik10: str, filing: dict) -> Optional[bytes]:
    accession_nodash = filing["accession"].replace("-", "")
    url = _ARCHIVE_URL.format(cik=int(cik10), accession_nodash=accession_nodash, doc=filing["doc"])
    return _cached_get(url, f"filing_{cik10}_{accession_nodash}.htm", max_age_s=30 * 24 * 3600, timeout=30)


def _local_name(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _context_segment_members(root) -> dict[str, list[tuple[str, str]]]:
    """contextId -> list of (axis, member) pairs, for every xbrli:context in the document.

    Kept per-axis (not flattened) because ProductOrServiceAxis and
    StatementBusinessSegmentsAxis are independent breakdowns that each sum to
    ~100% of revenue on their own — pooling their members before computing a
    percentage would double the denominator and halve every share.
    """
    out: dict[str, list[tuple[str, str]]] = {}
    for ctx in root.iter():
        if _local_name(ctx.tag) != "context":
            continue
        members = []
        for explicit in ctx.iter():
            if _local_name(explicit.tag) != "explicitMember":
                continue
            dimension = explicit.get("dimension", "")
            axis = next((axis for axis in _SEGMENT_AXES if axis in dimension), None)
            if axis:
                raw_member = (explicit.text or "").strip()
                members.append((axis, raw_member.split(":")[-1]))  # strip the "us-gaap:"-style prefix
        if members:
            out[ctx.get("id")] = members
    return out


def _parse_amount(elem) -> Optional[float]:
    text = (elem.text or "").strip().replace(",", "")
    if not text or text in ("-", "—"):
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    scale = elem.get("scale")
    if scale:
        try:
            value *= 10 ** int(scale)
        except ValueError:
            pass
    if elem.get("sign") == "-":
        value = -value
    return value


def _humanize(member: str) -> str:
    # e.g. "IPhoneMember" -> "iPhone" (XBRL tag names can't start lowercase, but the
    # product name does), "AutomotiveSegmentMember" -> "Automotive Segment"
    name = re.sub(r"Member$", "", member)
    if re.match(r"^[A-Z][A-Z][a-z]", name):
        return name[0].lower() + name[1:]  # e.g. "IPhone" -> "iPhone"; leave as one word
    return re.sub(r"(?<!^)(?=[A-Z])", " ", name).strip()


def _parse_segments(raw_html: bytes, fiscal_year_label: str) -> Optional[SegmentData]:
    try:
        # Inline XBRL documents are well-formed XML (XHTML) with real namespace
        # prefixes (ix:, xbrli:, xbrldi:, ...) that the tags and the segment
        # dimensions below depend on. An HTML parser would lowercase tags/attrs
        # and treat the prefixes as literal text instead of resolving them, so
        # this must be parsed as XML, not HTML, even though it's served as .htm.
        parser = etree.XMLParser(recover=True, huge_tree=True)
        root = etree.fromstring(raw_html, parser)
    except Exception:
        return None
    if root is None:
        return None

    context_members = _context_segment_members(root)
    if not context_members:
        return None

    lines_by_axis: dict[str, dict[str, SegmentLine]] = {}
    for elem in root.iter():
        if _local_name(elem.tag) != "nonFraction":
            continue
        concept = elem.get("name", "")
        if not any(rc in concept for rc in _REVENUE_CONCEPTS):
            continue
        context_ref = elem.get("contextRef", "")
        members = context_members.get(context_ref)
        if not members:
            continue
        value = _parse_amount(elem)
        if value is None:
            continue
        for axis, member in members:
            display = _humanize(member)
            lines_by_member = lines_by_axis.setdefault(axis, {})
            line = lines_by_member.setdefault(display, SegmentLine(name=display, axis=axis))
            # Keep the largest-magnitude value seen per member (duration contexts can repeat).
            existing = line.revenue.get(fiscal_year_label)
            if existing is None or abs(value) > abs(existing):
                line.revenue[fiscal_year_label] = round(value, 1)

    if not lines_by_axis:
        return None

    # ProductOrServiceAxis sometimes carries a coarse "Product"/"Service" rollup
    # alongside finer product-line members it was built from (e.g. Apple tags a
    # "Product" total that just re-sums iPhone+Mac+iPad+Wearables). Keeping both
    # would double-count, so drop a rollup member only when its own value equals
    # the sum of the *other* members — i.e. it genuinely is just their total, not
    # an independent line (e.g. "Service" with no finer breakdown stays).
    for lines_by_member in lines_by_axis.values():
        rollup_names = ("Product", "Service")
        finer_sum = sum(
            abs(l.revenue.get(fiscal_year_label, 0))
            for name, l in lines_by_member.items() if name not in rollup_names
        )
        for rollup in rollup_names:
            line = lines_by_member.get(rollup)
            rollup_value = line.revenue.get(fiscal_year_label) if line else None
            if rollup_value is not None and finer_sum and abs(abs(rollup_value) - finer_sum) <= 0.02 * finer_sum:
                lines_by_member.pop(rollup)

    # Each axis is an independent 100%-of-revenue breakdown; mixing them would double
    # the denominator, so pick one rather than combining. ProductOrServiceAxis (what the
    # company actually sells) is preferred over a pure geographic segment breakdown when
    # both are tagged, since it's the one that speaks to the business/moat question;
    # fall back to whichever axis has the most distinct members otherwise.
    preferred = lines_by_axis.get("ProductOrServiceAxis")
    if preferred and len(preferred) >= 2:
        best_lines = preferred
    else:
        _, best_lines = max(lines_by_axis.items(), key=lambda kv: len(kv[1]))
    if not best_lines:
        return None

    total = sum(abs(l.revenue.get(fiscal_year_label, 0)) for l in best_lines.values())
    if total:
        for line in best_lines.values():
            v = line.revenue.get(fiscal_year_label)
            if v is not None:
                line.pct_of_revenue_latest = round(100 * v / total, 1)

    return SegmentData(
        source="SEC EDGAR 10-K (inline XBRL)",
        fiscal_year_label=fiscal_year_label,
        lines=sorted(best_lines.values(), key=lambda l: -(l.pct_of_revenue_latest or 0)),
    )


def fetch_segments(ticker: str) -> Optional[SegmentData]:
    try:
        cik10 = _lookup_cik(ticker)
        if cik10 is None:
            return None
        filing = _latest_10k(cik10)
        if filing is None:
            return None
        raw_html = _fetch_filing_doc(cik10, filing)
        if raw_html is None:
            return None
        label = f"FY{filing['fiscal_year_end'][:4]}" if filing.get("fiscal_year_end") else "latest 10-K"
        return _parse_segments(raw_html, label)
    except Exception:
        return None
