"""Groq as the default narration provider, with the local Ollama fallback.

No network and no Ollama: requests.post/get, client.groq_problem and client.generate are stubbed.
"""
import pytest

from agent.analysis.record import build_record
from agent.config import settings
from agent.llm import client
from agent.llm.client import GenerationResult
from agent.llm.models import ModelError, ResolvedModels, resolve
from agent.orchestrator import RunOptions, run
from tests.fixtures import snapshot
from tests.test_ingest import FakeSource

DIGEST_A = "sha256:" + "a" * 64
GROQ = "groq:qwen/qwen3.8-27b"


class FakeResponse:
    def __init__(self, status=200, body=None, headers=None, text=""):
        self.status_code, self._body, self.headers, self.text = status, body or {}, headers or {}, text

    def json(self):
        return self._body


def _ok_body(text="Operating margin was 5.0% in FY2025."):
    return {"choices": [{"message": {"content": text}}], "usage": {"completion_tokens": 50, "completion_time": 0.1}}


@pytest.fixture
def keyed(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(settings, "primary_model", GROQ)
    monkeypatch.setattr(settings, "primary_interpretive_model", "")
    monkeypatch.setattr(settings, "fallback_model", "gemma:1")
    monkeypatch.setattr(settings, "fallback_model_digest", DIGEST_A[:19])


# --- client: Groq call path

def test_groq_call_strips_prefix_hides_reasoning_and_sends_the_key(keyed, monkeypatch):
    sent = {}

    def post(url, headers, json, timeout):
        sent.update(url=url, headers=headers, payload=json)
        return FakeResponse(body=_ok_body("<think>hidden</think>Visible answer."))

    monkeypatch.setattr(client.requests, "post", post)
    r = client.generate("hi", GROQ)
    assert r.ok and r.text == "Visible answer." and r.eval_count == 50
    assert sent["payload"]["model"] == "qwen/qwen3.8-27b"
    assert sent["payload"]["reasoning_effort"] == "none"
    assert sent["headers"]["Authorization"] == "Bearer test-key"
    assert sent["url"].endswith("/chat/completions")


def test_groq_short_rate_limit_waits_then_succeeds(keyed, monkeypatch):
    replies = [FakeResponse(429, headers={"retry-after": "2"}), FakeResponse(body=_ok_body())]
    slept = []
    monkeypatch.setattr(client.requests, "post", lambda *a, **k: replies.pop(0))
    monkeypatch.setattr(client.time, "sleep", slept.append)
    assert client.generate("hi", GROQ).ok
    assert slept == [pytest.approx(2.5, abs=0.05)]


def test_groq_daily_quota_fails_without_waiting(keyed, monkeypatch):
    monkeypatch.setattr(client.requests, "post", lambda *a, **k: FakeResponse(429, headers={"retry-after": "9999"}))
    monkeypatch.setattr(client.time, "sleep", lambda s: pytest.fail("must not wait out a daily quota"))
    assert not client.generate("hi", GROQ).ok


def test_groq_server_error_is_a_failed_result_not_an_exception(keyed, monkeypatch):
    monkeypatch.setattr(client.requests, "post", lambda *a, **k: FakeResponse(500, text="boom"))
    r = client.generate("hi", GROQ)
    assert not r.ok and r.transport_retries == 1


def test_plain_tags_still_go_to_ollama(monkeypatch):
    monkeypatch.setattr(client, "_generate_ollama", lambda prompt, model: GenerationResult(text=model, ok=True))
    monkeypatch.setattr(client, "_generate_groq", lambda prompt, tag: pytest.fail("not a Groq model"))
    assert client.generate("hi", "gemma3:4b").text == "gemma3:4b"


def test_default_model_is_the_configured_primary(keyed, monkeypatch):
    monkeypatch.setattr(client, "_generate_groq", lambda prompt, tag: GenerationResult(text=tag, ok=True))
    assert client.generate("hi").text == GROQ


def test_groq_problem_reports_a_missing_key_and_a_missing_model(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "")
    assert "GROQ_API_KEY" in client.groq_problem(GROQ)
    monkeypatch.setattr(settings, "groq_api_key", "k")
    monkeypatch.setattr(client.requests, "get", lambda *a, **k: FakeResponse(body={"data": [{"id": "other/model"}]}))
    assert "no model" in client.groq_problem(GROQ)
    monkeypatch.setattr(client.requests, "get", lambda *a, **k: FakeResponse(body={"data": [{"id": "qwen/qwen3.8-27b"}]}))
    assert client.groq_problem(GROQ) is None


# --- resolve: primary, fallback, and the cases that must not fall back

def test_groq_primary_needs_no_ollama(keyed, monkeypatch):
    monkeypatch.setattr(client, "groq_problem", lambda tag: None)
    monkeypatch.setattr(client, "installed_models", lambda: pytest.fail("Ollama must not be contacted"))
    r = resolve()
    assert (r.base, r.interpretive, r.fallback_used, r.can_fallback) == (GROQ, GROQ, False, True)
    assert r.pins[0].digest is None and r.pins[0].pinned_digest is None


def test_unusable_primary_falls_back_to_gemma_and_says_why(keyed, monkeypatch):
    monkeypatch.setattr(client, "groq_problem", lambda tag: "GROQ_API_KEY is not set")
    r = resolve(installed={"gemma:1": DIGEST_A})
    assert (r.base, r.interpretive, r.fallback_used) == ("gemma:1", "gemma:1", True)
    assert "GROQ_API_KEY is not set" in r.fallback_reason
    assert r.pins[0].pinned_digest and not r.can_fallback


def test_fallback_can_be_switched_off(keyed, monkeypatch):
    monkeypatch.setattr(client, "groq_problem", lambda tag: "Groq is unreachable")
    with pytest.raises(ModelError, match="unreachable"):
        resolve(allow_fallback=False, installed={"gemma:1": DIGEST_A})


def test_an_explicit_groq_model_never_falls_back(keyed, monkeypatch):
    monkeypatch.setattr(client, "groq_problem", lambda tag: "Groq is unreachable")
    with pytest.raises(ModelError, match="unreachable"):
        resolve(model="groq:openai/gpt-oss-120b", installed={"gemma:1": DIGEST_A})


def test_error_names_both_models_when_the_fallback_is_unusable_too(keyed, monkeypatch):
    monkeypatch.setattr(client, "groq_problem", lambda tag: "Groq is unreachable")
    with pytest.raises(ModelError) as e:
        resolve(installed={"something-else": DIGEST_A})
    assert "Groq is unreachable" in str(e.value) and "gemma:1" in str(e.value)


def test_fallback_model_with_a_changed_digest_is_refused(keyed, monkeypatch):
    monkeypatch.setattr(client, "groq_problem", lambda tag: "Groq is unreachable")
    with pytest.raises(ModelError, match="does not match"):
        resolve(installed={"gemma:1": "sha256:" + "b" * 64})


# --- orchestrator: the primary dies mid-run

@pytest.fixture
def dirs(tmp_path):
    return {"runs_dir": tmp_path / "runs", "reports_dir": tmp_path / "reports", "snapshots_dir": tmp_path / "snaps"}


def _grounded_sentence():
    fy25 = build_record(snapshot()).metrics["operating_margin_pct"][-1]
    return f"Operating margin was {fy25}% in FY2025, an actual reported result."


def _gemma_models():
    return ResolvedModels(base="gemma:1", interpretive="gemma:1", fallback_used=True,
                          fallback_reason="the primary model stopped answering during the run")


def _calls(monkeypatch, text):
    seen = []

    def fake(prompt, model=None):
        seen.append(model)
        if model and model.startswith("groq:"):
            return GenerationResult(text="", ok=False)
        return GenerationResult(text=text, ok=True, eval_count=10, eval_seconds=1.0)

    monkeypatch.setattr(client, "generate", fake)
    return seen


def test_primary_outage_mid_run_renarrates_everything_with_the_fallback(dirs, monkeypatch):
    monkeypatch.setattr("agent.orchestrator.resolve",
                        lambda *a, **k: ResolvedModels(base=GROQ, interpretive=GROQ, can_fallback=True))
    monkeypatch.setattr("agent.orchestrator.fallback", lambda reason, **k: _gemma_models())
    seen = _calls(monkeypatch, _grounded_sentence())
    r = run(RunOptions(ticker="TEST", source=FakeSource(), pdf=False, **dirs))
    m = r.manifest
    assert r.status == "ok"
    assert m.model_fallback_used and "stopped answering" in m.model_fallback_reason
    assert "fallback model gemma:1 used" in m.status_reason
    assert {s.model for s in m.validator.sections} == {"gemma:1"}  # no report mixes two models
    assert GROQ in seen and "gemma:1" in seen


def test_no_fallback_when_it_is_not_permitted(dirs, monkeypatch):
    monkeypatch.setattr("agent.orchestrator.resolve",
                        lambda *a, **k: ResolvedModels(base=GROQ, interpretive=GROQ, can_fallback=False))
    monkeypatch.setattr("agent.orchestrator.fallback", lambda *a, **k: pytest.fail("fallback not permitted"))
    _calls(monkeypatch, _grounded_sentence())
    r = run(RunOptions(ticker="TEST", source=FakeSource(), pdf=False, **dirs))
    assert r.status == "held" and not r.manifest.model_fallback_used


def test_primary_outage_with_an_unusable_fallback_fails_the_run(dirs, monkeypatch):
    def boom(reason, **k):
        raise ModelError("fallback gemma:1 is not pulled")

    monkeypatch.setattr("agent.orchestrator.resolve",
                        lambda *a, **k: ResolvedModels(base=GROQ, interpretive=GROQ, can_fallback=True))
    monkeypatch.setattr("agent.orchestrator.fallback", boom)
    _calls(monkeypatch, _grounded_sentence())
    r = run(RunOptions(ticker="TEST", source=FakeSource(), pdf=False, **dirs))
    assert r.status == "failed" and "model unavailable" in r.manifest.status_reason
    assert (r.run_dir / "manifest.json").exists()


def test_a_grounding_failure_is_not_a_reason_to_switch_models(dirs, monkeypatch):
    monkeypatch.setattr("agent.orchestrator.resolve",
                        lambda *a, **k: ResolvedModels(base=GROQ, interpretive=GROQ, can_fallback=True))
    monkeypatch.setattr("agent.orchestrator.fallback", lambda *a, **k: pytest.fail("model answered; no switch"))
    monkeypatch.setattr(client, "generate",
                        lambda prompt, model=None: GenerationResult(text="Revenue grew 973% in FY2025.", ok=True))
    r = run(RunOptions(ticker="TEST", source=FakeSource(), pdf=False, **dirs))
    assert r.status == "held"
