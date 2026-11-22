import json

import pytest

from agent.contracts import SCHEMAS, SCHEMAS_DIR, schema_json
from agent.contracts.hashing import canonical_hash
from agent.data import snapshot_store
from agent.data.snapshot_store import SnapshotIntegrityError
from tests.fixtures import snapshot


def test_canonical_hash_ignores_key_order():
    assert canonical_hash({"a": 1, "b": [1, 2]}) == canonical_hash({"b": [1, 2], "a": 1})
    assert canonical_hash({"a": 1}) != canonical_hash({"a": 2})


def test_snapshot_hash_verifies_and_detects_tampering():
    snap = snapshot()
    assert snap.verify()
    snap.payload.years[0].revenue = 1.0
    assert not snap.verify()


def test_snapshot_records_gaps_and_summary_hash():
    snap = snapshot()
    assert snap.summary_sha256 and len(snap.summary_sha256) == 64
    # The fixture's quarters have every field; TTM is None, so no TTM gap entry either.
    assert all(isinstance(v, list) for v in snap.gaps.values())


def test_store_is_immutable_and_loads_by_hash(tmp_path):
    snap = snapshot()
    path = snapshot_store.save(snap, root=tmp_path)
    with pytest.raises(FileExistsError):
        snapshot_store.save(snap, root=tmp_path)
    assert snapshot_store.load(snap.sha256, root=tmp_path).sha256 == snap.sha256
    assert snapshot_store.load(snap.sha256, ticker="TEST", root=tmp_path).sha256 == snap.sha256
    assert path.name.endswith(f"_{snap.sha256[:12]}.json")


def test_store_rejects_a_tampered_file(tmp_path):
    snap = snapshot()
    path = snapshot_store.save(snap, root=tmp_path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["payload"]["years"][0]["revenue"] = 1.0
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(SnapshotIntegrityError):
        snapshot_store.read(path)


def test_latest_respects_ttl(tmp_path):
    snap = snapshot()  # fetched 2026-11-20
    snapshot_store.save(snap, root=tmp_path)
    assert snapshot_store.latest("TEST", max_age_hours=None, root=tmp_path) is not None
    assert snapshot_store.latest("TEST", max_age_hours=0.001, root=tmp_path) is None


@pytest.mark.parametrize("name", sorted(SCHEMAS))
def test_committed_json_schema_matches_model(name):
    path = SCHEMAS_DIR / f"{name}.json"
    assert path.exists(), f"missing {path}; run `python -m agent schemas`"
    assert path.read_text(encoding="utf-8") == schema_json(SCHEMAS[name]), (
        f"{name} schema drifted from its model. Run `python -m agent schemas`; if a required "
        "field changed, bump the schema version (design: major version bump)."
    )
