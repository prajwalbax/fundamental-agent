"""Report themes: every theme renders the same content, carries the colours the charts read,
and is recorded in the manifest. No browser: PDFs are not rendered here."""
import re

import pytest

from agent.config import settings
from agent.contracts.manifest import ManifestV1
from agent.orchestrator import RunOptions, run
from agent.report.preview import count_pages, newest_run, render_previews, report_from_run
from agent.report.render_html import render_html
from agent.report.themes import THEMES, get_theme
from tests.test_ingest import FakeSource
from tests.test_report_v2 import _report

# The chart script reads these with getComputedStyle, so a theme that drops one draws blank charts.
CHART_VARS = ("--s1", "--s2", "--s3", "--good", "--bad", "--mid", "--muted", "--ink", "--grid", "--surface")


@pytest.mark.parametrize("name", [n for n in THEMES if n != "classic"])
def test_each_theme_sets_every_colour_the_charts_read(name):
    css = get_theme(name).css()
    block = re.search(r":root\.t-" + name + r"\{(.*?)\}", css, re.S)
    assert block, f"{name}.css must scope its palette with :root.t-{name}"
    for var in CHART_VARS:
        assert var + ":" in block.group(1), f"{name} is missing {var}"


@pytest.mark.parametrize("name", list(THEMES))
def test_every_theme_renders_the_same_content(name):
    report = _report({"business": "- Model: It sells phones.", "verdict": "- Price: Priced above bull case."})
    html = render_html(report, name)
    assert f'class="t-{name}"' in html and get_theme(name).fonts_url in html
    assert "It sells phones." in html and "window.__chartsDone" in html
    if name == "classic":
        # unchanged look; no data-theme, so the screen view still follows the OS dark mode
        assert '<style id="theme-' not in html and '<html lang="en" class="t-classic">' in html
    else:
        assert f'<style id="theme-{name}">' in html


def test_unknown_theme_is_refused_with_the_choices():
    with pytest.raises(ValueError, match="glass"):
        get_theme("neon")


def test_default_theme_comes_from_settings(monkeypatch):
    monkeypatch.setattr(settings, "report_theme", "editorial")
    assert get_theme().name == "editorial"
    assert 'class="t-editorial"' in render_html(_report())


def test_run_records_and_uses_the_theme(tmp_path):
    dirs = {"runs_dir": tmp_path / "runs", "reports_dir": tmp_path / "reports", "snapshots_dir": tmp_path / "snaps"}
    r = run(RunOptions(ticker="TEST", source=FakeSource(), pdf=False, use_llm=False, theme="research", **dirs))
    assert r.status == "ok" and r.manifest.report_theme == "research"
    assert 'class="t-research"' in r.outputs["html"].read_text(encoding="utf-8")
    saved = ManifestV1.model_validate_json((r.run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert saved.report_theme == "research"


def test_unknown_theme_fails_the_render_not_the_whole_process(tmp_path):
    dirs = {"runs_dir": tmp_path / "runs", "reports_dir": tmp_path / "reports", "snapshots_dir": tmp_path / "snaps"}
    r = run(RunOptions(ticker="TEST", source=FakeSource(), pdf=False, use_llm=False, theme="neon", **dirs))
    assert r.status == "failed" and "Unknown report theme" in r.manifest.status_reason


def test_previews_rebuild_a_finished_run_in_every_theme(tmp_path):
    dirs = {"runs_dir": tmp_path / "runs", "reports_dir": tmp_path / "reports", "snapshots_dir": tmp_path / "snaps"}
    r = run(RunOptions(ticker="TEST", source=FakeSource(), pdf=False, use_llm=False, **dirs))
    assert newest_run(dirs["runs_dir"]) == r.run_dir
    assert newest_run(dirs["runs_dir"], ticker="test") == r.run_dir
    assert report_from_run(r.run_dir)["analysis_sha256"] == r.manifest.analysis_sha256
    previews = render_previews(r.run_dir, out_dir=tmp_path / "prev", pdf=False)
    assert [p.theme for p in previews] == list(THEMES)
    for p in previews:
        assert p.html.exists() and f'class="t-{p.theme}"' in p.html.read_text(encoding="utf-8")


def test_newest_run_without_a_finished_run_says_so(tmp_path):
    with pytest.raises(FileNotFoundError, match="no finished run"):
        newest_run(tmp_path)


def test_count_pages_reads_page_objects_not_the_pages_tree(tmp_path):
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"<< /Type /Pages /Count 2 >> << /Type /Page >> << /Type/Page /Parent 1 0 R >>")
    assert count_pages(pdf) == 2


# --- the eleven questions (agent/report/builder.py: questions) ---

def test_eleven_questions_from_a_clean_start_to_a_climax():
    from agent.report.builder import QUESTIONS

    assert len(QUESTIONS) == 11
    phases = [phase for _, phase, _, _ in QUESTIONS]
    assert phases[0] == "The setup" and phases[-1] == "The climax" and phases.count("The climax") == 1
    assert phases == sorted(phases, key=["The setup", "The evidence", "The tension", "The climax"].index)
    assert QUESTIONS[-1][0] == "verdict"


def test_every_scorecard_check_answers_exactly_one_question():
    report = _report()
    checks = [c["name"] for c in report["assessment"]["scorecard"]]
    answered = [row["name"] for a in report["story"]["answers"].values() if a["kind"] == "checks" for row in a["checks"]]
    assert sorted(answered) == sorted(checks)
    for a in report["story"]["answers"].values():
        for row in a.get("checks", []):
            assert row["answer"] == {"pass": "Yes", "fail": "No", "mixed": "Partly", "n/a": "Can't tell"}[row["status"]]


def test_every_question_has_a_status_and_the_climax_recaps_the_other_ten():
    s = _report()["story"]
    assert [q["number"] for q in s["questions"]] == list(range(1, 12))
    for q in s["questions"]:
        assert q["status"] in ("pass", "fail", "mixed", "n/a", "info")
    assert sum(1 for q in s["questions"][:-1] if q["recap"]) >= 8


def test_story_is_deterministic_and_adds_no_model_text():
    a, b = _report(), _report()
    assert a["story"] == b["story"]
    assert _report({"business": "word " * 400})["story"]["read_minutes"] > a["story"]["read_minutes"]


def test_html_is_one_section_per_question_ending_in_the_climax():
    html = render_html(_report({"business": "- Model: It sells phones.", "verdict": "- Price: High."}), "midnight")
    assert html.count('<section class="q"') == 10 and html.count('<section class="q climax"') == 1
    assert html.count('class="answer keep"') >= 9
    assert "Eleven questions, one page each" in html and "The ten answers that led here" in html
    assert html.index('id="q-sells"') < html.index('id="q-verdict"') < html.index('id="detail"')
    assert ".q{break-before:page" in html


def test_research_dark_is_the_shipped_default():
    from agent.config import Settings

    assert Settings.model_fields["report_theme"].default == "research-dark"


def test_raster_object_count_flags_image_patterns_images_and_soft_masks(tmp_path):
    from agent.report.preview import raster_objects

    clean = tmp_path / "clean.pdf"
    clean.write_bytes(b"%PDF-1.4 << /Type /Page >> 0 0 595 842 re f << /PatternType 2 /Shading 5 0 R >>")
    dirty = tmp_path / "dirty.pdf"
    dirty.write_bytes(b"%PDF-1.4 << /PatternType 1 /XStep 128 >> << /Subtype /Image >> << /SMask 9 0 R >>")
    assert raster_objects(clean) == 0 and raster_objects(dirty) == 3


def test_research_comes_in_light_and_dark():
    light, dark = get_theme("research"), get_theme("research-dark")
    assert (light.mode, dark.mode) == ("light", "dark") and dark.fonts == light.fonts
    import re
    css = re.sub(r"/\*.*?\*/", "", dark.css(), flags=re.S)  # rules only, not comments
    assert "@page{background:" in css and "gradient" not in css and "box-shadow" not in css  # flat, vector-only
