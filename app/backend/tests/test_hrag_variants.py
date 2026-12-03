"""Hierarchical-RAG prototype variants (qa/hrag.py, generation.HragLayers): budget equality, labelled sources, flags off by
default. Fake LLM, no network; the DB-backed test reuses the fixtures of test_ask_api."""
import json
import re

import numpy as np
import pytest
from sqlalchemy import select

from ragrules.llm.router import Router
from rulesapp import models as m
from rulesapp import schemas_api as S
from rulesapp.config import Settings
from rulesapp.deps import LIMITS_SYSTEM
from rulesapp.fake_llm import fake_transport
from rulesapp.qa import api as qa_api
from rulesapp.qa import generation as g
from rulesapp.qa import hrag, service
from rulesapp.qa.retrieval import RetrievedChunk
from test_ask_api import P, db, fake_embed, fake_rerank, world  # noqa: F401  (fixtures)


def chunk(i, text, doc="base-game"):
    return RetrievedChunk(f"{doc}:structural:{i}", doc, [i + 1], f"S{i}", text, 1.0, 50)


CHUNKS = [chunk(i, f"Rule number {i}: each player takes {i + 2} cards and puts them in front of them. " * 6) for i in range(6)]
CONTEXTS = {c.id: f"Section {i} of the rulebook about taking cards." for i, c in enumerate(CHUNKS)}
UNITS = [
    {"unit_id": "g:essence", "kind": "essence", "title": "essence", "text": "The game is about collecting cards."},
    {"unit_id": "g:c1", "kind": "key_concept", "title": "Cards", "text": "Cards are what players take and keep in front of them."},
    {"unit_id": "g:c2", "kind": "key_concept", "title": "Dice", "text": "Dice decide who gets resources every round of play."},
    {"unit_id": "g:t1", "kind": "turn_flow_step", "title": "Draw", "text": "Draw: you take cards at the start of your turn."},
]


class Game:
    slug = "gm"
    base_document_id = "base-game"


class Ext:
    class status:
        value = "auto"
    min_players, max_players, playing_time, min_age = 1, 5, 70, 14


@pytest.fixture()
def assets(tmp_path):
    (tmp_path / "contexts").mkdir()
    (tmp_path / "game_models").mkdir()
    (tmp_path / "contexts" / "base-game.json").write_text(json.dumps(CONTEXTS), encoding="utf-8")
    (tmp_path / "game_models" / "gm.json").write_text(json.dumps({"base_document": "base-game"}), encoding="utf-8")
    (tmp_path / "game_models" / "gm.units.jsonl").write_text("\n".join(json.dumps(u) for u in UNITS), encoding="utf-8")
    return tmp_path


def v0_tokens(chunks):
    return sum(g.fragment_cost(c) for c in chunks)


def run(variant, assets, ext=Ext, chunks=CHUNKS, q="How many cards does a player take?"):
    return hrag.prepare(variant, game=Game, ext=ext, question=q, chunks=chunks, v0_tokens=v0_tokens(chunks),
                        embed=fake_embed, root=assets)


def test_v3_default_and_off_switch():
    assert Settings.model_fields["HRAG_VARIANT"].default == "V3"
    assert hrag.normalise(None) == "off" and hrag.normalise("v2") == "V2" and hrag.normalise("garbage") == "off"
    chs, layers, info = hrag.prepare("off", game=Game, ext=None, question="q", chunks=CHUNKS, v0_tokens=1)
    assert chs == CHUNKS and layers is None and info == {"variant": "V0", "used_units": [], "fallback_reason": None}


@pytest.mark.parametrize("variant", ["V1", "V2", "V3"])
def test_budget_equal_or_below_v0(variant, assets):
    chs, layers, info = run(variant, assets)
    t0 = v0_tokens(CHUNKS)
    assert info["context_tokens"] <= t0 and info["v0_tokens"] == t0
    assert info["context_tokens"] == info["chunk_tokens"] + info["layers_tokens"]
    # filled up to less than one (cheapest) chunk below the budget
    assert t0 - info["context_tokens"] < max(g.fragment_cost(c, CONTEXTS[c.id]) for c in CHUNKS) + 1 or info["dropped_chunk_ids"] == []
    assert len(chs) + len(info["dropped_chunk_ids"]) == len(CHUNKS)
    assert chs == CHUNKS[:len(chs)]                          # dropped from the END of the ranked list
    assert info["note_tokens"] > 0 and layers.notes and set(layers.notes) <= {c.id for c in chs}


def test_v1_has_only_notes(assets):
    chs, layers, info = run("V1", assets)
    assert layers.block == "" and not layers.intent_first and not layers.plan and info["unit_ids"] == [] and not info["bgg"]


def test_v2_units_and_labelled_bgg(assets):
    chs, layers, info = run("V2", assets)
    assert "g:essence" in info["unit_ids"] and info["bgg"]
    assert layers.intent_first and not layers.plan
    assert "BoardGameGeek data (from the BoardGameGeek website, NOT from the rulebook, NOT citable" in layers.block
    assert "players: 1-5" in layers.block and "playing time: 70 minutes" in layers.block and "minimum age: 14+" in layers.block
    assert "Game notes" in layers.block and "NOT rules text" in layers.block
    assert info["layers_tokens"] <= int(hrag.UNIT_SHARE * v0_tokens(CHUNKS)) + 20     # units + BGG inside their share


def test_v3_adds_plan_only(assets):
    _, l2, _ = run("V2", assets)
    _, l3, _ = run("V3", assets)
    assert l3.plan and l3.intent_first and l3.block == l2.block


def test_bgg_only_when_matched_and_nonempty():
    assert hrag.bgg_text(None) == ""

    class Review(Ext):
        class status:
            value = "review"
    assert hrag.bgg_text(Review) == ""

    class Partial(Ext):
        min_players, max_players, playing_time, min_age = 2, 2, None, None
    t = hrag.bgg_text(Partial)
    assert "players: 2" in t and "playing time" not in t and "minimum age" not in t

    class Empty(Ext):
        min_players = max_players = playing_time = min_age = None
    assert hrag.bgg_text(Empty) == ""


def test_no_assets_is_harmless(tmp_path):
    chs, layers, info = run("V2", tmp_path)
    assert info["no_assets"] and layers.notes == {} and "BoardGameGeek" in layers.block      # BGG alone remains
    assert info["context_tokens"] <= info["v0_tokens"]


def test_build_messages_labelling_and_default_unchanged(assets):
    base, used0 = g.build_messages("Q?", CHUNKS, "uk", None)
    same, used1 = g.build_messages("Q?", CHUNKS, "uk", None, hrag=None)
    assert base == same and used0 == used1 and "Note on the next excerpt" not in base[1]["content"]
    chs, layers, _ = run("V3", assets)
    msgs, used = g.build_messages("Q?", chs, "uk", None, hrag=layers)
    system, user = msgs[0]["content"], msgs[1]["content"]
    assert "17. EDITOR'S NOTES" in system and "18. LABELLED BACKGROUND SOURCES" in system
    assert "19. INTENT FIRST" in system and "20. PLAN" in system
    for rule in ("17.", "18.", "19.", "20."):
        assert rule not in base[0]["content"]
    # the note stands on its own line right before its fragment; the block comes after the excerpts, before the question
    first = used[0]
    assert f"Note on the next excerpt (not rules text): {CONTEXTS[first.id]}\n[doc=base-game page={first.pages[0]}]" in user
    assert user.index("Game notes") > user.rindex("[doc=base-game") and user.index("BoardGameGeek data") < user.index("Question:")
    # a V1 layer set has neither the sources rule nor intent / plan
    _, l1, _ = run("V1", assets)
    s1 = g.build_messages("Q?", chs, "uk", None, hrag=l1)[0][0]["content"]
    assert "17." in s1 and "18." not in s1 and "19." not in s1 and "20." not in s1


def test_answer_with_layers_keeps_citation_checks(assets, tmp_path):
    chs, layers, _ = run("V3", assets)
    seen = []

    def tr(provider, model, messages, *a):
        seen.append(messages)
        return fake_transport(provider, model, messages, *a)

    r = Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/ledger.jsonl", transport=tr, clock=lambda: 0.0,
               sleep=lambda s: None, mode="system")
    res = g.answer(r, "How many cards?", chs, "en", None, hrag=layers)
    assert res.prompt_version.endswith("+hrag-V3.r3") and not res.parse_failed
    assert res.citations and all(c.verified for c in res.citations)       # quotes still verified against chunk text only
    assert "Note on the next excerpt" in json.dumps(seen[0])
    # a quote copied from a context line is NOT verified
    note = layers.notes[chs[0].id]
    assert g.check_citations([type("C", (), {"doc": "base-game", "page": 1, "quote": note})()], chs)[0].verified is False


def test_ask_flag_off_unchanged_and_on_records_info(world, db, tmp_path, assets, monkeypatch):    # noqa: F811
    app, c, gid = world
    qd = app.dependency_overrides[qa_api.get_qdrant]()
    game = db.get(m.Game, gid)
    (assets / "contexts" / f"{P}base.json").write_text(
        json.dumps({f"{P}base:structural:{n}": f"context line {n}" for n in range(3)}), encoding="utf-8")
    (assets / "game_models" / "gm.json").write_text(json.dumps({"base_document": f"{P}base"}), encoding="utf-8")
    (assets / "game_models" / "gm.units.jsonl").write_text(json.dumps(UNITS[0]), encoding="utf-8")
    db.add(m.GameExternal(game_id=gid, bgg_id=1, min_players=2, max_players=4, playing_time=45, status=m.ExternalStatus.auto))
    db.commit()
    monkeypatch.setattr(hrag, "ASSETS_DIR", assets)
    monkeypatch.setattr(hrag, "UNIT_SHARE", 0.9)         # the tiny test corpus: a real share would leave no room for the labels
    monkeypatch.setattr(hrag, "BLOCK_OVERHEAD", 0)
    sent = []

    def tr(provider, model, messages, *a):
        sent.append(messages)
        return fake_transport(provider, model, messages, *a)

    def router():
        return Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/ledger.jsonl", transport=tr, clock=lambda: 0.0,
                      sleep=lambda s: None, mode="system")

    req = S.AskRequest(question="What happens when a player rolls a seven on the dice")
    kw = dict(embed=fake_embed, rerank=fake_rerank, qdrant=qd, use_planner=False)
    r0 = service.ask(db, router(), gid, req, **kw)
    a0 = db.get(m.Message, r0.message_id).answer_json
    assert a0["hrag"]["variant"] == "V0" and a0["hrag"]["fallback_reason"] and "context line" not in json.dumps(sent[-1])
    r2 = service.ask(db, router(), gid, req, hrag="V2", **kw)
    a2 = db.get(m.Message, r2.message_id).answer_json
    assert a2["hrag"]["variant"] == "V2" and (
        a2["hrag"]["context_tokens"] <= a2["hrag"]["v0_tokens"] or a2["hrag"]["n_chunks"] == 1)    # at least one chunk is kept
    assert a2["prompt_version"].endswith("+hrag-V2.r3")
    user = sent[-1][1]["content"]
    assert "context line" in user and "BoardGameGeek data" in user and "players: 2-4" in user
    assert r2.citations and all(not re.search(r"BoardGameGeek", x.quote or "") for x in r2.citations)


class _Ext:
    status = "confirmed"
    bgg_id = 822
    min_players, max_players, playing_time, min_age = 2, 5, 45, 7


def test_external_sources_detects_used_bgg_fields():
    ok = hrag.external_sources(_Ext, "The rules do not say. According to BoardGameGeek, a game takes about 45 minutes.")
    assert ok == [{"kind": "bgg", "label": "BoardGameGeek", "url": "https://boardgamegeek.com/boardgame/822",
                   "fields_used": ["playing_time"]}]
    assert hrag.external_sources(_Ext, "Each player takes 4 cards and 5 coins.") == []         # single digits, source not named
    assert hrag.external_sources(_Ext, "Игра рассчитана на 45 минут")[0]["fields_used"] == ["playing_time"]
    p = hrag.external_sources(_Ext, "За даними BoardGameGeek, грають від 2 до 5 осіб.")[0]["fields_used"]
    assert p == ["players"]
    assert hrag.external_sources(None, "BoardGameGeek 45") == []
    assert hrag.external_sources(_Ext, "") == []


def test_ask_returns_sources_external_only_when_bgg_used(world, db, tmp_path, assets, monkeypatch):    # noqa: F811
    app, c, gid = world
    qd = app.dependency_overrides[qa_api.get_qdrant]()
    (assets / "contexts" / f"{P}base.json").write_text(json.dumps({}), encoding="utf-8")
    db.add(m.GameExternal(game_id=gid, bgg_id=822, min_players=2, max_players=4, playing_time=45,
                          status=m.ExternalStatus.auto))
    db.commit()
    monkeypatch.setattr(hrag, "ASSETS_DIR", assets)
    monkeypatch.setattr(hrag, "UNIT_SHARE", 0.9)
    monkeypatch.setattr(hrag, "BLOCK_OVERHEAD", 0)
    r = Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/ledger.jsonl", transport=fake_transport, clock=lambda: 0.0,
               sleep=lambda s: None, mode="system")
    kw = dict(embed=fake_embed, rerank=fake_rerank, qdrant=qd, use_planner=False)
    req = S.AskRequest(question="What happens when a player rolls a seven on the dice")
    res = service.ask(db, r, gid, req, hrag="V3", **kw)
    assert res.sources_external == []                       # the fake answer does not use the BGG numbers
    saved = db.get(m.Message, res.message_id).answer_json
    assert saved["sources_external"] == []
    monkeypatch.setattr(hrag, "external_sources", lambda ext, a: [{"kind": "bgg", "label": "BoardGameGeek",
                                                                   "url": None, "fields_used": ["playing_time"]}])
    res2 = service.ask(db, r, gid, req, hrag="V3", **kw)
    assert res2.sources_external and res2.sources_external[0].kind == "bgg"
    from rulesapp.conversations import api as conv_api
    msg = db.get(m.Message, res2.message_id)
    assert conv_api._ask_payload(msg, msg.conversation).sources_external[0].fields_used == ["playing_time"]
