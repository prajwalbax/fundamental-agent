"""Web front end: request resolver, job runner and HTTP routes. No network, no LLM."""
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from agent.web import resolver
from agent.web.jobs import JobManager
from agent.web.resolver import Match, ResolveError, parse_model_reply, resolve
from agent.web.server import create_app

YAHOO = {
    "Tesla, Inc.": [Match("TSLA", "Tesla, Inc.", "NASDAQ"), Match("MU", "Micron Technology, Inc.", "NASDAQ"),
                    Match("TSLA.TO", "Tesla, Inc.", "Toronto")],
    "TSLA": [Match("TSLA", "Tesla, Inc.", "NASDAQ")],
    "Reliance Industries Limited": [Match("RELIANCE.NS", "Reliance Industries Limited", "NSE")],
    "Tesla": [Match("TSLA", "Tesla, Inc.", "NASDAQ")],
    "KO": [Match("KO", "The Coca-Cola Company", "NYSE")],
}


def search(text):
    return list(YAHOO.get(text, []))


def model(reply):
    return lambda query, tag: reply


def broken(query, tag):
    raise RuntimeError("Groq returned HTTP 503")


# ---------------------------------------------------------------- resolver

def test_model_ticker_used_when_yahoo_lists_it():
    r = resolve("I want a fundamental analysis report on Tesla", ask=model(("Tesla, Inc.", "TSLA")), search=search)
    assert (r.ticker, r.method, r.note) == ("TSLA", "model", "")
    assert [a.ticker for a in r.alternatives] == ["TSLA.TO"]  # Yahoo's unrelated "MU" dropped


def test_wrong_model_ticker_is_replaced_by_the_listed_match():
    r = resolve("Reliance Industries", ask=model(("Reliance Industries Limited", "REJEL")), search=search)
    assert r.ticker == "RELIANCE.NS"
    assert "REJEL" in r.note


def test_request_naming_no_company_is_refused():
    with pytest.raises(ResolveError):
        resolve("what's the weather", ask=model(("", "")), search=search)


def test_unknown_company_is_refused():
    with pytest.raises(ResolveError):
        resolve("report on Nonexistent Corp", ask=model(("Nonexistent Corp", "NXC")), search=search)


def test_model_outage_falls_back_to_search_and_says_so():
    r = resolve("I want a fundamental analysis report on Tesla", ask=broken, search=search)
    assert (r.ticker, r.method) == ("TSLA", "search")
    assert "unavailable" in r.note


def test_typed_ticker_skips_the_model():
    def never(query, tag):
        raise AssertionError("model must not be called for a typed ticker")
    assert resolve("$ko", ask=never, search=search).ticker == "KO"
    assert resolve("KO", ask=never, search=search).method == "direct"


def test_parse_model_reply_tolerates_prose():
    assert parse_model_reply('Sure! {"company": "Apple Inc.", "ticker": "$aapl"} hope that helps') == ("Apple Inc.", "AAPL")
    with pytest.raises(RuntimeError):
        parse_model_reply("I think it's Apple")


@pytest.mark.parametrize("t,ok", [("TSLA", True), ("BRK-B", True), ("RELIANCE.NS", True),
                                   ("../etc", False), ("A/B", False), ("", False), ("tsla", False)])
def test_ticker_validation(t, ok):
    assert resolver.is_valid_ticker(t) is ok


# ---------------------------------------------------------------- jobs

def _fake_run(status="ok", outputs=None):
    def run(opts):
        for s in ("ingest", "analyze", "narrate", "render"):
            opts.on_stage(s)
        manifest = SimpleNamespace(status=status, status_reason="" if status == "ok" else "held: grounding",
                                   run_id=f"{opts.ticker}_X")
        return SimpleNamespace(manifest=manifest, outputs=outputs or {})
    return run


def _wait(jobs, job_id):
    for _ in range(200):
        j = jobs.get(job_id)
        if j["status"] not in ("queued", "running"):
            return j
        time.sleep(0.01)
    raise AssertionError("job never finished")


def test_job_records_stages_and_outputs(tmp_path):
    jobs = JobManager(runner=_fake_run(outputs={"html": tmp_path / "T_X.html", "pdf": tmp_path / "T_X.pdf"}))
    j = _wait(jobs, jobs.submit("TSLA").id)
    assert j["status"] == "ok"
    assert j["stages_done"] == ["ingest", "analyze", "narrate", "render"]
    assert j["outputs"] == {"html": "T_X.html", "pdf": "T_X.pdf"}


def test_held_job_exposes_no_outputs():
    jobs = JobManager(runner=_fake_run(status="held", outputs={"draft_md": "x"}))
    j = _wait(jobs, jobs.submit("TSLA").id)
    assert (j["status"], j["outputs"]) == ("held", {})


def test_crashing_runner_marks_job_failed():
    def boom(opts):
        raise ValueError("kaput")
    jobs = JobManager(runner=boom)
    j = _wait(jobs, jobs.submit("TSLA").id)
    assert j["status"] == "failed" and "kaput" in j["reason"]


# ---------------------------------------------------------------- HTTP

@pytest.fixture
def app_client(tmp_path):
    (tmp_path / "TSLA_X.html").write_text("<html>report</html>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("no", encoding="utf-8")
    jobs = JobManager(runner=_fake_run(outputs={"html": tmp_path / "TSLA_X.html"}))
    app = create_app(jobs=jobs, reports_dir=tmp_path, tape_fetcher=lambda: [{"symbol": "KO", "price": 1.0, "change_pct": 0.5}],
                     resolve_fn=lambda q: resolve(q, ask=model(("Tesla, Inc.", "TSLA")), search=search))
    return TestClient(app)


def test_page_and_meta_served(app_client):
    assert "fundanalyst" in app_client.get("/").text
    m = app_client.get("/api/meta").json()
    assert m["stages"][0]["id"] == "ingest" and m["disclaimer"]


def test_resolve_route(app_client):
    r = app_client.post("/api/resolve", json={"query": "report on Tesla"})
    assert r.status_code == 200 and r.json()["ticker"] == "TSLA"


def test_report_route_rejects_path_like_tickers(app_client):
    assert app_client.post("/api/reports", json={"ticker": "../../x"}).status_code == 422


def test_report_route_runs_a_job(app_client):
    job = app_client.post("/api/reports", json={"ticker": "tsla"}).json()
    assert job["ticker"] == "TSLA"
    for _ in range(200):
        j = app_client.get(f"/api/reports/{job['id']}").json()
        if j["status"] == "ok":
            break
        time.sleep(0.01)
    assert app_client.get(f"/reports/{j['outputs']['html']}").text == "<html>report</html>"


def test_report_files_are_confined_to_reports_dir(app_client):
    assert app_client.get("/reports/secret.txt").status_code == 404
    assert app_client.get("/reports/..%2Fsecret.html").status_code == 404
    assert app_client.get("/api/reports/nope").status_code == 404


def test_tape_route(app_client):
    assert app_client.get("/api/tape").json()["items"][0]["symbol"] == "KO"


def test_job_reports_the_model_and_a_fallback():
    def run(opts):
        manifest = SimpleNamespace(status="ok", status_reason="fallback model groq:b used: quota", run_id="T_X",
                                   models=[SimpleNamespace(tag="groq:b")], model_fallback_used=True)
        return SimpleNamespace(manifest=manifest, outputs={})
    jobs = JobManager(runner=run)
    j = _wait(jobs, jobs.submit("TSLA").id)
    assert (j["model"], j["model_fallback"]) == ("groq:b", True)


def test_job_tracks_narration_section_progress():
    def run(opts):
        opts.on_stage("narrate")
        opts.on_section(7, 16)
        manifest = SimpleNamespace(status="ok", status_reason="", run_id="T_X")
        return SimpleNamespace(manifest=manifest, outputs={})
    jobs = JobManager(runner=run)
    j = _wait(jobs, jobs.submit("TSLA").id)
    assert (j["sections_done"], j["sections_total"]) == (7, 16)


def test_static_files_are_revalidated_on_every_load(app_client):
    r = app_client.get("/static/styles.css")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"


def _slow_run(release):
    def run(opts):
        opts.on_stage("ingest")
        release.wait(5)
        return SimpleNamespace(manifest=SimpleNamespace(status="ok", status_reason="", run_id="T_X"), outputs={})
    return run


def test_a_second_request_for_the_same_company_joins_the_running_report():
    import threading
    release = threading.Event()
    calls = []

    def run(opts):
        calls.append(opts.ticker)
        return _slow_run(release)(opts)
    jobs = JobManager(runner=run)
    first = jobs.submit("MSFT", refresh=False)
    second = jobs.submit("MSFT", refresh=False)
    other = jobs.submit("AAPL", refresh=False)
    assert second.id == first.id and other.id != first.id
    release.set()
    _wait(jobs, other.id)
    assert calls == ["MSFT", "AAPL"]  # Microsoft ran once


def test_different_options_or_a_finished_report_start_a_new_run():
    import threading
    release = threading.Event()
    jobs = JobManager(runner=_slow_run(release))
    a = jobs.submit("MSFT", refresh=False)
    b = jobs.submit("MSFT", refresh=True)
    assert a.id != b.id
    release.set()
    _wait(jobs, b.id)
    assert jobs.submit("MSFT", refresh=False).id != a.id  # finished: a new request runs again


def test_report_route_says_when_it_joined(tmp_path):
    import threading
    release = threading.Event()
    app = create_app(jobs=JobManager(runner=_slow_run(release)), reports_dir=tmp_path, tape_fetcher=lambda: [])
    client = TestClient(app)
    one = client.post("/api/reports", json={"ticker": "MSFT"}).json()
    two = client.post("/api/reports", json={"ticker": "msft"}).json()
    release.set()
    assert (one["joined"], two["joined"], two["id"]) == (False, True, one["id"])
    assert "key" not in two
