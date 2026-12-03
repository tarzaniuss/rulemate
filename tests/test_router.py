import json
import pathlib

import pytest
import yaml

from ragrules.llm import RequestTooLarge, Router
from ragrules.llm.router import TransportError, TransportResult

SRC = pathlib.Path(__file__).resolve().parents[1] / "src/ragrules/llm/limits.yaml"
MSG = [{"role": "user", "content": "hello world"}]


class Clock:
    def __init__(self):
        self.t = 1000.0
        self.sleeps = []

    def now(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


def make(tmp_path, transport, limits=None):
    cfg = yaml.safe_load(SRC.read_text(encoding="utf-8"))
    if limits:
        cfg["providers"]["groq"]["models"]["openai/gpt-oss-120b"].update(limits)
    lp = tmp_path / "limits.yaml"
    lp.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    c = Clock()
    r = Router(lp, tmp_path / "cache", tmp_path / "cache/ledger.jsonl", transport=transport,
               clock=c.now, sleep=c.sleep)
    return r, c


def ledger(tmp_path):
    return [json.loads(x) for x in (tmp_path / "cache/ledger.jsonl").read_text(encoding="utf-8").splitlines()]


def ok(*a):
    return TransportResult(text="hi", prompt_tokens=10, completion_tokens=5, reasoning_tokens=2,
                           cached_tokens=1, headers={"x-ratelimit-remaining-requests": "29"})


def spent(p, m, messages, mct, *a):
    """A call that really used its whole reservation (the minute window then stays full after settling)."""
    from ragrules.llm.router import estimate_tokens
    return TransportResult(text="hi", prompt_tokens=estimate_tokens(messages), completion_tokens=mct)


def test_too_large_no_network(tmp_path):
    calls = []
    r, _ = make(tmp_path, lambda *a: calls.append(a))
    with pytest.raises(RequestTooLarge):
        r.complete("openai/gpt-oss-120b", [{"role": "user", "content": "word " * 6000}], 100, "t")
    with pytest.raises(RequestTooLarge):
        r.complete("openai/gpt-oss-120b", MSG, 6000, "t")
    assert calls == []


def test_cache_hit_skips_transport(tmp_path):
    calls = []

    def tr(*a):
        calls.append(a)
        return ok()

    r, _ = make(tmp_path, tr)
    a = r.complete("openai/gpt-oss-120b", MSG, 50, "t")
    b = r.complete("openai/gpt-oss-120b", MSG, 50, "t")
    assert len(calls) == 1 and not a.cached and b.cached and b.text == "hi"
    assert [x["from_cache"] for x in ledger(tmp_path)] == [False, True]


def test_429_retry_after_then_success(tmp_path):
    n = {"i": 0}

    def tr(*a):
        n["i"] += 1
        if n["i"] == 1:
            raise TransportError(429, "rl", {"Retry-After": "7", "x-ratelimit-remaining-tokens": "0"})
        return ok()

    r, c = make(tmp_path, tr)
    resp = r.complete("openai/gpt-oss-120b", MSG, 50, "t")
    assert resp.text == "hi" and resp.fallback_from is None
    assert 7.0 in c.sleeps
    led = ledger(tmp_path)
    assert led[0]["http_status"] == 429 and led[0]["retry-after"] == "7"
    assert led[0]["x-ratelimit-remaining-tokens"] == "0"
    assert led[1]["http_status"] == 200


def test_persistent_429_falls_back(tmp_path):
    def tr(provider, model, *a):
        if provider == "groq":
            raise TransportError(429, "rl", {"retry-after": "1"})
        return ok()

    r, _ = make(tmp_path, tr)
    resp = r.complete("openai/gpt-oss-120b", MSG, 50, "t")
    assert resp.model == "gemini-3.1-flash-lite" and resp.provider == "gemini"
    assert resp.fallback_from == "openai/gpt-oss-120b"
    assert ledger(tmp_path)[-1]["fallback_from"] == "openai/gpt-oss-120b"


def test_daily_limit_goes_straight_to_fallback(tmp_path):
    calls = []

    def tr(provider, model, *a):
        calls.append(model)
        return ok()

    r, _ = make(tmp_path, tr, {"rpd": 1})
    r.complete("openai/gpt-oss-120b", MSG, 50, "t", use_cache=False)
    resp = r.complete("openai/gpt-oss-120b", MSG, 50, "t", use_cache=False)
    assert calls == ["openai/gpt-oss-120b", "gemini-3.1-flash-lite"]
    assert resp.fallback_from == "openai/gpt-oss-120b"
    assert list((tmp_path / "cache").glob("usage_*.json"))


def test_non_retryable_error_logged_and_raised(tmp_path):
    def tr(*a):
        raise TransportError(400, "bad")

    r, _ = make(tmp_path, tr)
    with pytest.raises(TransportError):
        r.complete("openai/gpt-oss-120b", MSG, 50, "t")
    assert ledger(tmp_path)[0]["http_status"] == 400


def test_ledger_fields(tmp_path):
    r, _ = make(tmp_path, ok)
    r.complete("openai/gpt-oss-120b", MSG, 50, "extract")
    e = ledger(tmp_path)[0]
    for k in ("ts", "provider", "model", "operation", "prompt_tokens", "completion_tokens", "reasoning_tokens",
              "cached_tokens", "latency_s", "http_status", "from_cache", "fallback_from"):
        assert k in e
    assert e["operation"] == "extract" and e["reasoning_tokens"] == 2 and e["cached_tokens"] == 1
    assert e["x-ratelimit-remaining-requests"] == "29"


def test_rpm_bucket_waits(tmp_path):
    r, c = make(tmp_path, ok, {"rpm": 2})
    for i in range(3):
        r.complete("openai/gpt-oss-120b", [{"role": "user", "content": f"q{i}"}], 50, "t")
    assert len(c.sleeps) == 1 and 59 <= c.sleeps[0] <= 60


def test_tpm_bucket_waits(tmp_path):
    r, c = make(tmp_path, spent, {"tpm": 1000})
    r.complete("openai/gpt-oss-120b", [{"role": "user", "content": "a"}], 600, "t")
    assert c.sleeps == []
    r.complete("openai/gpt-oss-120b", [{"role": "user", "content": "b"}], 600, "t")
    assert len(c.sleeps) == 1 and c.sleeps[0] > 0


def test_request_too_large_429_is_not_retried(tmp_path):
    calls = []

    def tr(provider, model, *a):
        calls.append(model)
        raise TransportError(429, "RateLimitError: Request too large for model on tokens per minute (TPM)", {})

    r, _ = make(tmp_path, tr)
    with pytest.raises(TransportError):
        r.complete("openai/gpt-oss-120b", MSG, 50, "t", use_cache=False)
    assert calls == ["openai/gpt-oss-120b"]
    assert ledger(tmp_path)[-1]["http_status"] == 429


def test_finish_reason_reaches_response_and_ledger(tmp_path):
    def tr(*a):
        return TransportResult(text="x", prompt_tokens=5, completion_tokens=50, finish_reason="length")

    r, _ = make(tmp_path, tr)
    resp = r.complete("openai/gpt-oss-120b", MSG, 50, "t", use_cache=False)
    assert resp.finish_reason == "length" and ledger(tmp_path)[-1]["finish_reason"] == "length"


def make_mode(tmp_path, transport, mode):
    cfg = yaml.safe_load(SRC.read_text(encoding="utf-8"))
    lp = tmp_path / "limits.yaml"
    lp.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    c = Clock()
    r = Router(lp, tmp_path / "cache", tmp_path / "cache/ledger.jsonl", transport=transport,
               clock=c.now, sleep=c.sleep, mode=mode)
    return r, c


def test_experiment_503_retries_same_model_no_fallback(tmp_path):
    calls = []

    def tr(provider, model, *a):
        calls.append(model)
        if len(calls) <= 3:
            raise TransportError(503, "high demand")
        return ok()

    r, c = make_mode(tmp_path, tr, "experiment")
    resp = r.complete("openai/gpt-oss-120b", MSG, 50, "t")
    assert calls == ["openai/gpt-oss-120b"] * 4 and resp.fallback_from is None
    assert c.sleeps == [2.0, 4.0, 8.0]
    led = ledger(tmp_path)
    assert [e["attempt"] for e in led] == [1, 2, 3, 4] and [e["http_status"] for e in led] == [503, 503, 503, 200]
    assert all(e["mode"] == "experiment" for e in led)
    usage = json.loads(next((tmp_path / "cache").glob("usage_*.json")).read_text())
    assert usage["openai/gpt-oss-120b"]["requests"] == 1   # 503s are not counted in the daily quota


def test_experiment_six_503_raises_clear_error(tmp_path):
    from ragrules.llm.router import RetriesExhausted
    calls = []

    def tr(provider, model, *a):
        calls.append(model)
        raise TransportError(503, "high demand")

    r, c = make_mode(tmp_path, tr, "experiment")
    with pytest.raises(RetriesExhausted, match="does not substitute"):
        r.complete("openai/gpt-oss-120b", MSG, 50, "t")
    assert calls == ["openai/gpt-oss-120b"] * 6
    assert c.sleeps == [2.0, 4.0, 8.0, 16.0, 32.0]


def test_experiment_retry_after_capped_at_120(tmp_path):
    n = {"i": 0}

    def tr(*a):
        n["i"] += 1
        if n["i"] == 1:
            raise TransportError(429, "rl", {"retry-after": "500"})
        return ok()

    r, c = make_mode(tmp_path, tr, "experiment")
    r.complete("openai/gpt-oss-120b", MSG, 50, "t")
    assert c.sleeps == [120.0]


def test_experiment_allow_fallback_true_overrides(tmp_path):
    def tr(provider, model, *a):
        if provider == "groq":
            raise TransportError(503, "x")
        return ok()

    r, _ = make_mode(tmp_path, tr, "experiment")
    resp = r.complete("openai/gpt-oss-120b", MSG, 50, "t", allow_fallback=True)
    assert resp.fallback_from == "openai/gpt-oss-120b"


def test_system_mode_switches_and_logs_mode(tmp_path):
    def tr(provider, model, *a):
        if provider == "groq":
            raise TransportError(503, "x")
        return ok()

    r, _ = make_mode(tmp_path, tr, "system")
    resp = r.complete("openai/gpt-oss-120b", MSG, 50, "t")
    assert resp.provider == "gemini" and ledger(tmp_path)[-1]["mode"] == "system"


def test_experiment_too_large_429_not_retried_and_daily_limit_no_fallback(tmp_path):
    from ragrules.llm.router import DailyLimitExceeded
    calls = []

    def tr(provider, model, *a):
        calls.append(model)
        raise TransportError(429, "Request too large for model", {})

    r, c = make_mode(tmp_path, tr, "experiment")
    with pytest.raises(TransportError):
        r.complete("openai/gpt-oss-120b", MSG, 50, "t")
    assert calls == ["openai/gpt-oss-120b"] and c.sleeps == []

    (tmp_path / "b").mkdir()
    r2, _ = make_mode(tmp_path / "b", ok, "experiment")
    r2.cfg["providers"]["groq"]["models"]["openai/gpt-oss-120b"]["rpd"] = 1
    r2.complete("openai/gpt-oss-120b", MSG, 50, "t", use_cache=False)
    with pytest.raises(DailyLimitExceeded):
        r2.complete("openai/gpt-oss-120b", MSG, 50, "t", use_cache=False)


# ---- Cerebras: separate model id, cost ledger, budget stop, no fallback
def test_cerebras_distinct_from_groq_and_no_fallback(tmp_path):
    r, _ = make(tmp_path, ok)
    assert r._provider_of["gpt-oss-120b"] == "cerebras"
    assert r._provider_of["openai/gpt-oss-120b"] == "groq"
    assert "gpt-oss-120b" not in r.cfg["fallbacks"]
    assert r._limits("gpt-oss-120b")["rpm"] == 5 and r._limits("gpt-oss-120b")["tpm"] == 30000
    assert r.model_for("judge_for_gemini") == "gpt-oss-120b"


def test_cerebras_cost_and_spend_file(tmp_path):
    def tr(*a):
        return TransportResult(text="x", prompt_tokens=1_000_000, completion_tokens=200_000, reasoning_tokens=50_000)

    r, _ = make(tmp_path, tr)
    resp = r.complete("gpt-oss-120b", MSG, 50, "t")
    assert resp.provider == "cerebras"
    rec = ledger(tmp_path)[-1]
    assert rec["cost_usd"] == pytest.approx(0.35 + 0.15)     # completion already includes reasoning
    sp = json.loads((tmp_path / "cache/spend_cerebras.json").read_text())
    assert sp["usd"] == pytest.approx(0.5) and sp["requests"] == 1
    r.complete("gpt-oss-120b", MSG, 50, "t")                 # own cache: no call, no cost
    assert ledger(tmp_path)[-1]["cost_usd"] == 0.0 and ledger(tmp_path)[-1]["from_cache"]
    assert json.loads((tmp_path / "cache/spend_cerebras.json").read_text())["usd"] == pytest.approx(0.5)
    g = r.complete("openai/gpt-oss-120b", MSG, 50, "t")      # Groq: no cost field
    assert "cost_usd" not in ledger(tmp_path)[-1] and g.provider == "groq"


def test_cerebras_budget_stop(tmp_path):
    from ragrules.llm.router import BudgetExceeded

    calls = []

    def tr(*a):
        calls.append(a)
        return TransportResult(text="x", prompt_tokens=10_000_000, completion_tokens=0)   # 3.5 USD per call

    r, _ = make(tmp_path, tr)
    r.cfg["providers"]["cerebras"]["models"]["gpt-oss-120b"]["tpd"] = None   # isolate the budget rule from TPD
    r.complete("gpt-oss-120b", MSG, 50, "t", use_cache=False)       # spend 3.5 <= 4.0 -> next call allowed
    r.complete("gpt-oss-120b", MSG, 51, "t", use_cache=False)       # spend 7.0 > 4.0
    assert len(calls) == 2
    with pytest.raises(BudgetExceeded):
        r.complete("gpt-oss-120b", MSG, 52, "t", use_cache=False)
    assert len(calls) == 2                                           # API not called
    assert "budget stop" in ledger(tmp_path)[-1]["error"]
    r.complete("openai/gpt-oss-120b", MSG, 50, "t", use_cache=False)  # other provider unaffected


def _router_with_params(tmp_path, tr, gemini_mct):
    cfg = yaml.safe_load(SRC.read_text(encoding="utf-8"))
    cfg["providers"]["groq"]["models"]["openai/gpt-oss-120b"]["params"] = {
        "reasoning_effort": "medium", "max_completion_tokens": 1600}
    cfg["providers"]["gemini"]["models"]["gemini-3.1-flash-lite"]["params"] = {"max_completion_tokens": gemini_mct}
    lp = tmp_path / "limits.yaml"
    lp.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    c = Clock()
    return Router(lp, tmp_path / "cache", tmp_path / "cache/ledger.jsonl", transport=tr, clock=c.now, sleep=c.sleep)


def test_model_params_applied_per_candidate_on_fallback(tmp_path):
    calls = []

    def tr(provider, model, messages, mct, temperature, effort, rf):
        calls.append((model, mct, effort))
        if provider == "groq":
            raise TransportError(429, "rl", {"retry-after": "1"})
        return ok()

    r = _router_with_params(tmp_path, tr, 900)
    resp = r.complete("openai/gpt-oss-120b", MSG, 50, "t", use_model_params=True, use_cache=False)
    assert resp.model == "gemini-3.1-flash-lite"
    assert calls[0] == ("openai/gpt-oss-120b", 1600, "medium")
    assert calls[-1] == ("gemini-3.1-flash-lite", 900, None)       # own params, no reasoning
    calls.clear()
    r.complete("openai/gpt-oss-120b", MSG, 50, "t", reasoning_effort="low", use_cache=False)
    assert calls[0] == ("openai/gpt-oss-120b", 50, "low")          # pilot behaviour: call arguments only
    assert calls[-1] == ("gemini-3.1-flash-lite", 50, "low")


def test_model_params_size_guard_checks_each_candidate(tmp_path):
    """DECISIONS 34: the guard uses the completion and the cap of the candidate being called; a candidate that is too
    big is skipped, RequestTooLarge only if none fits."""
    calls = []
    r = _router_with_params(tmp_path, lambda *a: calls.append(a) or ok(), 5999)
    resp = r.complete("openai/gpt-oss-120b", MSG, 50, "t", use_model_params=True, use_cache=False)
    assert resp.model == "openai/gpt-oss-120b" and [c[1] for c in calls] == ["openai/gpt-oss-120b"]
    calls.clear()
    with pytest.raises(RequestTooLarge):                     # the only candidate is too big (5999 + prompt > 6000)
        r.complete("gemini-3.1-flash-lite", MSG, 50, "t", use_model_params=True, allow_fallback=False)
    assert calls == []


# ---- system-mode fall-through on long rate-limit waits, prefer_available
G = "openai/gpt-oss-120b"
BIG = [{"role": "user", "content": "word " * 3000}]


def _sys_router(tmp_path, tr, extra=None, mode="system", groq_tpm=8000, other_tpm=None):
    cfg = yaml.safe_load(SRC.read_text(encoding="utf-8"))
    cfg["max_wait_s"] = 5
    cfg["providers"]["groq"]["models"][G]["tpm"] = groq_tpm
    if other_tpm is not None:
        for name, prov in cfg["providers"].items():
            for m, lim in prov["models"].items():
                if m != G and name != "cerebras":
                    lim["tpm"] = other_tpm
    cfg.update(extra or {})
    lp = tmp_path / "limits.yaml"
    lp.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    c = Clock()
    return Router(lp, tmp_path / "cache", tmp_path / "cache/ledger.jsonl", transport=tr, clock=c.now,
                  sleep=c.sleep, mode=mode), c


def test_system_tpm_exhausted_falls_through_without_sleep(tmp_path):
    models = []

    def tr(p, m, *a):
        models.append(m)
        return spent(p, m, *a)

    r, c = _sys_router(tmp_path, tr)
    r.complete(G, BIG, 1600, "t", use_cache=False)
    resp = r.complete(G, BIG, 1600, "t", use_cache=False)
    assert models[0] == G and resp.model != G and resp.fallback_from == G
    assert c.sleeps == []


def test_system_all_exhausted_short_wait_then_error(tmp_path):
    from ragrules.llm.router import _Exhausted
    r, c = _sys_router(tmp_path, spent, other_tpm=6000)
    r.cfg["fallbacks"][G] = r.cfg["fallbacks"][G][:1]
    r.complete(G, BIG, 1600, "t", use_cache=False)
    r.complete(G, BIG, 1600, "t", use_cache=False)
    c.sleeps.clear()
    with pytest.raises(_Exhausted, match="exhausted"):
        r.complete(G, BIG, 1600, "t", use_cache=False)
    assert c.sleeps == [r.max_wait_s]


def test_experiment_and_no_fallback_still_wait(tmp_path):
    for mode, kw in (("experiment", {}), ("system", {"allow_fallback": False})):
        sub = tmp_path / mode
        sub.mkdir()
        r, c = _sys_router(sub, spent, mode=mode)
        r.complete(G, BIG, 1600, "t", use_cache=False, **kw)
        resp = r.complete(G, BIG, 1600, "t", use_cache=False, **kw)
        assert resp.model == G and any(s > r.max_wait_s for s in c.sleeps)


def test_prefer_available_picks_free_candidate(tmp_path):
    models = []

    def tr(p, m, *a):
        models.append(m)
        return spent(p, m, *a)

    extra = {"prefer_available": True, "prefer_available_roles": ["content"], "roles": {"content": G}}
    r, _ = _sys_router(tmp_path, tr, extra, groq_tpm=3000)   # one BIG call uses > 70% of it
    r.complete(G, BIG, 100, "t", use_cache=False)
    r.complete(G, MSG, 50, "t", use_cache=False)
    assert models[0] == G and models[1] != G
    sub = tmp_path / "off"
    sub.mkdir()
    models.clear()
    r2, _ = _sys_router(sub, tr, groq_tpm=100000)
    r2.complete(G, BIG, 100, "t", use_cache=False)
    r2.complete(G, MSG, 50, "t", use_cache=False)
    assert models == [G, G]


IMG = [{"role": "user", "content": [{"type": "text", "text": "what is in the picture?"},
                                    {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "A" * 400000}}]}]


def test_estimate_tokens_image_part_is_flat():
    from ragrules.llm.router import IMAGE_TOKENS, estimate_tokens
    n = estimate_tokens(IMG)
    assert IMAGE_TOKENS <= n < IMAGE_TOKENS + 100          # base64 is not tokenised as text
    assert estimate_tokens(MSG) < 30                       # text calls unchanged


def test_image_message_skips_text_only_models(tmp_path):
    from ragrules.llm.router import has_image
    assert has_image(IMG) and not has_image(MSG)
    seen = []

    def tr(provider, model, *a):
        seen.append(model)
        return ok()
    r, _ = make(tmp_path, tr)
    r.cfg["fallbacks"] = {"openai/gpt-oss-120b": ["openai/gpt-oss-20b"]}
    with pytest.raises(Exception):                         # no vision-capable candidate at all
        r.complete("openai/gpt-oss-120b", IMG, 100, "t", allow_fallback=True)
    assert seen == []
    r.cfg["providers"]["groq"]["models"]["openai/gpt-oss-120b"]["vision"] = True
    r.complete("openai/gpt-oss-120b", IMG, 100, "t", allow_fallback=True)
    assert seen == ["openai/gpt-oss-120b"]


# ---- timeouts and the per-operation deadline (system: no step of /ask may hang for litellm's default 600 s)
def test_hanging_call_times_out_and_falls_to_next_candidate(tmp_path):
    import time as _t
    models = []

    def tr(p, m, *a):
        models.append(m)
        if m == G:
            _t.sleep(2)              # overloaded provider: no answer
        return ok()

    r, c = _sys_router(tmp_path, tr, {"request_timeout_s": 0.2})
    t0 = _t.monotonic()
    resp = r.complete(G, MSG, 50, "t", use_cache=False)
    assert _t.monotonic() - t0 < 1.5
    assert models[0] == G and resp.model != G and resp.fallback_from == G
    assert any(x.get("http_status") == 408 and x["model"] == G for x in ledger(tmp_path))


def test_timeout_per_operation_and_per_call(tmp_path):
    r, _ = _sys_router(tmp_path, lambda *a: ok(), {"request_timeout_s": 60,
                                                    "request_timeout_ops": {"app_planner": 12}})
    assert r.timeout_for("app_planner") == 12 and r.timeout_for("app_answer") == 60
    seen = []
    orig = r._call
    r._call = lambda *a: seen.append(a[-1]) or orig(*a)
    r.complete(G, MSG, 50, "app_planner", use_cache=False)
    r.complete(G, MSG, 50, "app_answer", use_cache=False, timeout_s=5)
    assert seen == [12, 5]


def test_no_timeout_configured_keeps_pilot_behaviour(tmp_path):
    r, _ = make(tmp_path, ok)
    assert r.request_timeout_s is None and r.timeout_for("anything") is None


def test_deadline_stops_the_chain(tmp_path):
    from ragrules.llm.router import DeadlineExceeded, TransportError
    models = []
    holder = {}

    def tr(p, m, *a):
        models.append(m)
        holder["c"].t += 6           # each failing call takes 6 s
        raise TransportError(503, "overloaded")

    r, c = _sys_router(tmp_path, tr, {"deadline_ops": {"app_planner": 15}})
    holder["c"] = c
    with pytest.raises(DeadlineExceeded):
        r.complete(G, MSG, 50, "app_planner", use_cache=False)
    assert c.t - 1000.0 < 15 + 6 + 1          # never starts a call after the budget ran out
    assert len(models) < 2 * len(r.cfg["fallbacks"][G]) + 2


def test_window_counts_real_tokens_not_reservation(tmp_path):
    r, c = make(tmp_path, ok, {"tpm": 1000})        # each call reserves ~600, really uses 15 (Groq counts real use)
    for i in range(5):
        r.complete(G, [{"role": "user", "content": f"q{i}"}], 600, "t", use_cache=False)
    assert c.sleeps == []


def test_system_limits_yaml_has_timeouts():
    from pathlib import Path as _P
    import ragrules
    root = _P(ragrules.__file__).resolve().parents[2]
    r = Router(root / "app/backend/rulesapp/limits_system.yaml", mode="system")
    assert r.timeout_for("app_planner") <= 15 and r.deadline_ops["app_planner"] <= 15
    assert r.timeout_for("app_answer") >= 30
