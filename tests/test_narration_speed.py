"""Narration speed-ups: Groq token-budget pacing, usage tracking, the grouped concept-box
call, compact/trimmed facts and the parallel schedule. No network, no LLM."""
import json
import threading
import time

import pytest

from agent.analysis.record import build_record
from agent.config import settings
from agent.llm import client, narrate
from agent.llm.client import GenerationResult, NO_OUTPUT, _GroqPacer
from tests.fixtures import snapshot

SAFE = "- Idea: Revenue is the money customers pay before any costs.\n- Margin: What is left after direct costs.\n- Cash: Profit is not the same as cash."


@pytest.fixture(scope="module")
def record():
    return build_record(snapshot())


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


# ---------------------------------------------------------------- pacer

def test_pacer_lets_calls_through_until_the_limit_is_known():
    assert _GroqPacer(Clock()).reserve(5000, max_wait=60) == 0.0


def test_pacer_waits_for_the_budget_and_queues_callers_in_order():
    clock = Clock()
    pacer = _GroqPacer(clock)
    pacer.update({"x-ratelimit-limit-tokens": "6000", "x-ratelimit-remaining-tokens": "500"})  # refills 100/s
    assert pacer.reserve(1000, max_wait=60) == pytest.approx(5.0)   # 500 short
    assert pacer.reserve(1000, max_wait=60) == pytest.approx(15.0)  # queued behind the first
    clock.t += 30  # 3,000 tokens refilled; the 1,500 debt is paid off
    assert pacer.reserve(1000, max_wait=60) == pytest.approx(0.0)


def test_pacer_refuses_a_wait_longer_than_allowed_without_booking_it():
    pacer = _GroqPacer(Clock())
    pacer.update({"x-ratelimit-limit-tokens": "600", "x-ratelimit-remaining-tokens": "0"})  # 10/s
    assert pacer.reserve(600, max_wait=30) is None
    assert pacer.tokens == 0  # nothing booked


def test_pacer_back_off_holds_every_caller():
    clock = Clock()
    pacer = _GroqPacer(clock)
    pacer.update({"x-ratelimit-limit-tokens": "6000", "x-ratelimit-remaining-tokens": "6000"})
    pacer.back_off(8)
    assert pacer.reserve(10, max_wait=60) == pytest.approx(8)
    clock.t += 8
    assert pacer.reserve(10, max_wait=60) == 0


class FakeResponse:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self._body, self.headers, self.text = status, body or {}, headers or {}, ""

    def json(self):
        return self._body


def _body(text="- A: b", **usage):
    return {"choices": [{"message": {"content": text}}], "usage": usage}


@pytest.fixture
def keyed(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "test-key")


def test_groq_call_paces_itself_from_rate_limit_headers(keyed, monkeypatch):
    clock = Clock()
    client._PACERS["m"] = _GroqPacer(clock)
    headers = {"x-ratelimit-limit-tokens": "6000", "x-ratelimit-remaining-tokens": "0"}
    monkeypatch.setattr(client.requests, "post", lambda *a, **k: FakeResponse(body=_body(), headers=headers))
    slept = []
    monkeypatch.setattr(client.time, "sleep", slept.append)
    assert client.generate("x" * 320, "groq:m").ok   # limit unknown: no wait
    r = client.generate("x" * 320, "groq:m")          # budget empty: wait for this call's estimate
    expected = client.estimate_tokens("x" * 320 + "\n\n" + client.FACT_DISCIPLINE) / 100.0
    assert slept == [pytest.approx(expected, rel=0.01)]
    assert r.rate_limit_wait_s == pytest.approx(expected, abs=0.01)


def test_groq_usage_is_recorded(keyed, monkeypatch):
    body = _body(prompt_tokens=1200, completion_tokens=90, completion_time=0.2,
                 completion_tokens_details={"reasoning_tokens": 0})
    monkeypatch.setattr(client.requests, "post", lambda *a, **k: FakeResponse(body=body))
    r = client.generate("hi", "groq:m")
    assert (r.prompt_tokens, r.eval_count, r.reasoning_tokens) == (1200, 90, 0)


def test_hidden_reasoning_is_counted_so_it_shows_up(keyed, monkeypatch):
    body = _body(prompt_tokens=10, completion_tokens=900, completion_tokens_details={"reasoning_tokens": 800})
    monkeypatch.setattr(client.requests, "post", lambda *a, **k: FakeResponse(body=body))
    assert client.generate("hi", "groq:m").reasoning_tokens == 800


def test_qwen_requests_reasoning_off(keyed, monkeypatch):
    sent = {}
    monkeypatch.setattr(client.requests, "post", lambda url, **k: sent.update(k["json"]) or FakeResponse(body=_body()))
    client.generate("hi", "groq:qwen/qwen3.8-27b")
    assert sent["reasoning_effort"] == "none"


def test_checked_result_sums_usage_over_both_attempts(monkeypatch):
    replies = [GenerationResult("- A: a price target of nothing", True, prompt_tokens=100, eval_count=10),
               GenerationResult(SAFE, True, prompt_tokens=150, eval_count=12, rate_limit_wait_s=3.0)]
    monkeypatch.setattr(client, "generate", lambda prompt, model=None: replies.pop(0))
    r = client.generate_checked("p", {})
    assert r.passed and r.attempts == 2
    assert (r.prompt_tokens, r.completion_tokens, r.rate_limit_wait_s) == (250, 22, 3.0)


# ---------------------------------------------------------------- grouped concept boxes

def _group_answer(sections, body=SAFE):
    return "\n\n".join(f"[[{s}]]\n{body}" for s in sections)


def test_split_group_tolerates_decoration_and_ignores_strays():
    text = "Here you go.\n**[[learn_business]]**\n- A: x\n\n[[ learn_moat ]]\n- B: y\n[[learn_moat]]\n- C: dup\n[[other]]\n- D: z\n[[learn_financials]]\n"
    out = narrate.split_group(text, narrate.CONCEPTS)
    assert out == {"learn_business": "- A: x", "learn_moat": "- B: y"}  # first copy wins; empty one dropped


def test_group_prompt_contains_every_task_once(record):
    specs = narrate.concept_specs(record)
    prompt = narrate.group_prompt(record, specs)
    for name, single, _ in specs:
        assert prompt.count(f"Answer under the marker [[{name}]]") == 1
        assert single.strip() in prompt


def test_concepts_are_written_in_one_call(record, monkeypatch):
    calls = []

    def fake(prompt, model=None):
        calls.append(prompt)
        return GenerationResult(_group_answer(narrate.CONCEPTS), True, prompt_tokens=3000, eval_count=600)
    monkeypatch.setattr(client, "generate", fake)
    out = narrate.narrate_concepts(record, "m")
    assert len(calls) == 1
    assert list(out) == list(narrate.CONCEPTS)
    assert all(r.passed and r.attempts == 1 and r.call_group == "concepts" for r in out.values())
    assert sum(r.prompt_tokens for r in out.values()) == 3000  # counted once, not six times


def test_a_failing_box_gets_its_own_single_reprompt(record, monkeypatch):
    specs = {name: prompt for name, prompt, _ in narrate.concept_specs(record)}
    bad = narrate.CONCEPTS[2]
    calls = []

    def fake(prompt, model=None):
        calls.append(prompt)
        if "=== Task 1 of 6" in prompt:
            text = "\n\n".join(f"[[{s}]]\n" + ("- Call: our price target is high." if s == bad else SAFE)
                               for s in narrate.CONCEPTS)
            return GenerationResult(text, True)
        return GenerationResult(SAFE, True)
    monkeypatch.setattr(client, "generate", fake)
    out = narrate.narrate_concepts(record, "m")
    assert len(calls) == 2
    assert calls[1].startswith("Your previous answer failed") and calls[1].endswith(specs[bad])
    assert out[bad].passed and out[bad].attempts == 2 and out[bad].first_violations


def test_a_box_missing_from_the_answer_is_written_alone(record, monkeypatch):
    specs = {name: prompt for name, prompt, _ in narrate.concept_specs(record)}
    missing = narrate.CONCEPTS[-1]
    calls = []

    def fake(prompt, model=None):
        calls.append(prompt)
        if "=== Task 1 of 6" in prompt:
            return GenerationResult(_group_answer(narrate.CONCEPTS[:-1]), True)
        return GenerationResult(SAFE, True)
    monkeypatch.setattr(client, "generate", fake)
    out = narrate.narrate_concepts(record, "m")
    assert calls[1:] == [specs[missing]]
    assert all(r.passed for r in out.values())


def test_no_output_fails_all_boxes_after_one_call(record, monkeypatch):
    calls = []
    monkeypatch.setattr(client, "generate", lambda p, model=None: calls.append(p) or GenerationResult("", False))
    out = narrate.narrate_concepts(record, "m")
    assert len(calls) == 1
    assert all(NO_OUTPUT in r.violations for r in out.values())
    assert all(client.transport_failed(r) for r in out.values())  # so the orchestrator can fall back


# ---------------------------------------------------------------- facts size

def test_facts_json_is_compact():
    assert narrate._facts_json({"a": [1, 2], "b": {"c": None}}) == '{"a":[1,2],"b":{"c":null}}'


def test_concept_boxes_get_examples_not_tables(record):
    for name, _, facts in narrate.concept_specs(record):
        tables = [k for k in facts if k.endswith("_by_year") and k != "operating_margin_pct_by_year"]
        assert not tables, (name, tables)
    assert len(json.dumps(narrate.learn_financials_facts(record))) < len(json.dumps(narrate.financials_facts(record))) / 2


def test_trimmed_concept_facts_keep_the_teaching_example(record):
    fin = narrate.learn_financials_facts(record)
    assert fin["fcf_conversion_pct_latest"] == record.metrics["fcf_conversion_pct"][-1]
    biz = narrate.learn_business_facts(record)
    assert biz["gross_margin_pct_latest"] == record.metrics["gross_margin_pct"][-1]


# ---------------------------------------------------------------- schedule

def _stub_all(monkeypatch, delay=0.0):
    state = {"calls": 0, "in_flight": 0, "peak": 0, "verdict_prompt": None}
    lock = threading.Lock()

    def fake(prompt, model=None):
        with lock:
            state["calls"] += 1
            state["in_flight"] += 1
            state["peak"] = max(state["peak"], state["in_flight"])
        time.sleep(delay)
        with lock:
            state["in_flight"] -= 1
        if "=== Task 1 of 6" in prompt:
            return GenerationResult(_group_answer(narrate.CONCEPTS), True)
        if "{business_narrative}" not in prompt and "verdict" in prompt.lower() and "- Idea:" in prompt:
            state["verdict_prompt"] = prompt
        return GenerationResult(SAFE, True)
    monkeypatch.setattr(client, "generate", fake)
    return state


def test_narrate_all_returns_every_section_in_order_with_fewer_calls(record, monkeypatch):
    state = _stub_all(monkeypatch)
    out = narrate.narrate_all(record, "base", "big", concurrency=4)
    assert list(out) == list(narrate.SECTIONS)
    assert all(r.passed for _, r in out.values())
    assert state["calls"] == 11  # 1 grouped concepts + 8 analysis + glossary + verdict (was 16)
    assert out["learn_moat"][0] == "base" and out["moat"][0] == "big" and out["verdict"][0] == "big"


def test_sections_run_in_parallel_and_verdict_sees_every_analysis_section(record, monkeypatch):
    state = _stub_all(monkeypatch, delay=0.05)
    out = narrate.narrate_all(record, "m", "m", concurrency=4)
    assert state["peak"] == 4
    assert out["verdict"][1].passed
    assert state["verdict_prompt"] is not None
    assert "Narration withheld" not in state["verdict_prompt"]


def test_parallel_and_sequential_give_identical_narration(record, monkeypatch):
    _stub_all(monkeypatch)
    seq = narrate.narrate_all(record, "m", "m", concurrency=1, group_concepts=False)
    par = narrate.narrate_all(record, "m", "m", concurrency=6, group_concepts=True)
    assert {k: r.text for k, (_, r) in seq.items()} == {k: r.text for k, (_, r) in par.items()}


def test_ungrouped_mode_makes_one_call_per_section(record, monkeypatch):
    state = _stub_all(monkeypatch)
    narrate.narrate_all(record, "m", "m", concurrency=2, group_concepts=False)
    assert state["calls"] == 16


# ---------------------------------------------------------------- regressions from the first live run

def test_a_long_wait_in_our_own_queue_is_not_treated_as_a_daily_quota(keyed, monkeypatch):
    clock = Clock()
    client._PACERS["m"] = _GroqPacer(clock)
    client._PACERS["m"].update({"x-ratelimit-limit-tokens": "6000", "x-ratelimit-remaining-tokens": "0"})
    for _ in range(3):  # earlier callers already queued: 3 minutes of budget ahead
        client._PACERS["m"].reserve(6000, max_wait=1e9)
    monkeypatch.setattr(client.requests, "post", lambda *a, **k: FakeResponse(body=_body()))
    monkeypatch.setattr(client.time, "sleep", lambda s: None)
    r = client.generate("hi", "groq:m")
    assert r.ok and r.rate_limit_wait_s > settings.groq_max_rate_wait_s


def test_parallel_start_sends_one_probe_before_the_limit_is_known():
    pacer = _GroqPacer(Clock())
    assert pacer.reserve(100, 60) == 0.0  # the probe
    second = {}
    t = threading.Thread(target=lambda: second.update(delay=pacer.reserve(100, 60)))
    t.start()
    t.join(0.2)
    assert t.is_alive()  # held until the probe's response arrives
    pacer.update({"x-ratelimit-limit-tokens": "6000", "x-ratelimit-remaining-tokens": "5000"})
    t.join(2)
    assert second["delay"] == 0.0 and pacer.tokens == pytest.approx(4900)


def test_a_response_without_limit_headers_still_releases_waiters():
    pacer = _GroqPacer(Clock())
    pacer.reserve(100, 60)
    pacer.update({})  # e.g. an error page
    assert pacer.reserve(100, 60) == 0.0  # no hang


def test_token_estimate_calibrates_from_real_counts():
    pacer = _GroqPacer(Clock())
    for _ in range(20):
        pacer.update({}, prompt_chars=5000, prompt_tokens=2000)  # 2.5 chars/token
    assert pacer.chars_per_token == pytest.approx(2.5, abs=0.01)
    assert pacer.estimate("x" * 2500) == pytest.approx(1000 + pacer.answer_allowance, abs=1)


def test_a_server_sync_keeps_bookings_of_callers_still_waiting():
    pacer = _GroqPacer(Clock())
    pacer.update({"x-ratelimit-limit-tokens": "6000", "x-ratelimit-remaining-tokens": "6000"})
    assert pacer.reserve(5000, 600) == 0.0   # booked, not yet sent
    pacer.update({"x-ratelimit-limit-tokens": "6000", "x-ratelimit-remaining-tokens": "6000"})  # another reply
    assert pacer.reserve(5000, 600) > 0      # must queue behind the first booking
    pacer.sent(5000)
    pacer.sent(5000)
    assert pacer.pending == 0


def test_answer_allowance_is_learned_from_a_429():
    pacer = _GroqPacer(Clock())
    for _ in range(10):
        pacer.observe_requested(prompt_chars=3000, requested=2072)  # 1,000 prompt + 1,072 booked
    assert pacer.answer_allowance == pytest.approx(1072, abs=2)


def test_progress_reports_every_section_once_ending_at_the_total(record, monkeypatch):
    _stub_all(monkeypatch, delay=0.01)
    seen = []
    lock = threading.Lock()

    def on_section(done, total):
        with lock:
            seen.append((done, total))
    narrate.narrate_all(record, "m", "m", concurrency=4, on_section=on_section)
    assert seen[-1] == (16, 16)
    assert sorted(d for d, _ in seen) == [d for d, _ in seen] or max(d for d, _ in seen) == 16
    assert all(t == 16 for _, t in seen)


def test_a_broken_progress_callback_never_breaks_narration(record, monkeypatch):
    _stub_all(monkeypatch)
    out = narrate.narrate_all(record, "m", "m", on_section=lambda d, t: 1 / 0)
    assert all(r.passed for _, r in out.values())
