"""Quality gate for background content jobs (overview >= 4 sections incl. goal+end+turn, checklist >= 6, quiz >= 5).
RULESAPP_LLM=fake; transport is a stub, no network."""
import json
from datetime import datetime, timezone

import rulesapp.jobs  # noqa: F401  (import order)
from ragrules.llm.router import Router, TransportResult, estimate_tokens
from rulesapp import models as m
from rulesapp.content import quality, service
from rulesapp.content.common import cache_key
from limits_support import limits_with_caps
from rulesapp.deps import LIMITS_SYSTEM
from test_content import P, db, run_jobs, world  # noqa: F401  (fixtures)

GPT = "openai/gpt-oss-120b"
GEM = "gemini-3.1-flash-lite"      # the alternative of gpt-oss in these tests (legacy chains below)
HEADS = ["Goal of the game", "End of the game", "Turn structure", "What to know", "Other rules"]


def ov(n):
    return json.dumps({"paragraphs": [{"heading": HEADS[i % 5], "text": "t", "document_id": P + "base", "page": 2}
                                      for i in range(n)]})


def staged(tmp_path, per_model):
    """Router whose transport answers per model from a list (last reply repeats); records (model, size)."""
    seqs = {k: list(v) for k, v in per_model.items()}
    calls = []

    def tr(provider, model, messages, mct, temp, effort, rf):
        calls.append((model, estimate_tokens(messages) + mct))
        q = seqs[model]
        return TransportResult(text=q.pop(0) if len(q) > 1 else q[0], prompt_tokens=10, completion_tokens=10)

    # gate mechanics: content role on gpt-oss and no chains (the Gemini-first chains are tested in test_model_chains.py)
    tmp_path.mkdir(parents=True, exist_ok=True)
    lp = limits_with_caps(tmp_path, roles={"content": GPT}, fallbacks={GPT: [], GEM: [], "gemini-3.5-flash-lite": []})
    r = Router(lp, tmp_path / "q", tmp_path / "q/l.jsonl", transport=tr, clock=lambda: 0.0,
               sleep=lambda s: None, mode="system")
    return r, calls


def gen(db, router, gid, kind="overview"):
    key, _ = service.resolve(db, gid, kind, [], {}, "uk")
    row = service.run_generation(db, router, gid, kind, [], "uk", key)
    return key, row


def test_incomplete_first_retries_once_on_other_model_keeps_richer(world, db, tmp_path):
    gid = world[2]
    router, calls = staged(tmp_path, {GPT: [ov(1)], GEM: [ov(5)]})
    key, row = gen(db, router, gid)
    assert [c[0] for c in calls] == [GPT, GEM]                      # exactly one retry, on the alternative model
    assert row.model == GEM and row.cache_key == key
    q = row.json["quality"]
    assert q["complete"] and q["sections"] == 5 and q["retried"] is True
    assert all(size <= (16000 if mdl.startswith("gemini") else 6000) for mdl, size in calls)                   # request cap holds on both calls


def test_gemini_first_incomplete_retries_on_the_other_gemini(world, db, tmp_path):
    gid = world[2]
    G35 = "gemini-3.5-flash-lite"
    router, calls = staged(tmp_path, {GPT: [ov(5)], GEM: [ov(1)], G35: [ov(5)]})
    router.cfg["roles"]["content"] = GEM
    _, row = gen(db, router, gid)
    assert [c[0] for c in calls] == [GEM, G35] and row.model == G35 and row.json["quality"]["complete"]
    # gpt-oss is only the last resort
    alts = quality.alternative_models(GEM)
    assert alts == [G35, GPT] and quality.alternative_models(G35) == [GEM, GPT] and quality.alternative_models(GPT)[0] == GEM


def test_complete_first_no_retry(world, db, tmp_path):
    router, calls = staged(tmp_path, {GPT: [ov(5)], GEM: [ov(5)]})
    _, row = gen(db, router, world[2])
    assert len(calls) == 1 and row.json["quality"] == {"complete": True, "sections": 5, "retried": False, "attempts": 1}


def test_retry_keeps_first_when_not_richer_tie_prefers_gpt_oss(world, db, tmp_path):
    router, calls = staged(tmp_path, {GPT: [ov(2)], GEM: [ov(2)]})
    _, row = gen(db, router, world[2])
    assert len(calls) == 2 and row.model == GPT and not row.json["quality"]["complete"]
    assert row.json["quality"]["retried"] is True and row.json["quality"]["sections"] == 2


def test_retry_skipped_when_alternative_budget_low(world, db, tmp_path):
    router, calls = staged(tmp_path, {GPT: [ov(1)], GEM: [ov(5)]})
    router.cache_dir.mkdir(parents=True, exist_ok=True)
    router._usage_path().write_text(json.dumps({GEM: {"requests": 400, "tokens": 0}, "gemini-3.5-flash-lite": {"requests": 400, "tokens": 0}}),
                                     encoding="utf-8")  # 20% left on both Gemini models
    assert router.daily_remaining_fraction(GEM) < 0.25
    _, row = gen(db, router, world[2])
    assert len(calls) == 1 and row.model == GPT
    assert row.json["quality"] == {"complete": False, "sections": 1, "retried": False, "attempts": 1}


def test_failed_retry_keeps_first(world, db, tmp_path):
    router, calls = staged(tmp_path, {GPT: [ov(1)], GEM: ["not json"]})
    _, row = gen(db, router, world[2])
    assert row.model == GPT and row.json["quality"]["sections"] == 1


def test_cache_key_unchanged_by_gate(world, db, tmp_path):
    gid = world[2]
    router, _ = staged(tmp_path, {GPT: [ov(1)], GEM: [ov(5)]})
    key, row = gen(db, router, gid)
    from rulesapp.content import overview
    assert key == cache_key(gid, "overview", [P + "base"], {}, "uk", overview.PROMPT_VERSION)


def test_assess_old_rows_and_thresholds():
    p = lambda h: {"heading": h, "text": "x", "sources": [{"document_id": "d", "page": 1}]}
    full = {"paragraphs": [p("Мета гри"), p("Кінець гри"), p("Хід гравця"), p("Що треба знати")]}
    assert quality.assess("overview", full) == (True, 4)
    assert quality.assess("overview", {"paragraphs": [p("Мета гри")]}) == (False, 1)
    assert quality.assess("overview", {"paragraphs": [p("Мета гри"), p("Кінець гри"), p("Компоненти"), p("Ще")]}) == (False, 4)
    item = {"text": "a", "document_id": "d", "page": 1, "has_source": True}
    assert quality.assess("checklist", {"items": [item] * 6})[0] and not quality.assess("checklist", {"items": [item] * 5})[0]
    qq = {"question": "q", "options": ["a", "b", "c", "d"], "correct_index": 0, "document_id": "d", "page": 1, "quote": "x"}
    assert quality.assess("quiz", {"questions": [qq] * 5})[0] and not quality.assess("quiz", {"questions": [qq] * 4})[0]


def test_lazy_regen_once_and_replace_if_better(world, db, tmp_path):
    gid = world[2]
    router, calls = staged(tmp_path, {GPT: [ov(5)], GEM: [ov(1)]})
    router.cfg["fallbacks"][GPT] = []
    router.cfg["fallbacks"][GEM] = []
    router._usage_path().parent.mkdir(parents=True, exist_ok=True)
    # first generation: both models give 1 section -> incomplete, stored
    r1, _ = staged(tmp_path / "x", {GPT: [ov(1)], GEM: [ov(1)]})
    key, row = gen(db, r1, gid)
    assert not row.json["quality"]["complete"]
    service.PROVIDERS["router"] = router
    assert service.lazy_regen_allowed(router, row)
    c = world[1]
    assert c.get(f"/api/games/{gid}/content/overview?lang=uk").status_code == 200   # served, regeneration queued
    assert c.get(f"/api/games/{gid}/content/overview?lang=uk").status_code == 200   # same active job, no 2nd job
    jobs = db.query(m.Job).filter(m.Job.game_id == gid).all()
    assert len(jobs) == 1 and jobs[0].params_json.get("replace") is True
    assert run_jobs() == 1
    db.expire_all()
    row = service.get_cached(db, key)
    assert row.json["quality"]["complete"] and row.json["quality"]["attempts"] == 2
    assert not service.lazy_regen_allowed(router, row)


def test_router_per_call_max_wait(tmp_path):
    t = [0.0]
    slept = []
    def tr(*a):
        return TransportResult(text="{}", prompt_tokens=1, completion_tokens=1)
    r = Router(LIMITS_SYSTEM, tmp_path / "w", tmp_path / "w/l.jsonl", transport=tr, clock=lambda: t[0],
               sleep=lambda s: slept.append(s), mode="system")
    r.cfg["fallbacks"][GPT] = []
    lim = r._limits(GPT)
    lim["rpm"] = 1
    msg = [{"role": "user", "content": "hi"}]
    r.complete(GPT, msg, 50, "t", use_cache=False)
    r.complete(GPT, msg, 50, "t", use_cache=False, max_wait_s=70)   # waits ~60 s for the minute window
    assert slept and 59 <= slept[-1] <= 60


# ---- truncation salvage, caps (S4 regression: Ark Nova overview with 1 section)
def _para(i, tr="перекл"):
    return {"heading": HEADS[i % 5], "text": "t", "document_id": P + "base", "page": 2, "quote": "q q q q", "quote_translation": tr}


def test_salvage_keeps_all_complete_paragraphs_of_cut_json(world, db, tmp_path):
    from rulesapp.content import overview
    from rulesapp.content.common import generate_json
    full = json.dumps({"paragraphs": [_para(i) for i in range(4)]}, ensure_ascii=False)
    cut = full[: full.rindex('{"heading"') + 40]          # 3 complete paragraphs + a cut-off 4th
    router, calls = staged(tmp_path, {GPT: [cut]})
    g = generate_json(router, "content", [{"role": "user", "content": "x"}], overview.LLMOverview, "app_overview", 2000)
    assert len(g.obj.paragraphs) == 3 and g.salvaged and len(calls) == 1      # no second call: salvage, not retry


def test_garbled_translation_is_dropped(world, db, tmp_path):
    from rulesapp.content import overview
    from rulesapp.content.common import generate_json
    router, _ = staged(tmp_path, {GPT: [json.dumps({"paragraphs": [_para(0, "�� bad")]})]})
    g = generate_json(router, "content", [{"role": "user", "content": "x"}], overview.LLMOverview, "app_overview", 2000)
    assert g.obj.paragraphs[0].quote_translation is None


def test_unparseable_still_retries_once_then_fails(world, db, tmp_path):
    import pytest
    from rulesapp.content import overview
    from rulesapp.content.common import ContentGenerationError, generate_json
    router, calls = staged(tmp_path, {GPT: ["garbage"]})
    with pytest.raises(ContentGenerationError):
        generate_json(router, "content", [{"role": "user", "content": "x"}], overview.LLMOverview, "app_overview", 2000)
    assert len(calls) == 2


def test_prompts_have_caps_and_fit_with_safety_margin(world, db):
    from rulesapp.content import checklist, overview
    from rulesapp.content.common import REQUEST_SAFETY
    assert overview.PROMPT_VERSION.endswith("v9") and checklist.PROMPT_VERSION.endswith("v10")
    for mod in (overview, checklist):
        chunks = [type("C", (), dict(id=str(i), document_id="d", pages=[i], section_path="s", text="word " * 400,
                                     tokens=500, score=None))() for i in range(1, 12)]
        msgs, shown = mod.build_messages(chunks, "uk")
        assert estimate_tokens(msgs) + mod.GUARD_COMPLETION + REQUEST_SAFETY <= 6000 and shown
        sysm = msgs[0]["content"]
        assert "never more than 12" not in sysm and "COMPLETE passage" in sysm and "uXXXX" in sysm
    assert "AT MOST 50 words" not in overview.SYSTEM_TEMPLATE


def test_salvage_skips_stray_string_element(world, db, tmp_path):
    from rulesapp.content import overview
    from rulesapp.content.common import generate_json
    ps = [_para(0), _para(1), "stray string", _para(2), _para(3)]
    router, calls = staged(tmp_path, {GPT: [json.dumps({"paragraphs": ps})]})
    g = generate_json(router, "content", [{"role": "user", "content": "x"}], overview.LLMOverview, "app_overview", 2000)
    assert len(g.obj.paragraphs) == 4 and len(calls) == 1
