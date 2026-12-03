"""Offline quality regeneration (scripts/system_card_quality_regen.py): patient 503 retry/backoff, fallback, quota and
call-cap signals, and the keep-previous rule. RULESAPP_LLM=fake; transport is a stub, no network."""
import importlib.util
import json
from pathlib import Path

import pytest
import yaml

import rulesapp.jobs  # noqa: F401  (import order)
from ragrules.llm.router import Router, TransportError, TransportResult
from rulesapp.content import service
from limits_support import limits_with_caps
from test_content import P, db, world  # noqa: F401  (fixtures)
from test_content_quality import GEM, GPT, ov

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "system_card_quality_regen.py"
spec = importlib.util.spec_from_file_location("card_quality_regen", SCRIPT)
qr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qr)
G35 = "gemini-3.5-flash-lite"
MSG = [{"role": "user", "content": "x"}]


def err(status, msg="boom"):
    return TransportError(status, msg)


def staged(tmp_path, per_model):
    """per_model: model -> list of replies (str = JSON text, Exception = raised); the last one repeats."""
    seqs = {k: list(v) for k, v in per_model.items()}
    calls = []

    def tr(provider, model, messages, mct, temp, effort, rf):
        calls.append(model)
        q = seqs[model]
        x = q.pop(0) if len(q) > 1 else q[0]
        if isinstance(x, Exception):
            raise x
        return TransportResult(text=x, prompt_tokens=10, completion_tokens=10)

    tmp_path.mkdir(parents=True, exist_ok=True)
    lp = limits_with_caps(tmp_path, roles={"content": GPT}, fallbacks={GPT: [], GEM: [], G35: []})
    cfg = yaml.safe_load(lp.read_text(encoding="utf-8"))
    cfg["max_retries"] = 0           # as in the script: the wrapper retries
    lp.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    r = Router(lp, tmp_path / "q", tmp_path / "q/l.jsonl", transport=tr, clock=lambda: 0.0, sleep=lambda s: None,
               mode="system")
    return r, calls


def make(tmp_path, per_model, **kw):
    r, calls = staged(tmp_path, per_model)
    sleeps: list = []
    pr = qr.PatientRouter(r, GEM, sleep=sleeps.append, **kw)
    return pr, calls, sleeps


def test_classify():
    from ragrules.llm.router import RetriesExhausted, _Exhausted
    e503 = RetriesExhausted("m: HTTP 503 on all 1 attempts")
    e503.__cause__ = err(503, "high demand")
    e429 = _Exhausted("x")
    e429.__cause__ = err(429, "RESOURCE_EXHAUSTED")
    big = err(429, "Request too large")
    assert qr.classify(e503) == "503" and qr.classify(e429) == "quota" and qr.classify(big) == "other"
    assert qr.classify(err(400, "bad")) == "other" and qr.classify(RuntimeError("retries exhausted")) == "503"


def test_patient_backoff_doubles_and_succeeds(tmp_path):
    ok = ov(5)
    pr, calls, sleeps = make(tmp_path, {GEM: [err(503)] * 3 + [ok]}, fallback_after=8)
    r = pr.complete(GEM, MSG, 100, "op")
    assert r.text == ok and calls == [GEM] * 4
    assert sleeps == [15, 30, 60] and pr.calls == 4 and pr.card["n503"] == 3 and pr.card["ok"] == 1


def test_backoff_capped_at_five_minutes(tmp_path):
    pr, calls, sleeps = make(tmp_path, {GEM: [err(503)] * 7 + [ov(5)]}, fallback_after=8)
    pr.complete(GEM, MSG, 100, "op")
    assert sleeps == [15, 30, 60, 120, 240, 300, 300] and max(sleeps) <= 300


def test_fallback_after_n_failures_raises_preferred_unavailable(tmp_path):
    pr, calls, sleeps = make(tmp_path, {GEM: [err(503)]}, fallback_after=3)
    with pytest.raises(qr.PreferredUnavailable):
        pr.complete(GEM, MSG, 100, "op")
    assert calls == [GEM] * 3 and sleeps == [15, 30]


def test_not_patient_does_not_retry(tmp_path):
    pr, calls, _ = make(tmp_path, {GEM: [err(503)]}, patient=False)
    with pytest.raises(Exception) as ei:
        pr.complete(GEM, MSG, 100, "op")
    assert not isinstance(ei.value, qr.PreferredUnavailable) and len(calls) == 1


def test_quota_on_preferred_stops_run_but_not_on_other_model(tmp_path):
    pr, calls, _ = make(tmp_path, {GEM: [err(429, "RESOURCE_EXHAUSTED quota")], GPT: [err(429, "RESOURCE_EXHAUSTED")]})
    with pytest.raises(qr.QuotaStop):
        pr.complete(GEM, MSG, 100, "op")
    with pytest.raises(Exception) as ei:
        pr.complete(GPT, MSG, 100, "op")
    assert not isinstance(ei.value, qr.QuotaStop)


def test_call_cap_is_hard_and_cache_hits_are_free(tmp_path):
    pr, calls, _ = make(tmp_path, {GEM: [ov(5)]}, max_calls=2)
    pr.complete(GEM, MSG, 100, "op")                    # real call 1 (cached by the router)
    pr.complete(GEM, MSG, 100, "op")                    # cache hit: not counted
    assert pr.calls == 1 and len(calls) == 1
    pr.complete(GEM, MSG + [{"role": "user", "content": "y"}], 100, "op")
    assert pr.calls == 2
    with pytest.raises(qr.CapReached):
        pr.complete(GEM, MSG + [{"role": "user", "content": "z"}], 100, "op")
    assert len(calls) == 2                              # nothing was sent after the cap


def test_progress_resume_skips_done_rows(tmp_path):
    p = tmp_path / "progress.json"
    prog = qr.load_progress(p)
    prog["rows"]["game:overview"] = {"status": "replaced", "preferred_model": GEM, "prompt_version": "app-overview-v8"}
    prog["rows"]["game:checklist"] = {"status": "failed", "preferred_model": GEM, "prompt_version": "app-checklist-v9"}
    qr.save_progress(p, prog)
    prog = qr.load_progress(p)
    assert qr.is_done(prog, "game:overview", GEM, "app-overview-v8")
    assert not qr.is_done(prog, "game:overview", "other-model", "app-overview-v8")     # other model: redo
    assert not qr.is_done(prog, "game:overview", GEM, "app-overview-v9")               # other prompt version: redo
    assert not qr.is_done(prog, "game:checklist", GEM, "app-checklist-v9")              # failed rows are retried


def _store(db, gid, router):
    key, _ = service.resolve(db, gid, "overview", [], {}, "uk")
    return key, service.run_generation(db, router, gid, "overview", [], "uk", key)


def test_keep_previous_complete_row_unless_preferred_is_complete_and_at_least_as_rich(world, db, tmp_path):
    gid = world[2]
    r0, _ = staged(tmp_path / "a", {GPT: [ov(5)]})
    key, row = _store(db, gid, r0)
    assert row.model == GPT and row.json["quality"]["complete"]
    # preferred model gives an INCOMPLETE card (2 sections), the gate retries on the other models (also bad): kept
    pr, calls, _ = make(tmp_path / "b", {GEM: [ov(2)], G35: [ov(2)], GPT: [ov(2)]})
    e = qr.regen_row(db, pr, gid, "overview", "uk", GEM)
    db.expire_all()
    row = service.get_cached(db, key)
    assert e["status"] == "kept" and e["replaced"] is False and row.model == GPT and row.json["quality"]["sections"] == 5
    # a worse complete card (4 sections < 5) does not replace it either
    pr, calls, _ = make(tmp_path / "c", {GEM: [ov(4)]})
    e = qr.regen_row(db, pr, gid, "overview", "uk", GEM)
    db.expire_all()
    assert e["status"] == "kept" and service.get_cached(db, key).model == GPT
    # equal richness (5 = 5) and complete: the preferred model wins
    pr, calls, _ = make(tmp_path / "d", {GEM: [ov(5)]})
    e = qr.regen_row(db, pr, gid, "overview", "uk", GEM)
    db.expire_all()
    row = service.get_cached(db, key)
    assert e["status"] == "replaced" and row.model == GEM and row.cache_key == key
    assert row.prompt_version == service.PROMPT_VERSIONS["overview"]
    assert e["before"]["model"] == GPT and e["after"]["model"] == GEM and e["gate"]["complete"]


def test_unavailable_preferred_falls_back_to_content_model_with_keep_rule(world, db, tmp_path):
    gid = world[2]
    r0, _ = staged(tmp_path / "a", {GPT: [ov(5)]})
    key, row = _store(db, gid, r0)
    pr, calls, sleeps = make(tmp_path / "b", {GEM: [err(503)], GPT: [ov(5)]}, fallback_after=2)
    e = qr.regen_row(db, pr, gid, "overview", "uk", GEM)
    assert calls.count(GEM) == 2 and calls.count(GPT) == 1 and sleeps == [15]
    assert e["status"] == "fallback_kept" and e["preferred_error"]    # equal card from the fallback: stored one is kept
    pr, calls, _ = make(tmp_path / "c", {GEM: [err(503)]}, fallback_after=2)
    e = qr.regen_row(db, pr, gid, "overview", "uk", GEM, fallback=False)
    assert e["status"] == "failed" and service.get_cached(db, key).model == GPT


def test_quota_aborts_run_and_leaves_row_untouched(world, db, tmp_path):
    gid = world[2]
    r0, _ = staged(tmp_path / "a", {GPT: [ov(5)]})
    key, row = _store(db, gid, r0)
    before = json.dumps(row.json, sort_keys=True)
    pr, _, _ = make(tmp_path / "b", {GEM: [err(429, "RESOURCE_EXHAUSTED quota")]})
    with pytest.raises(qr.QuotaStop):
        qr.regen_row(db, pr, gid, "overview", "uk", GEM)
    db.expire_all()
    assert json.dumps(service.get_cached(db, key).json, sort_keys=True) == before


def test_gate_accepts_winner_and_end_headings_in_ukrainian():
    from rulesapp.content import quality
    p = lambda h, t="x": {"heading": h, "text": t, "sources": [{"document_id": "d", "page": 1}]}
    # headings of a good gemini-3.6 Munchkin card: "Як виграти" / "Переможцем стає ..." instead of "перемога"/"кінець"
    card = {"paragraphs": [p("Мета гри"), p("Як виграти", "Переможцем стає той, хто першим здобуде 10-й рівень."),
                           p("Структура ходу"), p("Бій із потворою"), p("Втеча")]}
    assert quality.assess("overview", card) == (True, 5)
    assert quality.assess("overview", {"paragraphs": [p("Мета гри"), p("Структура ходу"), p("Бій"), p("Втеча")]})[0] is False
