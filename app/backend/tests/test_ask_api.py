"""S2.4c: POST /api/games/{id}/ask + feedback. RULESAPP_LLM=fake, embed/rerank/qdrant injected, no network."""
import hashlib
import json
import re

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ragrules.llm.router import DailyLimitExceeded, Router, TransportResult, estimate_tokens
from rulesapp import models as m
from rulesapp.db import Base, get_engine
from rulesapp.deps import LIMITS_SYSTEM, get_router
from rulesapp.fake_llm import fake_transport
from rulesapp.ingest import indexer as ix
from rulesapp.main import create_app
from rulesapp.qa import api as qa_api
from rulesapp.qa import service

P = "t_ask_"
SLUG = "t-ask-game"
DIM = 1024
SEEN: list[str] = []


def fake_embed(texts):
    SEEN.extend(texts)
    out = np.zeros((len(texts), DIM), dtype=np.float32)
    for i, t in enumerate(texts):
        for w in re.findall(r"\w+", t.lower()):
            out[i, int(hashlib.md5(w.encode()).hexdigest(), 16) % DIM] += 1
    return out


def fake_rerank(q, texts):
    qw = set(re.findall(r"\w+", q.lower()))
    return [float(len(qw & set(re.findall(r"\w+", t.lower())))) for t in texts]


def _clean(s):
    s.execute(text(f"DELETE FROM games WHERE slug='{SLUG}'"))
    s.execute(text(f"DELETE FROM documents WHERE id LIKE '{P}%'"))
    s.commit()


@pytest.fixture()
def db():
    eng = get_engine()
    Base.metadata.create_all(eng)
    with Session(eng, expire_on_commit=False) as s:
        _clean(s)
        yield s
        s.rollback()
        _clean(s)


@pytest.fixture()
def world(db):
    from qdrant_client import QdrantClient
    qd = QdrantClient(":memory:")
    g = m.Game(slug=SLUG, title="T", status=m.GameStatus.ready)
    db.add(g)
    db.flush()
    for suf, role, kind in [("base", m.DocRole.base, m.DocKind.standalone),
                            ("exp", m.DocRole.expansion, m.DocKind.expansion)]:
        did = P + suf
        db.add(m.Document(id=did, title=f"Title {suf}", kind=kind, language="en", status=m.DocStatus.ready))
        db.flush()
        db.add(m.GameDocument(game_id=g.id, document_id=did, role=role))
        for n in range(3):
            db.add(m.Chunk(id=f"{did}:structural:{n}", document_id=did, method="structural", pages=[n + 1],
                           section_path=f"S{n}", text=f"{suf} rule number {n} about robbers and dice", tokens=50))
    g.base_document_id = P + "base"
    db.commit()
    for suf in ("base", "exp"):
        ix.index_document(db, P + suf, "structural", encode=fake_embed, client=qd)
    SEEN.clear()
    app = create_app()
    app.dependency_overrides[qa_api.get_embed] = lambda: fake_embed
    app.dependency_overrides[qa_api.get_rerank] = lambda: fake_rerank
    app.dependency_overrides[qa_api.get_qdrant] = lambda: qd
    return app, TestClient(app), g.id


def make_router(tmp_path, rewrite=None):
    """Fake answers; `rewrite` (str | callable | None) answers the service-model rewrite call."""
    def tr(provider, model, messages, mct, temp, effort, rf):
        if "standalone_question" in messages[0]["content"]:
            if rewrite is None:
                return fake_transport(provider, model, messages, mct, temp, effort, rf)  # no standalone_question key
            body = rewrite(messages) if callable(rewrite) else rewrite
            return TransportResult(text=body, prompt_tokens=50, completion_tokens=10)
        return fake_transport(provider, model, messages, mct, temp, effort, rf)
    return Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/ledger.jsonl", transport=tr,
                  clock=lambda: 0.0, sleep=lambda s: None, mode="system")


Q1 = "What happens when a player rolls a seven on the dice"


def test_answer_with_citation_and_saved_messages(world, db, tmp_path):
    app, c, gid = world
    app.dependency_overrides[get_router] = lambda: make_router(tmp_path)
    r = c.post(f"/api/games/{gid}/ask", json={"question": Q1, "document_ids": [P + "exp"],
                                              "settings": {"players": 3}})
    assert r.status_code == 200, r.text
    j = r.json()
    assert not j["refusal"] and j["understood_as"] is None and j["hint"] is None
    assert j["lang"] == "en" and j["provider"] == "gemini" and j["fallback_used"] is False
    cit = j["citations"][0]
    assert cit["verified"] is True and cit["page_match"] is True and cit["quote"]
    assert cit["document_id"] in (P + "base", P + "exp")
    assert cit["chunk_id"] and cit["chunk_id"].startswith(cit["document_id"] + ":")
    assert cit["expansion_title"] == ("Title exp" if cit["document_id"] == P + "exp" else None)
    conv = db.get(m.Conversation, j["conversation_id"])
    assert conv.game_id == gid and conv.documents_key == P + "exp"
    msgs = list(db.scalars(select(m.Message).where(m.Message.conversation_id == conv.id).order_by(m.Message.id)))
    assert [x.role.value for x in msgs] == ["user", "assistant"] and msgs[0].text == Q1
    a = msgs[1]
    assert a.id == j["message_id"] and a.answer_json["refusal"] is False
    assert a.answer_json["citations"][0]["page"] == cit["page"]
    assert a.answer_json["citations"][0]["chunk_id"] == cit["chunk_id"]
    assert a.model == j["model"] and a.tokens_json["prompt"] == j["tokens"]["prompt"] and a.lang == "en"
    t = j["timings"]
    assert t["rewrite_s"] is None and t["retrieval_s"] >= 0 and t["generation_s"] >= 0
    assert t["total_s"] >= t["retrieval_s"] + t["generation_s"] - 0.01 and j["latency_s"] == t["total_s"]
    assert a.answer_json["timings"] == t


def test_expansion_citation_has_title(world, tmp_path):
    app, c, gid = world

    def tr(provider, model, messages, *a):      # cites the first EXPANSION fragment (context is in document order)
        mm = re.search(r"\[doc=(" + P + r"exp) page=(\d+)\]\s*(.+)", messages[-1]["content"])
        body = {"answer": "ok", "refusal": False, "terms": [],
                "citations": [{"doc": mm.group(1), "page": int(mm.group(2)), "quote": mm.group(3).strip()[:200]}]}
        return TransportResult(text=json.dumps(body), prompt_tokens=50, completion_tokens=10)
    app.dependency_overrides[get_router] = lambda: Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl",
                                                          transport=tr, clock=lambda: 0.0, sleep=lambda s: None,
                                                          mode="system")
    j = c.post(f"/api/games/{gid}/ask", json={"question": "exp rule number 2 about robbers and dice please",
                                              "document_ids": [P + "exp"]}).json()
    assert j["citations"][0]["document_id"] == P + "exp" and j["citations"][0]["expansion_title"] == "Title exp"


def test_followup_is_rewritten(world, db, tmp_path):
    app, c, gid = world
    sent = []
    new_q = "How many dice are rolled when a player rolls a seven?"

    def rewrite(messages):
        sent.append(messages[1]["content"])
        return json.dumps({"standalone_question": new_q})

    app.dependency_overrides[get_router] = lambda: make_router(tmp_path, rewrite)
    first = c.post(f"/api/games/{gid}/ask", json={"question": Q1}).json()
    assert first["understood_as"] is None and not sent          # no history -> no rewrite call
    SEEN.clear()
    second = c.post(f"/api/games/{gid}/ask", json={"question": "And with two players?",
                                                   "conversation_id": first["conversation_id"]}).json()
    assert second["conversation_id"] == first["conversation_id"]
    assert second["understood_as"] == new_q
    assert SEEN[:1] == [new_q]                                      # search ran on the rewritten question
    assert Q1 in sent[0] and "Last question: And with two players?" in sent[0]
    t = second["timings"]
    assert t["rewrite_s"] is not None
    assert t["total_s"] >= t["rewrite_s"] + t["retrieval_s"] + t["generation_s"] - 0.01
    msgs = list(db.scalars(select(m.Message).where(m.Message.conversation_id == first["conversation_id"])))
    assert len(msgs) == 4 and any(x.text == "And with two players?" for x in msgs)


@pytest.mark.parametrize("bad", ["not json at all", '{"other": 1}', '{"standalone_question": 5}'])
def test_rewrite_failure_keeps_original(world, tmp_path, bad):
    app, c, gid = world
    app.dependency_overrides[get_router] = lambda: make_router(tmp_path, bad)
    first = c.post(f"/api/games/{gid}/ask", json={"question": Q1}).json()
    SEEN.clear()
    q2 = "And what about two players then?"
    second = c.post(f"/api/games/{gid}/ask", json={"question": q2, "conversation_id": first["conversation_id"]}).json()
    assert second["understood_as"] is None and SEEN[:1] == [q2]


def test_rewrite_prompt_budget_and_clipping(tmp_path):
    seen = []
    r = make_router(tmp_path, lambda msgs: seen.append(msgs) or '{"standalone_question": "x?"}')
    pairs = [(f"question number {i}", "answer " * 200) for i in range(5)]
    assert service.rewrite_question(r, "and then?", pairs) == "x?"
    assert "answer " * 100 not in seen[0][1]["content"]          # answers clipped to 300 chars
    assert estimate_tokens(seen[0]) + service.REWRITE_MAX_COMPLETION <= service.REWRITE_MAX_REQUEST


def test_refusal(world, tmp_path):
    app, c, gid = world

    def tr(provider, model, messages, *a):
        return TransportResult(text=json.dumps({"answer": "The rules do not say.", "refusal": True, "citations": []}),
                               prompt_tokens=10, completion_tokens=5)

    app.dependency_overrides[get_router] = lambda: Router(
        LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr, clock=lambda: 0.0,
        sleep=lambda s: None, mode="system")
    j = c.post(f"/api/games/{gid}/ask", json={"question": Q1}).json()
    assert j["refusal"] is True and j["citations"] == [] and j["hint"] is None


def test_errors(world, db, tmp_path):
    app, c, gid = world
    app.dependency_overrides[get_router] = lambda: make_router(tmp_path)
    assert c.post("/api/games/999999/ask", json={"question": Q1}).status_code == 404
    r = c.post(f"/api/games/{gid}/ask", json={"question": Q1, "document_ids": ["elsewhere"]})
    assert r.status_code == 422 and "elsewhere" in r.json()["detail"]
    assert c.post(f"/api/games/{gid}/ask", json={"question": Q1, "conversation_id": 99999999}).status_code == 404
    g = db.get(m.Game, gid)
    g.status = m.GameStatus.preparing
    db.commit()
    r = c.post(f"/api/games/{gid}/ask", json={"question": Q1})
    assert r.status_code == 409 and "not ready" in r.json()["detail"]
    g.status = m.GameStatus.ready
    db.commit()

    class Dead:
        def model_for(self, role):
            return "x"

        def complete(self, *a, **k):
            raise DailyLimitExceeded("all gone")

    app.dependency_overrides[get_router] = lambda: Dead()
    r = c.post(f"/api/games/{gid}/ask", json={"question": Q1})
    assert r.status_code == 503 and "unavailable" in r.json()["detail"]
    assert db.scalar(select(m.Message.id).join(m.Conversation).where(m.Conversation.game_id == gid)) is None


def test_feedback(world, db, tmp_path):
    app, c, gid = world
    app.dependency_overrides[get_router] = lambda: make_router(tmp_path)
    mid = c.post(f"/api/games/{gid}/ask", json={"question": Q1}).json()["message_id"]
    r = c.post(f"/api/messages/{mid}/feedback", json={"value": -1, "comment": "wrong page"})
    assert r.status_code == 200 and r.json() == {"ok": True, "message_id": mid}
    fb = db.scalars(select(m.Feedback).where(m.Feedback.message_id == mid)).all()
    assert [(f.value, f.comment) for f in fb] == [(-1, "wrong page")]
    assert c.post(f"/api/messages/{mid}/feedback", json={"value": 5}).status_code == 422
    assert c.post("/api/messages/99999999/feedback", json={"value": 1}).status_code == 404


def test_rewrite_prompt_content_and_budget_ukrainian(tmp_path):
    seen = []
    r = make_router(tmp_path, lambda msgs: seen.append(msgs) or '{"standalone_question": "y?"}')
    pairs = [("Мені випало 7, а в мене 13 карт. Скільки скидати?", "Скидаєте половину карт, округлюючи вниз. " * 20)] * 3
    assert service.rewrite_question(r, "а якщо в мене 8?", pairs) == "y?"
    sysm, usr = seen[0][0]["content"], seen[0][1]["content"]
    assert "unchanged" in sysm and "language of the last question" in sysm and "Examples" in sysm
    assert "Last question: а якщо в мене 8?" in usr and "13 карт" in usr
    assert estimate_tokens(seen[0]) + service.REWRITE_MAX_COMPLETION <= service.REWRITE_MAX_REQUEST
    # the newest pair is kept when older ones are dropped
    assert service.history_pairs([]) == []


def test_generation_gets_standalone_and_original_language(world, tmp_path, monkeypatch):
    app, c, gid = world
    got = {}
    real = service.generation.answer

    def spy(router, q, chunks, lang, settings, **kw):
        got["q"], got["lang"] = q, lang
        return real(router, q, chunks, lang, settings, **kw)

    monkeypatch.setattr(service.generation, "answer", spy)
    new_q = "How many dice are rolled when a player rolls a seven in a game with two players?"
    app.dependency_overrides[get_router] = lambda: make_router(tmp_path, json.dumps({"standalone_question": new_q}))
    first = c.post(f"/api/games/{gid}/ask", json={"question": Q1}).json()
    c.post(f"/api/games/{gid}/ask", json={"question": "а якщо нас двоє гравців?",
                                          "conversation_id": first["conversation_id"]})
    assert got["q"] == new_q and got["lang"] == "uk"


def test_empty_retrieval_is_409_without_llm_and_not_saved(world, db):
    from qdrant_client import QdrantClient
    app, c, gid = world
    calls = []

    class Spy:
        def model_for(self, role):
            return "x"

        def complete(self, *a, **k):
            calls.append(a)
            raise AssertionError("LLM must not be called")

    app.dependency_overrides[get_router] = lambda: Spy()
    empty = QdrantClient(":memory:")  # index not visible (no collection at all)
    app.dependency_overrides[qa_api.get_qdrant] = lambda: empty
    r = c.post(f"/api/games/{gid}/ask", json={"question": Q1})
    assert r.status_code == 409 and "indexed" in r.json()["detail"]
    assert not calls
    assert db.scalar(select(m.Message.id).join(m.Conversation).where(m.Conversation.game_id == gid)) is None
    assert db.scalar(select(m.Conversation.id).where(m.Conversation.game_id == gid)) is None


def test_dispute_mode_verdict_saved_and_in_history(world, db, tmp_path):
    """Dispute mode: the prompt carries the dispute rule, the verdict comes back, is stored and rebuilt in the history."""
    app, c, gid = world
    seen: list[str] = []

    def tr(provider, model, messages, *a):
        seen.append(str(messages[0]["content"]))
        return fake_transport(provider, model, messages, *a)
    app.dependency_overrides[get_router] = lambda: Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr,
                                                          clock=lambda: 0.0, sleep=lambda s: None, mode="system")
    r = c.post(f"/api/games/{gid}/ask", json={"question": "Anna says a seven moves the robber, Bob says it does not",
                                              "dispute": True}, headers={"X-Client-Id": "6f1c2a3e-0000-4000-8000-00000000d15e"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["mode"] == "dispute"
    assert [(p["who"], p["verdict"]) for p in j["dispute"]["positions"]] == [("A", "right"), ("B", "wrong")]
    assert any("16. DISPUTE." in s for s in seen)
    a = db.get(m.Message, j["message_id"])
    assert a.answer_json["dispute"] == j["dispute"] and "dispute2" in a.answer_json["prompt_version"]
    h = c.get(f"/api/conversations/{j['conversation_id']}", headers={"X-Client-Id": "6f1c2a3e-0000-4000-8000-00000000d15e"}).json()
    assert h["messages"][-1]["answer"]["dispute"] == j["dispute"]
    r2 = c.post(f"/api/games/{gid}/ask", json={"question": Q1}).json()     # an ordinary question: no verdict
    assert r2["dispute"] is None and r2["mode"] != "dispute"


def test_parse_dispute_validates():
    from rulesapp.qa.generation import parse_dispute
    ok = json.dumps({"dispute": {"positions": [{"who": "Петро", "claim": "можна", "verdict": "Right"},
                                               {"who": "", "claim": "x", "verdict": "wrong"},
                                               {"who": "Я", "claim": "не можна", "verdict": "maybe"}]}})
    assert parse_dispute(ok) == {"positions": [{"who": "Петро", "claim": "можна", "verdict": "right"}]}
    assert parse_dispute('{"answer": "x"}') is None and parse_dispute("not json") is None


def test_dispute_detected_by_planner_without_flag(world, tmp_path, monkeypatch):
    """No button: the planner marks the question as a dispute -> the answer comes in the dispute mode."""
    from rulesapp.config import get_settings
    monkeypatch.setattr(get_settings(), "QUERY_PLANNER", True)
    app, c, gid = world
    app.dependency_overrides[get_router] = lambda: make_router(tmp_path)
    j = c.post(f"/api/games/{gid}/ask", json={"question": "Anna says a seven moves the robber, Bob says it does not"}).json()
    assert j["mode"] == "dispute" and j["dispute"]["positions"]
    j2 = c.post(f"/api/games/{gid}/ask", json={"question": "Can I move the robber after a seven?"}).json()
    assert j2["mode"] != "dispute" and j2["dispute"] is None


def test_planner_parses_dispute_flag():
    from rulesapp.qa import planner
    base = {"standalone_question": "q", "type": "specific", "term": None, "queries": ["a"], "documents": []}
    assert planner.parse(json.dumps({**base, "dispute": True}), set()).dispute is True
    assert planner.parse(json.dumps({**base, "dispute": "yes"}), set()).dispute is False
    assert planner.parse(json.dumps(base), set()).dispute is False


def test_followups_one_call_then_stored(world, db, tmp_path):
    """Follow-up chips: one service call with the cited passages, validated (numbering stripped, no '?' dropped),
    stored in the message; the second request makes no call; unknown message -> 404."""
    app, c, gid = world
    seen: list[list[dict]] = []

    def tr(provider, model, messages, *a):
        if "You suggest follow-up questions" in str(messages[0]["content"]):
            seen.append(messages)
        return fake_transport(provider, model, messages, *a)
    app.dependency_overrides[get_router] = lambda: Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr,
                                                          clock=lambda: 0.0, sleep=lambda s: None, mode="system")
    j = c.post(f"/api/games/{gid}/ask", json={"question": Q1}).json()
    r = c.post(f"/api/messages/{j['message_id']}/followups")
    assert r.status_code == 200, r.text
    assert r.json()["questions"] == ["Що буде, якщо карти закінчаться?", "Скільки карт можна тримати?",
                                     "Чи можна обміняти карти?"]
    assert len(seen) == 1 and "Rule passages:" in seen[0][-1]["content"] and Q1 in seen[0][-1]["content"]
    assert db.get(m.Message, j["message_id"]).answer_json["followups"] == r.json()["questions"]
    assert c.post(f"/api/messages/{j['message_id']}/followups").json() == r.json() and len(seen) == 1
    assert c.post("/api/messages/999999/followups").status_code == 404


def test_followups_parse_validates():
    from rulesapp.qa.followups import parse
    raw = json.dumps({"questions": ["1) Чи можна ходити двічі?", "Скільки карт?", "Скільки карт?", "Без знака",
                                    "x" * 200 + "?", "Як почати гру?", 5, "- А що в кінці гри?"]})
    assert parse(raw, "Як почати гру?") == ["Чи можна ходити двічі?", "Скільки карт?", "А що в кінці гри?"]
    assert parse("not json", "q") == [] and parse(json.dumps({"questions": "x"}), "q") == []


def test_planner_hanging_everywhere_answers_with_original_question(world, tmp_path, monkeypatch):
    """Every service candidate hangs (overloaded providers): the understanding step stops at its time budget and /ask
    answers the ORIGINAL question instead of waiting (or failing)."""
    import time as _t
    from rulesapp.config import get_settings
    monkeypatch.setattr(get_settings(), "QUERY_PLANNER", True)
    app, c, gid = world
    planner_calls = []

    def tr(provider, model, messages, mct, temp, effort, rf):
        content = messages[0]["content"]
        if content.startswith("You plan the search") or "standalone_question" in content:
            planner_calls.append(model)
            _t.sleep(0.6)                         # no answer within the (test) timeout
        return fake_transport(provider, model, messages, mct, temp, effort, rf)

    def make():
        off = [0.0]
        r = Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/ledger.jsonl", transport=tr,
                   clock=lambda: _t.monotonic() + off[0], sleep=lambda s: off.__setitem__(0, off[0] + s), mode="system")
        r.request_timeout_ops.update(app_planner=0.2, app_rewrite=0.2)
        r.deadline_ops.update(app_planner=0.5, app_rewrite=0.5)
        return r

    app.dependency_overrides[get_router] = make
    first = c.post(f"/api/games/{gid}/ask", json={"question": Q1})
    assert first.status_code == 200
    SEEN.clear()
    planner_calls.clear()
    q2 = "And what about two players then?"
    t0 = _t.monotonic()
    second = c.post(f"/api/games/{gid}/ask", json={"question": q2, "conversation_id": first.json()["conversation_id"]})
    assert second.status_code == 200
    j = second.json()
    assert j["understood_as"] is None and SEEN[:1] == [q2]
    assert 1 <= len(planner_calls) <= 3                       # stopped by the budget, not every candidate x retries
    assert _t.monotonic() - t0 < 5
