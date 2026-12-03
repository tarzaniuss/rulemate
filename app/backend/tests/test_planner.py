"""LLM query planner (qa/planner.py) wired into ask(): success path, fallbacks, follow-ups, scope, size guard. Fake LLM."""
import json

import pytest
from sqlalchemy import select

from ragrules.llm.router import Router, TransportResult, estimate_tokens
from rulesapp import models as m
from rulesapp.config import get_settings
from rulesapp.deps import LIMITS_SYSTEM, get_router
from rulesapp.fake_llm import fake_transport
from rulesapp.qa import planner

from test_ask_api import P, Q1, SEEN, db, fake_embed, fake_rerank, world  # noqa: F401

DOCS = [(P + "base", "Title base", "base"), (P + "exp", "Title exp", "expansion")]
IDS = {d[0] for d in DOCS}


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.setattr(get_settings(), "QUERY_PLANNER", True)
    planner._LRU.clear()


def _plan_json(**kw):
    d = {"standalone_question": "How many dice are rolled?", "type": "specific", "term": None,
         "queries": ["dice rolled", "roll the dice"], "documents": []}
    d.update(kw)
    return json.dumps(d)


def router(tmp_path, sent, plan_reply=None):
    """Records the kind of every non-answer call; `plan_reply` (str | callable | None=fake) answers the planner."""
    def tr(provider, model, messages, mct, temp, effort, rf):
        sysm = messages[0]["content"]
        if "You plan the search" in sysm:
            sent.append("planner")
            if plan_reply is None:
                return fake_transport(provider, model, messages, mct, temp, effort, rf)
            body = plan_reply(messages) if callable(plan_reply) else plan_reply
            return TransportResult(text=body, prompt_tokens=300, completion_tokens=60)
        if "standalone_question" in sysm:
            sent.append("rewrite")
            return TransportResult(text='{"standalone_question": "rewritten question here"}', prompt_tokens=5, completion_tokens=5)
        if '"search_terms"' in sysm:
            sent.append("bridge")
        return fake_transport(provider, model, messages, mct, temp, effort, rf)
    return Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr, clock=lambda: 0.0,
                  sleep=lambda s: None, mode="system")


def _ask(c, gid, q, **kw):
    r = c.post(f"/api/games/{gid}/ask", json={"question": q, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_success_uses_planner_queries_no_rewrite_no_bridge(world, db, tmp_path):
    app, c, gid = world
    sent = []
    app.dependency_overrides[get_router] = lambda: router(tmp_path, sent, _plan_json(
        standalone_question=Q1, queries=["robber moves seven", "discard half cards"]))
    j = _ask(c, gid, Q1)
    assert sent.count("planner") == 1 and "rewrite" not in sent and "bridge" not in sent
    assert "robber moves seven" in SEEN and "discard half cards" in SEEN and Q1 in SEEN
    a = db.get(m.Message, j["message_id"]).answer_json
    assert a["planner"]["fallback"] is False and a["planner"]["type"] == "specific"
    assert a["planner"]["queries"] == ["robber moves seven", "discard half cards"] and a["planner"]["tokens"]["prompt"] == 300
    assert j["understood_as"] is None


def test_term_question_no_bridge_call(world, db, tmp_path):
    app, c, gid = world
    sent = []
    app.dependency_overrides[get_router] = lambda: router(tmp_path, sent)       # fake planner: "що таке X" -> term
    j = _ask(c, gid, "Що таке розбійники?")
    assert j["mode"] == "term" and "bridge" not in sent and sent.count("planner") == 1
    assert db.get(m.Message, j["message_id"]).answer_json["planner"]["term"] == "розбійники"


def test_general_uses_planned_parts(world, tmp_path):
    app, c, gid = world
    sent = []
    app.dependency_overrides[get_router] = lambda: router(tmp_path, sent)
    j = _ask(c, gid, "How to play this game?")
    assert j["mode"] == "general" and "goal of the game" in SEEN and "end of the game" in SEEN


@pytest.mark.parametrize("bad", ["not json", "{}", _plan_json(type="weird"), _plan_json(queries=[]),
                                 _plan_json(queries="x"), _plan_json(type="term"),
                                 _plan_json(documents=["not-in-game"]), _plan_json(standalone_question=5),
                                 _plan_json(queries=["x" * 500])])
def test_invalid_output_falls_back_to_old_path(world, db, tmp_path, bad):
    app, c, gid = world
    sent = []
    app.dependency_overrides[get_router] = lambda: router(tmp_path, sent, bad)
    first = _ask(c, gid, Q1)
    assert sent == ["planner"]
    a = db.get(m.Message, first["message_id"]).answer_json
    assert a["planner"] == {"fallback": True, "reason": "invalid_output"}
    second = _ask(c, gid, "And with two players?", conversation_id=first["conversation_id"])
    assert sent.count("rewrite") == 1 and second["understood_as"] == "rewritten question here"   # old rewrite ran


def test_llm_limit_falls_back(world, db, tmp_path):
    app, c, gid = world
    r = router(tmp_path, [])

    def boom(*a, **k):
        raise RuntimeError("daily limit exhausted")
    real = r.complete
    r.complete = lambda model, msgs, *a, **k: boom() if "You plan the search" in msgs[0]["content"] else real(model, msgs, *a, **k)
    app.dependency_overrides[get_router] = lambda: r
    j = _ask(c, gid, Q1)
    assert not j["refusal"]
    a = db.get(m.Message, j["message_id"]).answer_json
    assert a["planner"]["fallback"] is True and a["planner"]["reason"].startswith("llm_error")


def test_followup_gets_standalone_from_planner(world, tmp_path):
    app, c, gid = world
    sent = []
    new_q = "How many dice are rolled when a player rolls a seven?"
    seen_msgs = []

    def reply(messages):
        seen_msgs.append(messages[-1]["content"])
        return _plan_json(standalone_question=new_q if "two players" in messages[-1]["content"] else Q1)
    app.dependency_overrides[get_router] = lambda: router(tmp_path, sent, reply)
    first = _ask(c, gid, Q1)
    SEEN.clear()
    second = _ask(c, gid, "And with two players?", conversation_id=first["conversation_id"])
    assert second["understood_as"] == new_q and "rewrite" not in sent and sent.count("planner") == 2
    assert SEEN[0] == new_q
    assert Q1 in seen_msgs[1] and "Last question: And with two players?" in seen_msgs[1]


def test_named_document_added_to_scope(world, tmp_path):
    app, c, gid = world
    sent = []
    app.dependency_overrides[get_router] = lambda: router(tmp_path, sent, _plan_json(
        standalone_question="What does Title exp add?", documents=[P + "exp"]))
    j = _ask(c, gid, "What does Title exp add?")
    assert [d["document_id"] for d in j["auto_documents"]] == [P + "exp"]


def test_lru_and_repeat_do_not_call_twice(world, tmp_path):
    app, c, gid = world
    sent = []
    app.dependency_overrides[get_router] = lambda: router(tmp_path, sent, _plan_json(standalone_question=Q1))
    _ask(c, gid, Q1)
    _ask(c, gid, Q1)
    assert sent.count("planner") == 1


def test_planner_off_uses_old_path(world, tmp_path, monkeypatch):
    app, c, gid = world
    monkeypatch.setattr(get_settings(), "QUERY_PLANNER", False)
    sent = []
    app.dependency_overrides[get_router] = lambda: router(tmp_path, sent)
    _ask(c, gid, Q1)
    assert "planner" not in sent


# ---- unit: validation and request size ----
def test_parse_valid_and_clean():
    p = planner.parse(_plan_json(queries=["a b", "A B", " c  d ", "e", "f", "g"], documents=[P + "exp", P + "exp"]), IDS)
    assert p.queries == ["a b", "c d", "e", "f"] and p.documents == [P + "exp"] and p.term is None
    t = planner.parse(_plan_json(type="term", term=" robber  "), IDS)
    assert t.term == "robber"
    assert planner.parse(_plan_json(term="x"), IDS).term is None          # term only for type term


def test_request_size_guard():
    pairs = [("q" * 900, "a" * 2000)] * 3
    docs = [(f"id{i}", "T" * 300, "expansion") for i in range(40)]
    msgs = planner.build_messages("w" * 5000, pairs, "G" * 400, ["en", "uk"], docs)
    assert msgs is not None and estimate_tokens(msgs) + planner.MAX_COMPLETION <= planner.MAX_REQUEST
    typical = planner.build_messages("And with two players?", [("How many dice?", "Two dice, each turn.")] * 3, "Catan",
                                     ["en"], DOCS)
    assert estimate_tokens(typical) + planner.MAX_COMPLETION <= planner.MAX_REQUEST


def test_too_large_is_failure(monkeypatch):
    monkeypatch.setattr(planner, "MAX_REQUEST", 100)
    out = planner.plan(object(), "q", [], "G", ["en"], DOCS)
    assert isinstance(out, planner.PlanFailure) and out.reason == "request_too_large"
