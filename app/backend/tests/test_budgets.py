"""Per-model request caps (DECISIONS 34): router guard per candidate, budgets computed from caps."""
import json

import pytest

from limits_support import limits_with_caps
from ragrules.llm import router as R
from ragrules.llm.router import RequestTooLarge, Router, SmallerRequestNeeded, TransportError, TransportResult
from rulesapp import budget
from rulesapp.deps import LIMITS_SYSTEM

SMALL = [{"role": "user", "content": "hi"}]
BIG9 = [{"role": "user", "content": "word " * 9000}]        # ~9000 tokens: only a 16000-cap model accepts it
G, GQ = "gemini-3.5-flash-lite", "openai/gpt-oss-120b"


def mk(tmp_path, tr, mode="system", **kw):
    return Router(limits_with_caps(tmp_path, **kw), tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr,
                  clock=lambda: 0.0, sleep=lambda s: None, mode=mode)


def ok(*a):
    return TransportResult(text="{}", prompt_tokens=10, completion_tokens=2)


def test_yaml_caps():
    r = Router(LIMITS_SYSTEM, "x", "x/l", transport=ok, mode="system")
    assert [r.request_cap(m) for m in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")] == [16000, 16000]
    assert [r.request_cap(m) for m in ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen3:8b")] == [6000] * 3
    assert r.max_request_tokens == 6000
    e = Router(LIMITS_SYSTEM, "x", "x/l", transport=ok, mode="experiment")
    assert e.request_cap(G) == 6000                                   # experiments: always the global cap


def test_big_request_goes_to_big_model(tmp_path):
    seen = []
    r = mk(tmp_path, lambda p, m, *a: seen.append(m) or ok())
    resp = r.complete(G, BIG9, 1000, "t", use_cache=False)
    assert resp.model == G and seen == [G]


def test_smaller_candidate_is_skipped_not_failed(tmp_path):
    seen = []

    def tr(p, m, *a):
        seen.append(m)
        if p == "gemini":
            raise TransportError(429, "rl", {"retry-after": "1"})
        return ok()

    r = mk(tmp_path, tr, fallbacks={G: [GQ, "qwen3:8b"]})       # one big model, smaller fallbacks
    with pytest.raises(SmallerRequestNeeded) as ei:                     # gemini fails, both fallbacks are too small
        r.complete(G, BIG9, 1000, "t", use_cache=False)
    assert seen and set(seen) == {G} and ei.value.cap == 6000 and ei.value.tried == [G]
    seen.clear()                                                        # rebuilt (small) request, primary excluded
    resp = r.complete(G, SMALL, 1000, "t", use_cache=False, exclude=[G])
    assert resp.model == GQ and resp.fallback_from == G and seen == [GQ]


def test_all_candidates_too_small_raises_request_too_large(tmp_path):
    r = mk(tmp_path, ok, all_caps=6000)
    with pytest.raises(RequestTooLarge):
        r.complete(G, BIG9, 1000, "t", use_cache=False)


def test_completion_counts_per_candidate(tmp_path):
    r = mk(tmp_path, ok, all_caps=6000)
    msg = [{"role": "user", "content": "word " * 5000}]
    n = R.estimate_tokens(msg)
    r.complete(G, msg, 6000 - n - 10, "t", use_cache=False, allow_fallback=False)
    with pytest.raises(RequestTooLarge):
        r.complete(G, msg, 6000 - n + 10, "t", use_cache=False, allow_fallback=False)


def test_experiment_mode_keeps_global_cap(tmp_path):
    e = mk(tmp_path, ok, mode="experiment")             # yaml says 16000 for gemini, experiments ignore it
    with pytest.raises(RequestTooLarge):
        e.complete(G, BIG9, 1000, "t", use_cache=False)


def test_max_completion_max_only_when_caller_asks_more(tmp_path):
    seen = []
    r = mk(tmp_path, lambda p, m, msgs, mct, *a: seen.append((m, mct)) or ok())
    for ask in (500, 1600, 3000, 5000):
        r.complete(G, SMALL, ask, f"t{ask}", use_cache=False, use_model_params=True)
    assert [s[1] for s in seen] == [1200, 1600, 3000, 4000]
    seen.clear()
    r.complete(GQ, SMALL, 3000, "t", use_cache=False, use_model_params=True)
    assert seen == [(GQ, 1600)]                                         # no *_max for gpt-oss


def test_budgets_scale_with_cap():
    assert budget.plain_context(6000) == 2500 and budget.section_context(6000) == 3800
    assert budget.answer_completion(6000) == 1600 and budget.n_candidates(6000) == 30
    assert budget.content_context(6000, 2600) == 3500
    assert budget.answer_completion(16000) == 4000 and budget.n_candidates(16000) == 40
    assert budget.plain_context(16000) == 9000 and budget.section_context(16000) == 8000
    assert budget.content_context(16000, 3500) == 7000
    for cap in (6000, 8000, 12000, 16000, 32000):                      # fragments + completion + prompt fit the cap
        assert budget.plain_context(cap) + budget.answer_completion(cap) + 1700 <= cap


def test_model_cap_from_router_and_fallback(tmp_path):
    r = mk(tmp_path, ok)
    assert budget.model_cap(r) == 16000 and budget.model_cap(r, GQ) == 6000
    assert budget.model_cap(object()) == 6000                           # a router without caps
    assert budget.model_cap(mk(tmp_path, ok, all_caps=6000)) == 6000


def test_context_budget_depends_on_cap():
    from rulesapp.qa import generation as g
    small = g.context_budget("How to set up?", "en", cap=6000)
    big = g.context_budget("How to set up?", "en", cap=16000)
    assert big - small == (16000 - 6000) - (4000 - 1600)
    assert 1500 < small < 9000


def test_content_build_messages_use_cap_and_completion():
    from rulesapp.content import overview
    from rulesapp.qa.retrieval import RetrievedChunk
    ch = [RetrievedChunk(f"c{i}", "d", [i + 1], None, ("w%d " % i) * 700, 1.0, 700) for i in range(12)]
    m6, u6 = overview.build_messages(ch, "en", cap=6000, completion=2600)
    m16, u16 = overview.build_messages(ch, "en", cap=16000, completion=3500)
    assert len(u6) < len(u16) <= 12
    assert R.estimate_tokens(m6) + 2600 <= 6000 and R.estimate_tokens(m16) + 3500 <= 16000


def test_generate_capped_rebuilds_for_smaller_cap(tmp_path):
    from pydantic import BaseModel

    from rulesapp.content import common

    class Obj(BaseModel):
        items: list[str]

    sizes = []

    def tr(p, m, msgs, mct, *a):
        sizes.append((m, R.estimate_tokens(msgs) + mct))
        if p == "gemini":
            raise TransportError(429, "rl", {"retry-after": "1"})
        return TransportResult(text=json.dumps({"items": ["a"]}), prompt_tokens=10, completion_tokens=2)

    r = mk(tmp_path, tr, fallbacks={G: [GQ, "qwen3:8b"]})
    built = []

    def build(cap):
        built.append(cap)
        return [{"role": "user", "content": "word " * (9000 if cap > 6000 else 3000)}], f"used{cap}", 1000

    g, used, msgs, st = common.generate_capped(r, "content", G, build, Obj, "t")
    assert built == [16000, 6000] and used == "used6000" and g.model == GQ and g.fallback_used
    assert st.cap == 6000 and st.exclude == [G]
    assert sizes[0][0] == G and sizes[0][1] > 6000 and sizes[-1][0] == GQ and sizes[-1][1] <= 6000
