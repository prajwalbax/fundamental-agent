"""End-to-end pipeline runs with a fake data source and a stubbed model. No network, no Ollama."""
from datetime import datetime, timedelta, timezone

import pytest

from agent import golden, ops
from agent.analysis.record import build_record
from agent.contracts.manifest import ManifestV1
from agent.llm import client, narrate
from agent.llm.client import GenerationResult
from agent.llm.models import ModelError, ResolvedModels
from agent.orchestrator import RunOptions, run
from agent.regenerate import regenerate
from tests.fixtures import snapshot
from tests.test_ingest import FakeSource


@pytest.fixture
def dirs(tmp_path):
    return {"runs_dir": tmp_path / "runs", "reports_dir": tmp_path / "reports", "snapshots_dir": tmp_path / "snaps"}


@pytest.fixture
def models(monkeypatch):
    resolved = ResolvedModels(base="small:1", interpretive="big:1")
    monkeypatch.setattr("agent.orchestrator.resolve", lambda *a, **k: resolved)


def _stub_model(monkeypatch, text):
    monkeypatch.setattr(client, "generate", lambda prompt, model=None: GenerationResult(text=text, ok=True, eval_count=100, eval_seconds=2.0))


def _grounded_sentence():
    fy25 = build_record(snapshot()).metrics["operating_margin_pct"][-1]
    return f"Operating margin was {fy25}% in FY2025, an actual reported result."


def _opts(dirs, **kw):
    return RunOptions(ticker="TEST", source=FakeSource(), pdf=False, **dirs, **kw)


def test_grounded_run_is_ok_and_writes_md_html_and_manifest(dirs, models, monkeypatch):
    _stub_model(monkeypatch, _grounded_sentence())
    r = run(_opts(dirs))
    assert r.status == "ok", r.manifest.status_reason
    assert set(r.outputs) == {"md", "html"}
    assert all(p.exists() for p in r.outputs.values())
    m = ManifestV1.model_validate_json((r.run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert m.validator.passed and m.validator.figures_checked == len(narrate.SECTIONS) and m.validator.figures_failed == 0
    assert m.snapshot_sha256 and m.analysis_sha256 and m.prompt_versions
    assert set(m.outputs.values()) and all(len(h) == 64 for h in m.outputs.values())
    assert [s.name for s in m.stages] == ["ingest", "analyze", "resolve_models", "narrate", "render"]
    assert m.validator.sections[0].tokens_per_second == 50.0
    md = r.outputs["md"].read_text(encoding="utf-8")
    assert "Not investment advice" in md and "## Methodology" in md and "Data as of 2026-" in md


def test_invented_number_holds_the_run_and_renders_nothing(dirs, models, monkeypatch):
    _stub_model(monkeypatch, "Revenue grew 973% in FY2025.")
    r = run(_opts(dirs))
    assert r.status == "held"
    assert not list(dirs["reports_dir"].glob("*.html"))
    assert (r.held_dir / "draft.md").exists() and (r.held_dir / "review.json").exists()
    assert "HELD FOR REVIEW" in (r.held_dir / "draft.md").read_text(encoding="utf-8")
    assert r.manifest.validator.figures_failed > 0 and r.manifest.retries == len(narrate.SECTIONS)


def test_no_llm_run_is_ok(dirs):
    r = run(_opts(dirs, use_llm=False))
    assert r.status == "ok" and r.manifest.narration == "skipped"


def test_unavailable_model_fails_without_fallback(dirs, monkeypatch):
    def boom(*a, **k):
        raise ModelError("Ollama unreachable")

    monkeypatch.setattr("agent.orchestrator.resolve", boom)
    r = run(_opts(dirs))
    assert r.status == "failed" and "model unavailable" in r.manifest.status_reason
    assert (r.run_dir / "manifest.json").exists()


def test_ingestion_failure_with_no_cache_is_recorded(dirs):
    r = run(RunOptions(ticker="TEST", source=FakeSource(fail=True), pdf=False, use_llm=False, **dirs))
    assert r.status == "failed" and r.manifest.status_reason.startswith("ingestion failed")
    assert (r.run_dir / "manifest.json").exists()


def test_regenerate_reproduces_the_record_hash(dirs):
    r = run(_opts(dirs, use_llm=False))
    again = regenerate(r.manifest.run_id, runs_dir=dirs["runs_dir"], snapshots_dir=dirs["snapshots_dir"])
    assert again.record_match and again.rebuilt_sha256 == r.manifest.analysis_sha256


def test_golden_roundtrip_detects_a_changed_figure(tmp_path, monkeypatch):
    snap = snapshot()
    d = tmp_path / "TEST"
    d.mkdir()
    (d / "snapshot.json").write_text(snap.model_dump_json(), encoding="utf-8")
    golden.approve("TEST", root=tmp_path)
    assert golden.diff("TEST", root=tmp_path) == []
    import agent.analysis.record as record_mod

    real = record_mod.build_metrics

    def drifted(data):  # simulates a formula change in the analysis module
        m = real(data)
        m["gross_margin_pct"] = [None if v is None else v + 0.1 for v in m["gross_margin_pct"]]
        return m

    monkeypatch.setattr(record_mod, "build_metrics", drifted)
    changes = golden.diff("TEST", root=tmp_path)
    assert any("metrics.gross_margin_pct.FY2025" in c for c in changes)


def test_stats_flags_validator_failure_rate(dirs, models, monkeypatch):
    _stub_model(monkeypatch, "Revenue grew 973% in FY2025.")
    run(_opts(dirs))
    s = ops.stats(since_hours=1, runs_dir=dirs["runs_dir"])
    assert s.runs == 1 and s.held == 1 and s.validator_failure_rate == 1.0
    assert any("Validator failure rate" in a for a in s.alerts)


def test_prune_keeps_referenced_and_recent_snapshots(dirs):
    r = run(_opts(dirs, use_llm=False))
    future = datetime.now(timezone.utc) + timedelta(days=500)
    kept = ops.prune(400, snapshots_dir=dirs["snapshots_dir"], runs_dir=dirs["runs_dir"], now=future, dry_run=True)
    assert kept == []  # referenced by the run's manifest
    gone = ops.prune(400, include_referenced=True, snapshots_dir=dirs["snapshots_dir"],
                     runs_dir=dirs["runs_dir"], now=future, dry_run=True)
    assert len(gone) == 1
    assert ops.prune(400, include_referenced=True, snapshots_dir=dirs["snapshots_dir"],
                     runs_dir=dirs["runs_dir"], dry_run=True) == []  # not old yet today
    assert r.status == "ok"
