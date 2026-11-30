"""The fallback chain: when a model's daily quota runs out (or it stops answering), the run
moves to the next model instead of failing, and says so. No network, no LLM."""
import pytest

from agent.analysis.record import build_record
from agent.config import settings
from agent.llm import client
from agent.llm.client import GenerationResult
from agent.llm.models import ModelError, fallback, fallback_chain, resolve
from agent.orchestrator import RunOptions, run
from tests.fixtures import snapshot
from tests.test_ingest import FakeSource

PRIMARY = "groq:qwen/qwen3.8-27b"
BIG = "groq:openai/gpt-oss-120b"
SMALL = "groq:openai/gpt-oss-20b"
LOCAL = "gemma:1"
ALL_GROQ = ["qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"]


class FakeResponse:
    def __init__(self, status=200, body=None, headers=None, text=""):
        self.status_code, self._body, self.headers, self.text = status, body or {}, headers or {}, text

    def json(self):
        return self._body


TPD_429 = ("Rate limit reached for model `qwen/qwen3.8-27b` on tokens per day (TPD): Limit 200000, "
           "Used 199969, Requested 3304. Please try again in 23m33.936s.")


@pytest.fixture
def chain(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(settings, "primary_model", PRIMARY)
    monkeypatch.setattr(settings, "primary_interpretive_model", "")
    monkeypatch.setattr(settings, "fallback_models", f"{BIG}, {SMALL}")
    monkeypatch.setattr(settings, "fallback_model", LOCAL)
    monkeypatch.setattr(settings, "fallback_model_digest", "")
    # Groq lists every model; only the quota memory makes one unusable.
    monkeypatch.setattr(client.requests, "get",
                        lambda *a, **k: FakeResponse(body={"data": [{"id": i} for i in ALL_GROQ]}))
    monkeypatch.setattr(client, "installed_models", lambda: {})  # no local Ollama on the server


# ---------------------------------------------------------------- quota detection

@pytest.mark.parametrize("text,seconds", [
    ("Please try again in 23m33.936s.", 23 * 60 + 33.936),
    ("Please try again in 1h2m3s.", 3723),
    ("Please try again in 250ms.", 0.25),
    ("Please try again in 7.2225s.", 7.2225),
    ("no hint here", None),
])
def test_parse_wait(text, seconds):
    got = client.parse_wait(text)
    assert got == (pytest.approx(seconds) if seconds is not None else None)


def test_a_daily_quota_429_is_remembered_and_stops_further_calls(chain, monkeypatch):
    posts = []
    monkeypatch.setattr(client.requests, "post",
                        lambda *a, **k: posts.append(1) or FakeResponse(429, text=TPD_429))
    monkeypatch.setattr(client.time, "sleep", lambda s: pytest.fail("must not wait out a daily quota"))
    assert not client.generate("hi", PRIMARY).ok
    assert len(posts) == 1  # the transport retry sees the memory and doesn't call again
    left = client.quota_exhausted_for(PRIMARY)
    assert left == pytest.approx(23 * 60 + 33.9, abs=5)
    assert "daily token quota is used up" in client.groq_problem(PRIMARY)
    assert client.quota_exhausted_for(BIG) is None  # quotas are per model


def test_per_day_wording_counts_as_a_quota_even_with_a_short_wait(chain, monkeypatch):
    monkeypatch.setattr(client.requests, "post", lambda *a, **k: FakeResponse(
        429, headers={"retry-after": "5"}, text="Rate limit reached on requests per day (RPD)"))
    monkeypatch.setattr(client.time, "sleep", lambda s: pytest.fail("must not wait"))
    assert not client.generate("hi", PRIMARY).ok
    assert client.quota_exhausted_for(PRIMARY) is not None


def test_a_per_minute_429_is_not_a_quota(chain, monkeypatch):
    replies = [FakeResponse(429, headers={"retry-after": "2"}, text="tokens per minute (TPM)"),
               FakeResponse(body={"choices": [{"message": {"content": "- A: b"}}]})]
    monkeypatch.setattr(client.requests, "post", lambda *a, **k: replies.pop(0))
    monkeypatch.setattr(client.time, "sleep", lambda s: None)
    assert client.generate("hi", PRIMARY).ok
    assert client.quota_exhausted_for(PRIMARY) is None


def test_quota_memory_expires(chain):
    client.mark_quota_exhausted(PRIMARY, 60)
    client._EXHAUSTED["qwen/qwen3.8-27b"] -= 61
    assert client.quota_exhausted_for(PRIMARY) is None
    assert client.groq_problem(PRIMARY) is None


# ---------------------------------------------------------------- resolve

def test_chain_order_and_dedupe(chain, monkeypatch):
    monkeypatch.setattr(settings, "fallback_models", f" {BIG},{SMALL},,{BIG} ")
    assert fallback_chain() == [BIG, SMALL, LOCAL]


def test_primary_with_a_used_up_quota_moves_to_the_next_hosted_model(chain):
    client.mark_quota_exhausted(PRIMARY, 1400)
    r = resolve()
    assert (r.base, r.interpretive, r.fallback_used, r.can_fallback) == (BIG, BIG, True, True)
    assert "daily token quota" in r.fallback_reason
    assert r.tried == [PRIMARY, BIG]


def test_the_chain_skips_every_unusable_model_and_says_why(chain):
    client.mark_quota_exhausted(PRIMARY, 1400)
    client.mark_quota_exhausted(BIG, 600)
    r = resolve()
    assert r.base == SMALL and r.tried == [PRIMARY, BIG, SMALL]
    assert "fallback 'groq:openai/gpt-oss-120b' unusable" in r.fallback_reason


def test_no_model_left_is_a_clear_error_naming_every_model(chain):
    for tag in (PRIMARY, BIG, SMALL):
        client.mark_quota_exhausted(tag, 600)
    with pytest.raises(ModelError) as e:
        resolve()
    msg = str(e.value)
    assert all(t in msg for t in (PRIMARY, BIG, SMALL, LOCAL))


def test_an_unpinned_local_fallback_is_skipped_not_fatal_when_hosted_ones_remain(chain, monkeypatch):
    monkeypatch.setattr(settings, "fallback_models", "")
    monkeypatch.setattr(client, "installed_models", lambda: {LOCAL: "sha256:" + "a" * 64})
    with pytest.raises(ModelError, match="no pinned digest"):
        fallback("primary down", tried=[PRIMARY])


def test_an_explicit_model_still_never_falls_back(chain):
    client.mark_quota_exhausted(BIG, 600)
    with pytest.raises(ModelError, match="daily token quota"):
        resolve(model=BIG)


def test_the_last_model_in_the_chain_cannot_fall_back_further(chain):
    r = fallback("x", tried=[PRIMARY, BIG])
    assert r.base == SMALL
    # the local model is still left, so the chain can go on (it will be skipped if unusable)
    assert r.can_fallback


# ---------------------------------------------------------------- whole run

@pytest.fixture
def dirs(tmp_path):
    return {"runs_dir": tmp_path / "runs", "reports_dir": tmp_path / "reports", "snapshots_dir": tmp_path / "snaps"}


def _grounded():
    fy25 = build_record(snapshot()).metrics["operating_margin_pct"][-1]
    return f"- Margin: Operating margin was {fy25}% in FY2025, an actual reported result."


def _models_with_quota(monkeypatch, empty: set):
    """Groq models in `empty` run out of daily quota on their first call; others answer."""
    seen = []

    def fake(prompt, model=None):
        seen.append(model)
        if model in empty:
            client.mark_quota_exhausted(model, 1400)
            return GenerationResult(text="", ok=False)
        return GenerationResult(text=_grounded(), ok=True, eval_count=10, eval_seconds=1.0)
    monkeypatch.setattr(client, "generate", fake)
    return seen


def test_quota_running_out_mid_run_switches_model_and_the_report_still_ships(chain, dirs, monkeypatch):
    seen = _models_with_quota(monkeypatch, {PRIMARY})
    r = run(RunOptions(ticker="TEST", source=FakeSource(), pdf=False, **dirs))
    m = r.manifest
    assert r.status == "ok"
    assert m.model_fallback_used and m.models_tried == [PRIMARY, BIG]
    assert "ran out of its daily token quota" in m.model_fallback_reason
    assert f"fallback model {BIG} used" in m.status_reason
    assert {s.model for s in m.validator.sections} == {BIG}  # never a mix of models
    assert PRIMARY in seen and BIG in seen


def test_the_run_keeps_going_down_the_chain(chain, dirs, monkeypatch):
    _models_with_quota(monkeypatch, {PRIMARY, BIG})
    r = run(RunOptions(ticker="TEST", source=FakeSource(), pdf=False, **dirs))
    assert r.status == "ok"
    assert r.manifest.models_tried == [PRIMARY, BIG, SMALL]
    assert {s.model for s in r.manifest.validator.sections} == {SMALL}


def test_the_next_report_skips_the_exhausted_model_without_calling_it(chain, dirs, monkeypatch):
    seen = _models_with_quota(monkeypatch, {PRIMARY})
    run(RunOptions(ticker="TEST", source=FakeSource(), pdf=False, **dirs))
    seen.clear()
    r = run(RunOptions(ticker="TEST", source=FakeSource(), pdf=False, refresh=False, **dirs))
    assert r.status == "ok" and PRIMARY not in seen
    assert r.manifest.models_tried == [PRIMARY, BIG]


def test_every_model_exhausted_fails_the_run_cleanly(chain, dirs, monkeypatch):
    _models_with_quota(monkeypatch, {PRIMARY, BIG, SMALL})
    r = run(RunOptions(ticker="TEST", source=FakeSource(), pdf=False, **dirs))
    assert r.status == "failed"
    assert "No narration model could be used" in r.manifest.status_reason
    assert r.manifest.models_tried == [PRIMARY, BIG, SMALL, LOCAL]


def test_no_model_fallback_flag_still_turns_the_chain_off(chain, dirs, monkeypatch):
    _models_with_quota(monkeypatch, {PRIMARY})
    r = run(RunOptions(ticker="TEST", source=FakeSource(), pdf=False, allow_model_fallback=False, **dirs))
    assert r.status == "held" and not r.manifest.model_fallback_used
