"""Understanding layer in the product: storage + gate, generation job (stub router), scheduling after preparation, V3 as the
default answer path with silent fallback to V0, request cap. No network, no real models."""
import json
import re
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from ragrules.llm.router import Router, estimate_tokens
from rulesapp import budget
from rulesapp import models as m
from rulesapp import schemas_api as S
from rulesapp.config import get_settings
from rulesapp.db import get_engine
from rulesapp.deps import LIMITS_SYSTEM
from rulesapp.fake_llm import fake_transport
from rulesapp.ingest import indexer as ix
from rulesapp.ingest import pipeline
from rulesapp.jobs.worker import HANDLERS, Worker
from rulesapp.qa import api as qa_api
from rulesapp.qa import cite_align, hrag, service
from rulesapp.understanding import contexts as ctxmod
from rulesapp.understanding import gamemodel as gmmod
from rulesapp.understanding import service as und
from rulesapp.understanding import store
from test_ask_api import P, SLUG, db, fake_embed, fake_rerank  # noqa: F401  (fixtures)

DOC = P + "uk"
SENT = "Гравець бере карти з колоди і кладе їх перед собою на стіл."
CTX = "Розділ про карти: тут описано, що робить гравець із картами в свій хід."


def chunk_text(i):
    return f"Гравець бере карти з колоди і кладе їх перед собою. Правило номер {i} про кидок кубиків і ресурси. " * 6


class StubRouter:
    """Answers every understanding prompt with canned valid JSON; counts requests."""

    def __init__(self, bad_contexts=False):
        self.n = 0
        self.bad = bad_contexts
        self.sizes = []

    def model_for(self, role):
        return "gemini-3.1-flash-lite"

    def complete(self, model, messages, mct, operation, **kw):
        self.n += 1
        self.sizes.append(estimate_tokens(messages) + mct)
        sysm, user = messages[0]["content"], messages[1]["content"]
        if sysm == ctxmod.SYSTEM:
            k = len(re.findall(r"=== Fragment", user))
            body = {"items": [{"i": i, "context": "bad" if self.bad else CTX} for i in range(1, k + 1)]}
        elif sysm == gmmod.MAP_SYSTEM:
            parts = user.split("### SECTION")[1:]
            body = {"sections": [{"section": n, "summary": [{"text": SENT, "chunks": [re.search(r"\[(k\d+)\]", p).group(1)]}]}
                                 for n, p in enumerate(parts, 1)]}
        elif sysm == gmmod.REDUCE_OVERVIEW:
            body = {"essence": [{"text": SENT, "from": ["s1"]}], "turn_flow": [{"step": "Хід", "text": SENT, "from": ["s1"]},
                                                                                 {"step": "Кінець", "text": SENT, "from": ["s1"]}],
                    "setup_overview": [], "end_and_scoring": [], "common_pitfalls": []}
        elif sysm == gmmod.REDUCE_CONCEPTS:
            body = {"key_concepts": [{"name_as_in_rules": f"Термін{i}", "plain_ukrainian_name": f"Термін{i}",
                                      "role_in_play": SENT, "from": ["s1"]} for i in range(6)]}
        else:
            body = {"items": []}
        return SimpleNamespace(text=json.dumps(body, ensure_ascii=False), model=model, provider="gemini", prompt_tokens=100,
                               completion_tokens=50, finish_reason="stop", latency_s=0.0, cached=False, fallback_from=None)


@pytest.fixture(autouse=True)
def _no_support_threshold(monkeypatch):
    """The canned texts are not close to the chunks by embedding; the support check itself is covered in test_hrag_*."""
    monkeypatch.setattr(cite_align, "SUPPORT_THRESHOLD", 0.0)
    monkeypatch.setattr(ctxmod, "SUPPORT_THRESHOLD", 0.0)
    und.PROVIDERS["embed"] = fake_embed
    yield
    und.PROVIDERS.clear()


@pytest.fixture()
def uworld(db):  # noqa: F811
    from qdrant_client import QdrantClient
    qd = QdrantClient(":memory:")
    g = m.Game(slug=SLUG, title="Т", status=m.GameStatus.ready)
    db.add(g)
    db.flush()
    db.add(m.Document(id=DOC, title="Правила", kind=m.DocKind.standalone, language="uk", status=m.DocStatus.ready))
    db.flush()
    db.add(m.GameDocument(game_id=g.id, document_id=DOC, role=m.DocRole.base))
    for n in range(5):
        db.add(m.Chunk(id=f"{DOC}:structural:{n}", document_id=DOC, method="structural", pages=[n + 1],
                       section_path=f"Розділ {n // 2}", text=chunk_text(n), tokens=120))
    g.base_document_id = DOC
    db.commit()
    ix.index_document(db, DOC, "structural", encode=fake_embed, client=qd)
    return g.id, qd


def build_all(db, gid):
    out = und.run(db, StubRouter(), gid, embed=fake_embed)
    return out


# ------------------------------------------------------------------------------------------------ storage + gate
def test_contexts_storage_status_and_versions(uworld, db):
    gid, _ = uworld
    assert store.contexts_status(db, DOC)["complete"] is False
    store.save_contexts(db, DOC, "uk", {f"{DOC}:structural:{n}": (CTX, 0.7) for n in range(3)}, "m")   # 3/5 = 0.6 < 0.8
    assert store.contexts_status(db, DOC)["complete"] is False
    store.save_contexts(db, DOC, "uk", {f"{DOC}:structural:{n}": (CTX, 0.7) for n in range(5)}, "m")   # idempotent, adds 2
    st = store.contexts_status(db, DOC)
    assert st["n"] == 5 and st["complete"] and st["version"] == store.CTX_VERSION
    # an older complete version is kept as the fallback when the current one is incomplete
    db.query(m.ChunkContext).update({"prompt_version": "hrag-ctx-1"})
    db.commit()
    st = store.contexts_status(db, DOC)
    assert st["complete"] and st["version"] == "hrag-ctx-1"
    assert store.contexts_for(db, [f"{DOC}:structural:1"], "uk", "hrag-ctx-1") == {f"{DOC}:structural:1": CTX}


def good_built():
    gm = {"essence": [{"text": SENT}], "turn_flow": [{"step": "a", "text": SENT}, {"step": "b", "text": SENT}],
          "key_concepts": [{"role_in_play": SENT}] * 5, "setup_overview": [], "end_and_scoring": [], "common_pitfalls": []}
    return {"game_model": gm, "verification": {"map": {"checked": 20, "dropped": 1}, "reduce": {"checked": 10, "dropped": 1}},
            "retrieval_units": [{"unit_id": f"u{i}", "kind": "essence", "title": "t", "text": SENT} for i in range(4)]}


def test_game_model_gate_and_keep_previous_complete(uworld, db):
    gid, _ = uworld
    ok, st = store.assess_game_model(good_built())
    assert ok and st["dropped_share"] == round(2 / 30, 3)
    bad = good_built()
    bad["verification"]["map"]["dropped"] = 9                       # 10/30 > 0.15
    assert store.assess_game_model(bad)[0] is False
    few = good_built()
    few["game_model"]["key_concepts"] = few["game_model"]["key_concepts"][:2]
    assert store.assess_game_model(few)[0] is False
    ru = good_built()
    ru["game_model"]["essence"] = [{"text": "This is plain English text and not Ukrainian at all, it is a long sentence."}]
    assert store.assess_game_model(ru)[0] is False
    # incomplete first, then a complete one replaces it; a later incomplete one never replaces the complete row
    row, _ = store.save_game_model(db, gid, DOC, "uk", bad, "m1")
    assert row.status == "incomplete" and store.best_game_model(db, gid, DOC) is None
    row, _ = store.save_game_model(db, gid, DOC, "uk", good_built(), "m2")
    assert row.status == "complete" and row.model == "m2" and store.best_game_model(db, gid, DOC).id == row.id
    row, _ = store.save_game_model(db, gid, DOC, "uk", bad, "m3")
    assert row.status == "complete" and row.model == "m2" and row.quality.get("kept_previous")
    # an older complete version stays usable when the current key has no complete row
    row.prompt_version = "hrag-gm-old"
    db.commit()
    assert store.best_game_model(db, gid, DOC).prompt_version == "hrag-gm-old"


# ------------------------------------------------------------------------------------------------ generation
def test_run_builds_everything_within_cap_and_is_idempotent(uworld, db):
    gid, _ = uworld
    r = StubRouter()
    out = und.run(db, r, gid, embed=fake_embed)
    assert out["after"]["complete"] and out["after"]["current"]
    assert out["contexts"]["failed"] == 0 and out["game_model"]["status"] == "complete"
    assert max(r.sizes) + 80 <= und.REQUEST_CAP and out["llm_calls"] == r.n
    row = store.best_game_model(db, gid, DOC)
    assert row.units and row.json["game_model"]["essence"] and row.model
    n = r.n
    out2 = und.run(db, r, gid, embed=fake_embed)                        # complete current rows: nothing is generated
    assert r.n == n and "skipped" in out2["game_model"] and "skipped" in out2["contexts"]


def test_run_resumes_with_missing_contexts_only(uworld, db):
    gid, _ = uworld
    store.save_contexts(db, DOC, "uk", {f"{DOC}:structural:{n}": (CTX, 0.7) for n in range(4)}, "m")
    r = StubRouter()
    out = und.generate_contexts(db, und.LLM(r), DOC, "uk", fake_embed)
    assert out["already"] == 4 and out["ok_first"] == 1 and r.n == 1


def test_invalid_contexts_are_not_stored(uworld, db):
    gid, _ = uworld
    out = und.generate_contexts(db, und.LLM(StubRouter(bad_contexts=True)), DOC, "uk", fake_embed)
    assert out["failed"] == 5 and store.context_rows(db, DOC, "uk") == {}


# ------------------------------------------------------------------------------------------------ scheduling
def _jobs(db, gid):
    db.rollback()
    return [j for j in db.scalars(select(m.Job).where(m.Job.game_id == gid)) if (j.params_json or {}).get("kind") == "understanding"]


def test_job_scheduled_after_preparation_and_run_by_worker(uworld, db, monkeypatch):
    gid, _ = uworld
    factory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    monkeypatch.setattr(get_settings(), "UNDERSTANDING_AUTO", False)
    pipeline._queue_understanding(factory, gid)
    assert _jobs(db, gid) == []
    monkeypatch.setattr(get_settings(), "UNDERSTANDING_AUTO", True)
    pipeline._queue_understanding(factory, gid)
    pipeline._queue_understanding(factory, gid)                         # already queued: no duplicate
    js = _jobs(db, gid)
    assert len(js) == 1 and js[0].type == m.JobType.content and js[0].params_json["lang"] == "uk"
    stub = StubRouter()
    und.PROVIDERS["router"] = stub
    w = Worker(0.05, HANDLERS)
    while w.run_one():
        pass
    db.rollback()
    assert db.get(m.Job, js[0].id).status == m.JobState.done
    assert store.status(db, gid)["current"] is True and stub.n > 0
    pipeline._queue_understanding(factory, gid)                         # complete: nothing new
    assert len(_jobs(db, gid)) == 1
    assert und.enqueue(db, gid, force=True) is not None                 # force queues again


# ------------------------------------------------------------------------------------------------ answer path
Q = "Що буває, коли гравець кидає кубики і бере карти"


def _router(tmp_path, sent):
    def tr(provider, model, messages, *a):
        sent.append(messages)
        return fake_transport(provider, model, messages, *a)
    return Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/ledger.jsonl", transport=tr, clock=lambda: 0.0,
                  sleep=lambda s: None, mode="system")


def _ask(db, gid, qd, tmp_path, sent, **kw):
    r = service.ask(db, _router(tmp_path, sent), gid, S.AskRequest(question=Q), embed=fake_embed, rerank=fake_rerank,
                    qdrant=qd, use_planner=False, **kw)
    return r, db.get(m.Message, r.message_id).answer_json


def test_default_is_v3_and_fallback_when_artefacts_missing(uworld, db, tmp_path, monkeypatch):
    gid, qd = uworld
    assert get_settings().HRAG_VARIANT == "V3"
    monkeypatch.setattr(hrag, "UNIT_SHARE", 0.9)         # tiny corpus: a real share leaves no room for the labels
    monkeypatch.setattr(hrag, "BLOCK_OVERHEAD", 0)
    sent = []
    _, a = _ask(db, gid, qd, tmp_path, sent)             # nothing generated yet -> silent V0
    assert a["hrag"] == {"variant": "V0", "used_units": [], "fallback_reason": "contexts_incomplete(0/5)"}
    assert "plan" not in a and "Game notes" not in json.dumps(sent[-1])
    store.save_contexts(db, DOC, "uk", {f"{DOC}:structural:{n}": (f"контекст {n}", 0.7) for n in range(5)}, "m")
    _, a = _ask(db, gid, qd, tmp_path, sent)
    assert a["hrag"]["fallback_reason"] == "game_model_missing" and a["hrag"]["variant"] == "V0"
    store.save_game_model(db, gid, DOC, "uk", good_built(), "m")
    db.add(m.GameExternal(game_id=gid, bgg_id=1, min_players=2, max_players=4, playing_time=45, status=m.ExternalStatus.auto))
    db.commit()
    r, a = _ask(db, gid, qd, tmp_path, sent)
    h = a["hrag"]
    assert h["variant"] == "V3" and h["fallback_reason"] is None and h["used_units"] and "plan" in a
    assert h["context_tokens"] <= h["v0_tokens"] or h["n_chunks"] == 1          # equal-or-below the plain request
    assert h["layers_tokens"] <= 0.9 * h["v0_tokens"] + 5
    user = sent[-1][1]["content"]
    assert "контекст" in user and "Game notes" in user
    assert "BoardGameGeek data" not in user and h["bgg"] is False and r.sources_external == []     # not a box-fact question
    sent.clear()                                         # a box-fact question (planner: meta_facts) gets the BGG block
    r2 = service.ask(db, _router(tmp_path, sent), gid, S.AskRequest(question="Скільки гравців може грати в гру?"),
                     embed=fake_embed, rerank=fake_rerank, qdrant=qd, use_planner=True)
    assert "BoardGameGeek data" in sent[-1][1]["content"] and db.get(m.Message, r2.message_id).answer_json["hrag"]["bgg"] is True
    assert estimate_tokens(sent[-1]) + budget.answer_completion(budget.model_cap(_router(tmp_path, [])))  <= 16000   # model cap
    assert all("BoardGameGeek" not in (c.quote or "") for c in r.citations)


def test_english_question_and_switch_off(uworld, db, tmp_path, monkeypatch):
    gid, qd = uworld
    store.save_contexts(db, DOC, "uk", {f"{DOC}:structural:{n}": (CTX, 0.7) for n in range(5)}, "m")
    store.save_game_model(db, gid, DOC, "uk", good_built(), "m")
    sent = []
    r = service.ask(db, _router(tmp_path, sent), gid, S.AskRequest(question="What happens when a player rolls the dice"),
                    embed=fake_embed, rerank=fake_rerank, qdrant=qd, use_planner=False)
    a = db.get(m.Message, r.message_id).answer_json
    assert a["hrag"]["variant"] == "V0" and a["hrag"]["fallback_reason"].startswith("language_not_built")
    monkeypatch.setattr(get_settings(), "HRAG_VARIANT", "off")
    _, a = _ask(db, gid, qd, tmp_path, sent)
    assert "hrag" not in a


def test_hrag_all_langs_flag_uses_uk_layers_for_english(uworld, db, tmp_path, monkeypatch):
    gid, qd = uworld
    store.save_contexts(db, DOC, "uk", {f"{DOC}:structural:{n}": (CTX, 0.7) for n in range(5)}, "m")
    store.save_game_model(db, gid, DOC, "uk", good_built(), "m")
    monkeypatch.setattr(hrag, "UNIT_SHARE", 0.9)
    monkeypatch.setattr(hrag, "BLOCK_OVERHEAD", 0)
    monkeypatch.setattr(get_settings(), "HRAG_ALL_LANGS", True)
    sent = []
    r = service.ask(db, _router(tmp_path, sent), gid, S.AskRequest(question="What happens when a player rolls the dice"),
                    embed=fake_embed, rerank=fake_rerank, qdrant=qd, use_planner=False)
    a = db.get(m.Message, r.message_id).answer_json
    assert a["hrag"]["variant"] == "V3" and a["hrag"]["fallback_reason"] is None and a["hrag"]["used_units"]
    assert "Game notes" in sent[-1][1]["content"] and "Question: What happens" in sent[-1][1]["content"]


def test_map_batch_over_the_cap_is_split_not_fatal():
    # Mafia rulebook 2026-11-21: a map batch packed by chunk token counts was over the request cap on the rendered
    # request -> ValueError killed the whole game-model build. Now the batch is halved like an invalid-JSON batch.
    from types import SimpleNamespace as NS
    chunks = {"a": NS(text="Лікар рятує гравця.", pages=[8]), "b": NS(text="Шериф перевіряє гравця.", pages=[8])}
    sections = [{"title": "A", "chunk_ids": ["a"], "tokens": 10}, {"title": "B", "chunk_ids": ["b"], "tokens": 10}]
    sizes = []

    def call(stage, system, user, completion):
        n = user.count("### SECTION")
        sizes.append(n)
        if n > 1:
            raise ValueError("understanding request exceeds the 6000-token cap")
        return {"sections": [{"section": 1, "summary": [{"text": "Підсумок.", "chunks": ["k1"]}]}]}

    raw = gmmod.run_map(call, sections, chunks, {**gmmod.CFG_DEFAULT}, None, lambda s: None)
    assert sizes == [2, 1, 1] and set(raw) == {0, 1} and raw[0][0]["chunk_ids"] == ["a"]
