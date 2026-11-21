from agent.data.segments import _parse_segments

_FIXTURE_HTML = b"""
<html xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" xmlns:xbrli="http://www.xbrl.org/2003/instance">
<body>
<div style="display:none">
  <xbrli:context id="ctx-iphone">
    <xbrli:entity>
      <xbrli:segment>
        <xbrldi:explicitMember xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
          dimension="us-gaap:ProductOrServiceAxis">us-gaap:IPhoneMember</xbrldi:explicitMember>
      </xbrli:segment>
    </xbrli:entity>
  </xbrli:context>
  <xbrli:context id="ctx-services">
    <xbrli:entity>
      <xbrli:segment>
        <xbrldi:explicitMember xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
          dimension="us-gaap:ProductOrServiceAxis">us-gaap:ServicesMember</xbrldi:explicitMember>
      </xbrli:segment>
    </xbrli:entity>
  </xbrli:context>
</div>
<p>
  <ix:nonFraction name="us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax"
    contextRef="ctx-iphone" unitRef="usd" decimals="-6" scale="6">254100</ix:nonFraction>
  <ix:nonFraction name="us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax"
    contextRef="ctx-services" unitRef="usd" decimals="-6" scale="6">123300</ix:nonFraction>
</p>
</body>
</html>
"""


def test_parse_segments_extracts_members_and_shares():
    result = _parse_segments(_FIXTURE_HTML, "FY2026")
    assert result is not None
    names = {line.name for line in result.lines}
    assert "iPhone" in names
    assert "Services" in names
    iphone = next(l for l in result.lines if l.name == "iPhone")
    services = next(l for l in result.lines if l.name == "Services")
    assert iphone.revenue["FY2026"] == 254100 * 1e6
    assert services.pct_of_revenue_latest == round(100 * 123300 / (254100 + 123300), 1)


def test_parse_segments_none_when_no_segment_contexts():
    html = b"<html><body><p>No segments here.</p></body></html>"
    assert _parse_segments(html, "FY2026") is None
