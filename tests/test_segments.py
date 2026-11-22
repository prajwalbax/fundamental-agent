from agent.data.segments import _humanize, _parse_filing, _reconciling_subset

FY_END = "2026-09-26"


def _ctx(cid, start, end, member=None, extra_dims=()):
    dims = ""
    if member:
        dims += (f'<xbrldi:explicitMember dimension="srt:ProductOrServiceAxis">'
                 f'us-gaap:{member}</xbrldi:explicitMember>')
    for dimension, m in extra_dims:
        dims += f'<xbrldi:explicitMember dimension="{dimension}">us-gaap:{m}</xbrldi:explicitMember>'
    segment = f"<xbrli:segment>{dims}</xbrli:segment>" if dims else ""
    return (f'<xbrli:context id="{cid}"><xbrli:entity>{segment}</xbrli:entity>'
            f'<xbrli:period><xbrli:startDate>{start}</xbrli:startDate>'
            f'<xbrli:endDate>{end}</xbrli:endDate></xbrli:period></xbrli:context>')


def _fact(concept, cid, millions):
    return (f'<ix:nonFraction name="us-gaap:{concept}" contextRef="{cid}" unitRef="usd" '
            f'decimals="-6" scale="6">{millions:,}</ix:nonFraction>')


REV = "RevenueFromContractWithCustomerExcludingAssessedTax"
COST = "CostOfGoodsAndServicesSold"


def _doc() -> bytes:
    cy, py = ("2025-09-28", FY_END), ("2024-09-29", "2025-09-27")
    contexts = [
        _ctx("total", *cy), _ctx("total_py", *py),
        _ctx("iphone", *cy, "IPhoneMember"), _ctx("iphone_py", *py, "IPhoneMember"),
        _ctx("wear", *cy, "WearablesHomeandAccessoriesMember"),
        # Prior year is LARGER than current: the old "keep the biggest value" bug picked this.
        _ctx("wear_py", *py, "WearablesHomeandAccessoriesMember"),
        _ctx("product", *cy, "ProductMember"),
        _ctx("service", *cy, "ServiceMember"),
        # A segment sliced by another dimension must not be summed with the plain totals.
        _ctx("iphone_us", *cy, "IPhoneMember", [("srt:StatementGeographicalAxis", "USMember")]),
    ]
    facts = [
        _fact(REV, "total", 400), _fact(REV, "total_py", 380),
        _fact(REV, "iphone", 250), _fact(REV, "iphone_py", 240),
        _fact(REV, "wear", 30), _fact(REV, "wear_py", 37),
        _fact(REV, "product", 280), _fact(REV, "service", 120),
        _fact(REV, "iphone_us", 100),
        _fact(COST, "total", 220), _fact(COST, "product", 190), _fact(COST, "service", 30),
        _fact("PaymentsToAcquirePropertyPlantAndEquipment", "total", 9),
    ]
    return (
        '<html xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" '
        'xmlns:xbrli="http://www.xbrl.org/2003/instance" '
        'xmlns:xbrldi="http://xbrl.org/2006/xbrldi"><body>'
        f'<div style="display:none">{"".join(contexts)}</div><p>{"".join(facts)}</p></body></html>'
    ).encode()


def test_uses_only_the_latest_fiscal_year_and_reconciles():
    facts = _parse_filing(_doc(), FY_END, "FY2026")
    seg = facts.segments
    by_name = {l.name: l for l in seg.lines}
    assert by_name["Wearables Home and Accessories"].revenue["FY2026"] == 30e6  # not last year's 37
    assert set(by_name) == {"iPhone", "Wearables Home and Accessories", "Services"}  # "Product" rollup dropped
    assert seg.total_revenue == 400e6
    assert seg.segment_sum == 400e6
    assert seg.reconciles is True
    assert by_name["iPhone"].pct_of_revenue_latest == 62.5  # 250 / reported 400, not forced to 100


def test_gross_profit_split_and_capex():
    facts = _parse_filing(_doc(), FY_END, "FY2026")
    split = {s.name: s for s in facts.segments.gross_split}
    assert set(split) == {"Products", "Services"}
    assert split["Services"].gross_margin_pct == 75.0  # (120 - 30) / 120
    assert split["Services"].pct_of_gross_profit == 50.0  # 90 / (400 - 220)
    assert facts.capex == 9e6


def test_reconciling_subset_prefers_most_granular_breakdown():
    values = {"Product": 280, "iPhone": 250, "Wearables": 30, "Service": 120}
    assert set(_reconciling_subset(values, 400)) == {"iPhone", "Wearables", "Service"}
    assert _reconciling_subset({"A": 10, "B": 20}, 400) is None


def test_reconciling_subset_rejects_overlap_that_is_only_roughly_right():
    # Tesla-shaped: "Energy" is the rollup of "EnergySales" + "EnergyLeasing". The overlapping
    # set sums to 95.1 (0.3% off); the true breakdown sums to exactly 94.8.
    values = {
        "AutoSales": 65.8, "Credits": 2.0, "AutoLeasing": 1.7,
        "Energy": 12.8, "EnergySales": 12.3, "EnergyLeasing": 0.5, "ServicesAndOther": 12.5,
    }
    chosen = set(_reconciling_subset(values, 94.8))
    assert chosen == {"AutoSales", "Credits", "AutoLeasing", "EnergySales", "EnergyLeasing", "ServicesAndOther"}


def test_humanize_fixes_known_filer_quirks_without_breaking_place_names():
    assert _humanize("IPhoneMember") == "iPhone"
    assert _humanize("ServiceMember") == "Services"
    assert _humanize("WearablesHomeandAccessoriesMember") == "Wearables Home and Accessories"
    assert _humanize("IrelandSegmentMember") == "Ireland Segment"


def test_humanize_restores_digits_a_filer_spelled_out():
    assert (_humanize("MicrosoftThreeSixFiveCommercialProductsAndCloudServicesMember")
            == "Microsoft 365 Commercial Products and Cloud Services")


def test_parse_filing_none_when_nothing_tagged():
    html = b"<html><body><p>No XBRL here.</p></body></html>"
    assert _parse_filing(html, FY_END, "FY2026") is None
