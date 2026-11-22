"""Figures read from the company's own most recent 10-K inline-XBRL filing on SEC EDGAR:
business-segment revenue (e.g. Apple's iPhone vs Services), the products-vs-services
gross-profit split, consolidated revenue, capex and non-current marketable securities.

yfinance does not expose segment-level data at all, and SEC's `companyfacts` API
collapses dimensional facts (the segment breakdown lives only in the *contexts*
of the raw filing), so there's no shortcut: we fetch the filing's inline-XBRL
document and read its contexts ourselves.

Best-effort end to end: SEC rate limits, filing structure varies by company,
and some filers don't tag segments with these axes at all. Any failure at any
step returns None rather than raising — the report says "segment split
unavailable" rather than the whole run failing.
"""
from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations
from pathlib import Path
from typing import Optional

import requests
from lxml import etree

from agent.config import settings
from agent.data.schemas import FilingFacts, GrossProfitSplit, SegmentData, SegmentLine

_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik10}.json"
_ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession_nodash}/{doc}"

_SEGMENT_AXES = ("ProductOrServiceAxis", "StatementBusinessSegmentsAxis")
_CONSOLIDATION_AXIS = "ConsolidationItemsAxis"  # e.g. "OperatingSegmentsMember" alongside a segment member
_REVENUE_CONCEPTS = (
    "Revenues",
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
)
_COST_CONCEPTS = ("CostOfGoodsAndServicesSold", "CostOfRevenue")
_CAPEX_CONCEPT = "PaymentsToAcquirePropertyPlantAndEquipment"
_MARKETABLE_SECURITIES_NONCURRENT = "MarketableSecuritiesNoncurrent"

# Filed members add up to the reported total to the million, so this only absorbs rounding.
# Kept tight on purpose: at 0.5%, Tesla's overlapping Energy rollup + its parts happened to
# land "close enough" and beat the true, exact breakdown.
RECONCILE_TOLERANCE = 0.001
_MAX_SUBSET_MEMBERS = 16
_DISPLAY_OVERRIDES = {"Service": "Services", "Product": "Products"}
# Filer typos in member names. Deliberately a list, not a "split on 'and'" rule,
# which would also break geographic members like "Ireland" or "Thailand".
_CONCATENATION_FIXES = {"Homeand": "HomeAnd"}
# Product names a filer spells out because it chose not to put digits in a member name
# (Microsoft's "MicrosoftThreeSixFive..."). Narration writes the real name, "Microsoft 365".
_SPELLED_NAME_FIXES = {"Three Six Five": "365"}
_REQUEST_DELAY_S = 0.15  # stay well under SEC's rate-limit guidance


def _headers() -> dict:
    return {"User-Agent": settings.sec_user_agent}


def _cache_path(name: str) -> Path:
    d = Path(settings.sec_cache_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d / name


# One request at a time across threads (batch runs), each followed by the delay above,
# keeps the whole process under SEC's 10 requests/second guidance.
_SEC_LOCK = threading.Lock()


def _cached_get(url: str, cache_name: str, max_age_s: int, timeout: int = 15) -> Optional[bytes]:
    path = _cache_path(cache_name)
    if path.exists() and (time.time() - path.stat().st_mtime) < max_age_s:
        return path.read_bytes()
    with _SEC_LOCK:
        if path.exists() and (time.time() - path.stat().st_mtime) < max_age_s:
            return path.read_bytes()  # another thread fetched it while we waited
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


def _local_name(tag) -> str:
    if not isinstance(tag, str):
        return ""  # comments / processing instructions
    return tag.split("}")[-1] if "}" in tag else tag


@dataclass
class _Context:
    start: Optional[str] = None
    end: Optional[str] = None
    instant: Optional[str] = None
    dims: list[tuple[str, str]] = field(default_factory=list)  # (dimension, member), prefixes stripped

    def is_fiscal_year_ending(self, fy_end: str) -> bool:
        if self.end != fy_end or not self.start:
            return False
        try:
            days = (date.fromisoformat(self.end) - date.fromisoformat(self.start)).days
        except ValueError:
            return False
        return 350 <= days <= 380

    def segment_member(self) -> Optional[tuple[str, str]]:
        """(axis, member) when this context is a plain single-segment breakdown, else None.

        Contexts that combine a segment member with any other dimension (fair-value
        level, geography inside a product line, ...) describe a slice of a slice and
        must not be summed alongside the plain segment totals.
        """
        segment = [(d, m) for d, m in self.dims if any(a in d for a in _SEGMENT_AXES)]
        other = [d for d, _ in self.dims if not any(a in d for a in _SEGMENT_AXES) and _CONSOLIDATION_AXIS not in d]
        if len(segment) != 1 or other:
            return None
        dimension, member = segment[0]
        axis = next(a for a in _SEGMENT_AXES if a in dimension)
        return axis, member


def _parse_contexts(root) -> dict[str, _Context]:
    out: dict[str, _Context] = {}
    for ctx in root.iter():
        if _local_name(ctx.tag) != "context":
            continue
        c = _Context()
        for el in ctx.iter():
            name = _local_name(el.tag)
            if name == "startDate":
                c.start = (el.text or "").strip()
            elif name == "endDate":
                c.end = (el.text or "").strip()
            elif name == "instant":
                c.instant = (el.text or "").strip()
            elif name == "explicitMember":
                dimension = el.get("dimension", "").split(":")[-1]
                member = (el.text or "").strip().split(":")[-1]
                c.dims.append((dimension, member))
        out[ctx.get("id")] = c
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
    # product name does), "WearablesHomeandAccessoriesMember" -> "Wearables Home and Accessories"
    name = re.sub(r"Member$", "", member)
    if name in _DISPLAY_OVERRIDES:
        return _DISPLAY_OVERRIDES[name]
    if re.match(r"^[A-Z][A-Z][a-z]", name):
        return name[0].lower() + name[1:]  # e.g. "IPhone" -> "iPhone"; leave as one word
    for wrong, right in _CONCATENATION_FIXES.items():
        name = name.replace(wrong, right)
    return normalize_label(re.sub(r"(?<!^)(?=[A-Z])", " ", name).replace(" And ", " and ").strip())


def normalize_label(name: str) -> str:
    """Display fixes that also apply to names already stored in older snapshots."""
    for spelled, real in _SPELLED_NAME_FIXES.items():
        name = name.replace(spelled, real)
    return name


def _reconciling_subset(values: dict[str, float], total: Optional[float]) -> Optional[list[str]]:
    """The largest set of members whose values sum to `total` within RECONCILE_TOLERANCE.

    Filings often tag several granularities on one axis at once (Apple's "Product"
    total next to iPhone/Mac/iPad/Wearables; Tesla's "Automotive" total next to its
    sales/leasing/credits parts). Any subset that adds up to reported revenue is a
    non-overlapping breakdown, and the largest one is the most informative.
    """
    if not total or not values or len(values) > _MAX_SUBSET_MEMBERS:
        return None
    names = list(values)
    limit = RECONCILE_TOLERANCE * abs(total)
    for size in range(len(names), 0, -1):
        best, best_error = None, None
        for combo in combinations(names, size):
            error = abs(sum(abs(values[n]) for n in combo) - abs(total))
            if error <= limit and (best_error is None or error < best_error):
                best, best_error = combo, error
        if best is not None:
            return list(best)
    return None


def _parse_filing(raw_html: bytes, fy_end: str, fiscal_year_label: str) -> Optional[FilingFacts]:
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

    contexts = _parse_contexts(root)
    total_revenue: Optional[float] = None
    total_cost: Optional[float] = None
    capex: Optional[float] = None
    securities: Optional[float] = None
    seg_revenue: dict[str, dict[str, float]] = {}
    seg_cost: dict[str, dict[str, float]] = {}

    for elem in root.iter():
        if _local_name(elem.tag) != "nonFraction":
            continue
        ctx = contexts.get(elem.get("contextRef", ""))
        if ctx is None:
            continue
        value = _parse_amount(elem)
        if value is None:
            continue
        concept = elem.get("name", "").split(":")[-1]

        if concept == _MARKETABLE_SECURITIES_NONCURRENT and not ctx.dims and ctx.instant == fy_end:
            securities = value
            continue
        if not ctx.is_fiscal_year_ending(fy_end):
            continue  # a 10-K carries three years of comparatives; only the latest year counts
        if concept == _CAPEX_CONCEPT and not ctx.dims:
            capex = abs(value)
            continue

        is_revenue = concept in _REVENUE_CONCEPTS
        is_cost = concept in _COST_CONCEPTS
        if not (is_revenue or is_cost):
            continue
        if not ctx.dims:
            if is_revenue:
                total_revenue = max(total_revenue or 0, value)
            else:
                total_cost = max(total_cost or 0, value)
            continue
        seg = ctx.segment_member()
        if seg is None:
            continue
        axis, member = seg
        target = seg_revenue if is_revenue else seg_cost
        target.setdefault(axis, {})
        target[axis][member] = max(target[axis].get(member, 0), value)

    segments = _build_segments(seg_revenue, seg_cost, total_revenue, total_cost, fiscal_year_label)
    if segments is None and capex is None and securities is None:
        return None
    return FilingFacts(
        fiscal_year_label=fiscal_year_label,
        segments=segments,
        capex=capex,
        marketable_securities_noncurrent=securities,
    )


def _build_segments(
    seg_revenue: dict[str, dict[str, float]],
    seg_cost: dict[str, dict[str, float]],
    total_revenue: Optional[float],
    total_cost: Optional[float],
    fiscal_year_label: str,
) -> Optional[SegmentData]:
    if not seg_revenue:
        return None

    # Prefer what the company sells (ProductOrServiceAxis) over its reporting segments,
    # and prefer any axis whose members actually add up to reported revenue.
    chosen_axis, chosen_members, reconciles = None, None, False
    for axis in _SEGMENT_AXES:
        members = seg_revenue.get(axis)
        subset = _reconciling_subset(members or {}, total_revenue)
        if subset and len(subset) >= 2:
            chosen_axis, chosen_members, reconciles = axis, subset, True
            break
    if chosen_axis is None:
        chosen_axis = next((a for a in _SEGMENT_AXES if seg_revenue.get(a)), None)
        if chosen_axis is None:
            return None
        chosen_members = list(seg_revenue[chosen_axis])

    values = seg_revenue[chosen_axis]
    segment_sum = sum(abs(values[m]) for m in chosen_members)
    denominator = total_revenue or segment_sum
    lines = [
        SegmentLine(
            name=_humanize(m),
            axis=chosen_axis,
            revenue={fiscal_year_label: round(values[m], 1)},
            cost_of_revenue=(
                {fiscal_year_label: round(seg_cost[chosen_axis][m], 1)}
                if m in seg_cost.get(chosen_axis, {}) else {}
            ),
            pct_of_revenue_latest=round(100 * values[m] / denominator, 1) if denominator else None,
        )
        for m in chosen_members
    ]
    lines.sort(key=lambda l: -(l.pct_of_revenue_latest or 0))

    return SegmentData(
        source="SEC EDGAR 10-K (inline XBRL)",
        fiscal_year_label=fiscal_year_label,
        lines=lines,
        total_revenue=total_revenue,
        segment_sum=round(segment_sum, 1),
        reconciles=reconciles if total_revenue else None,
        gross_split=_gross_split(seg_revenue, seg_cost, total_revenue, total_cost),
    )


def _gross_split(
    seg_revenue: dict[str, dict[str, float]],
    seg_cost: dict[str, dict[str, float]],
    total_revenue: Optional[float],
    total_cost: Optional[float],
) -> list[GrossProfitSplit]:
    """Gross margin for the members the filing reports cost of sales for — for Apple,
    Products vs Services, which is what actually explains the consolidated margin trend."""
    revenue = seg_revenue.get("ProductOrServiceAxis", {})
    cost = seg_cost.get("ProductOrServiceAxis", {})
    both = {m: revenue[m] for m in revenue if m in cost}
    if len(both) < 2:
        return []
    members = _reconciling_subset(both, total_revenue) or list(both)
    total_gp = (total_revenue - total_cost) if total_revenue and total_cost else None
    out = []
    for m in members:
        gp = revenue[m] - cost[m]
        out.append(GrossProfitSplit(
            name=_humanize(m),
            revenue=round(revenue[m], 1),
            cost_of_revenue=round(cost[m], 1),
            gross_margin_pct=round(100 * gp / revenue[m], 1) if revenue[m] else 0.0,
            pct_of_revenue=round(100 * revenue[m] / total_revenue, 1) if total_revenue else None,
            pct_of_gross_profit=round(100 * gp / total_gp, 1) if total_gp else None,
        ))
    return sorted(out, key=lambda s: -s.revenue)


def fetch_filing_facts(ticker: str) -> Optional[FilingFacts]:
    try:
        cik10 = _lookup_cik(ticker)
        if cik10 is None:
            return None
        filing = _latest_10k(cik10)
        if filing is None or not filing.get("fiscal_year_end"):
            return None
        raw_html = _fetch_filing_doc(cik10, filing)
        if raw_html is None:
            return None
        fy_end = filing["fiscal_year_end"]
        return _parse_filing(raw_html, fy_end, f"FY{fy_end[:4]}")
    except Exception:
        return None
