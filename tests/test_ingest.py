import pytest

from agent.contracts.snapshot import SourceInfo
from agent.data import snapshot_store
from agent.data.ingest import ingest
from tests.fixtures import company, snapshot


class FakeSource:
    name = "fake"

    def __init__(self, fail=False):
        self.fail = fail
        self.calls = 0

    def fetch(self, ticker):
        self.calls += 1
        if self.fail:
            raise ConnectionError("Yahoo is down")
        return company()

    def describe(self, data):
        return [SourceInfo(name="fake")]


def test_fresh_fetch_writes_a_snapshot(tmp_path):
    src = FakeSource()
    r = ingest("TEST", source=src, root=tmp_path)
    assert src.calls == 1 and not r.reused and not r.stale
    assert r.path.exists()
    assert snapshot_store.read(r.path).sha256 == r.snapshot.sha256


def test_snapshot_within_ttl_is_reused(tmp_path):
    src = FakeSource()
    first = ingest("TEST", source=src, root=tmp_path)
    second = ingest("TEST", source=src, root=tmp_path)
    assert src.calls == 1 and second.reused
    assert second.snapshot.sha256 == first.snapshot.sha256


def test_outage_falls_back_to_cached_snapshot_and_marks_stale(tmp_path):
    snapshot_store.save(snapshot(), root=tmp_path)  # older than the TTL
    r = ingest("TEST", source=FakeSource(fail=True), root=tmp_path)
    assert r.stale and r.reused
    assert "Yahoo is down" in r.fetch_error


def test_outage_with_no_cache_raises(tmp_path):
    with pytest.raises(ConnectionError):
        ingest("TEST", source=FakeSource(fail=True), root=tmp_path)
