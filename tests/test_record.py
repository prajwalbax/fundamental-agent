from agent.analysis import formulas
from agent.analysis.record import build_record, record_hash
from agent.contracts.record import AnalysisRecordV1
from agent.contracts.snapshot import SnapshotV1
from tests.fixtures import snapshot


def test_record_is_deterministic():
    a, b = build_record(snapshot()), build_record(snapshot())
    assert a.sha256 == b.sha256
    assert a.snapshot_sha256 == snapshot().sha256


def test_record_survives_json_round_trip_of_the_snapshot():
    snap = snapshot()
    reloaded = SnapshotV1.model_validate_json(snap.model_dump_json())
    assert build_record(reloaded).sha256 == build_record(snap).sha256


def test_record_hash_matches_its_contents():
    record = build_record(snapshot())
    reloaded = AnalysisRecordV1.model_validate_json(record.model_dump_json())
    assert record_hash(reloaded) == record.sha256


def test_every_figure_has_a_registered_formula_and_inputs():
    record = build_record(snapshot(), strict=True)  # strict raises on any unregistered figure
    known = {spec.formula_id for spec in formulas.REGISTRY.values()}
    assert record.figures
    for f in record.figures:
        assert f.formula_id in known
        assert f.inputs.snapshot_sha256 == record.snapshot_sha256


def test_series_figures_are_keyed_by_fiscal_year():
    figs = build_record(snapshot()).figure_map()
    assert "metrics.gross_margin_pct.FY2025" in figs
    assert figs["metrics.gross_margin_pct.FY2025"].unit == "pct"
    assert figs["metrics.free_cash_flow.FY2025"].formula_id == "fcf.v1"
    assert "segments.lines.iPhone.pct_of_revenue_latest" in figs


def test_business_summary_numbers_are_not_citable_figures():
    record = build_record(snapshot())
    assert "164,000" in record.source_text.business_summary
    assert not any(f.value == 164000 for f in record.figures)


def test_split_inside_window_is_flagged():
    record = build_record(snapshot())
    assert any("stock split" in f["title"].lower() for f in record.flags)


def test_methodology_lists_each_formula_once():
    rows = formulas.methodology()
    ids = [r["formula_id"] for r in rows]
    assert len(ids) == len(set(ids))
    assert "reverse_dcf.v1" in ids
