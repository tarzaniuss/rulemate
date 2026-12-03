"""History: X-Client-Id ownership, list/open/rename/delete, titles, payload reconstruction. Fake LLM, no network."""
import uuid
from types import SimpleNamespace

import pytest
from fastapi import Request

from rulesapp import models as m
from rulesapp.deps import current_user, get_router
from test_ask_api import P, Q1, db, make_router, world  # noqa: F401  (fixtures)

A, B = str(uuid.uuid4()), str(uuid.uuid4())


def hdr(c):
    return {"X-Client-Id": c}


@pytest.fixture()
def env(world, tmp_path):
    """Clients A and B are two signed-in users (history lists are for accounts only, DECISIONS 35); the header picks
    the user so the ownership checks below stay readable. test_users.py covers the real cookie sign-in."""
    app, c, gid = world
    app.dependency_overrides[get_router] = lambda: make_router(tmp_path)
    accounts = {A: SimpleNamespace(id=900001, is_admin=False), B: SimpleNamespace(id=900002, is_admin=False)}

    def signed_in(request: Request):
        return accounts.get(request.headers.get("X-Client-Id"))
    app.dependency_overrides[current_user] = signed_in
    return c, gid


def ask(c, gid, q=Q1, client=A, **kw):
    r = c.post(f"/api/games/{gid}/ask", json={"question": q, "document_ids": [P + "exp"], **kw},
               headers=hdr(client) if client else {})
    assert r.status_code == 200, r.text
    return r.json()


def test_bad_header_is_422(env):
    c, gid = env
    assert c.get(f"/api/games/{gid}/conversations", headers={"X-Client-Id": "nope"}).status_code == 422


def test_auto_title_list_and_rename(env):
    c, gid = env
    q = "  What happens   when a player rolls a seven on the dice, exactly and in detail please  "
    cid = ask(c, gid, q)["conversation_id"]
    lst = c.get(f"/api/games/{gid}/conversations", headers=hdr(A)).json()
    assert len(lst) == 1 and lst[0]["id"] == cid and lst[0]["message_count"] == 2
    assert lst[0]["title"] == " ".join(q.split())[:60].rstrip() and len(lst[0]["title"]) <= 60
    ask(c, gid, "Second question about robbers", conversation_id=cid)
    lst = c.get(f"/api/games/{gid}/conversations", headers=hdr(A)).json()
    assert lst[0]["message_count"] == 4 and lst[0]["last_question"] == "Second question about robbers"
    assert lst[0]["title"].startswith("What happens")           # title is not overwritten
    r = c.patch(f"/api/conversations/{cid}", json={"title": "My   title"}, headers=hdr(A))
    assert r.status_code == 200 and r.json()["title"] == "My title"
    assert c.get(f"/api/conversations/{cid}", headers=hdr(A)).json()["title"] == "My title"
    assert c.patch(f"/api/conversations/{cid}", json={"title": " "}, headers=hdr(A)).status_code == 422


def test_list_order_and_recent(env):
    c, gid = env
    first = ask(c, gid, "first question robbers")["conversation_id"]
    second = ask(c, gid, "second question dice")["conversation_id"]
    assert [x["id"] for x in c.get(f"/api/games/{gid}/conversations", headers=hdr(A)).json()] == [second, first]
    ask(c, gid, "again robbers", conversation_id=first)                 # bumps updated_at
    assert [x["id"] for x in c.get(f"/api/games/{gid}/conversations", headers=hdr(A)).json()] == [first, second]
    rec = c.get("/api/conversations?limit=1", headers=hdr(A)).json()
    assert len(rec) == 1 and rec[0]["id"] == first and rec[0]["game_id"] == gid and rec[0]["game_title"] == "T"
    assert rec[0]["last_question"] == "again robbers"


def test_ownership_404(env):
    c, gid = env
    cid = ask(c, gid)["conversation_id"]
    assert c.get(f"/api/games/{gid}/conversations", headers=hdr(B)).json() == []
    assert c.get("/api/conversations", headers=hdr(B)).json() == []
    for h in (hdr(B), {}):
        assert c.get(f"/api/conversations/{cid}", headers=h).status_code == 404
        assert c.patch(f"/api/conversations/{cid}", json={"title": "x"}, headers=h).status_code == 404
        assert c.delete(f"/api/conversations/{cid}", headers=h).status_code == 404
    body = {"question": Q1, "document_ids": [P + "exp"], "conversation_id": cid}
    assert c.post(f"/api/games/{gid}/ask", json=body, headers=hdr(B)).status_code == 404
    assert c.post(f"/api/games/{gid}/ask", json=body).status_code == 404      # owned conversation, no header
    assert c.get(f"/api/conversations/{cid}", headers=hdr(A)).status_code == 200


def test_soft_delete(env, db):
    c, gid = env
    cid = ask(c, gid)["conversation_id"]
    assert c.delete(f"/api/conversations/{cid}", headers=hdr(A)).status_code == 204
    assert c.get(f"/api/games/{gid}/conversations", headers=hdr(A)).json() == []
    assert c.get(f"/api/conversations/{cid}", headers=hdr(A)).status_code == 404
    assert c.delete(f"/api/conversations/{cid}", headers=hdr(A)).status_code == 404
    body = {"question": Q1, "document_ids": [P + "exp"], "conversation_id": cid}
    assert c.post(f"/api/games/{gid}/ask", json=body, headers=hdr(A)).status_code == 404
    db.expire_all()
    row = db.get(m.Conversation, cid)
    assert row is not None and row.deleted_at is not None              # soft: the row stays


def test_legacy_null_client(env, db):
    c, gid = env
    cid = ask(c, gid, client=None)["conversation_id"]
    db.expire_all()
    conv = db.get(m.Conversation, cid)
    assert conv.client_id is None and conv.title and conv.updated_at
    assert c.get(f"/api/games/{gid}/conversations", headers=hdr(A)).json() == []
    assert c.get(f"/api/conversations/{cid}", headers=hdr(A)).status_code == 404
    assert c.get(f"/api/conversations/{cid}").status_code == 404
    # as before: continuing by id still works with or without a header
    assert ask(c, gid, "more", conversation_id=cid, client=None)["conversation_id"] == cid
    assert ask(c, gid, "more again", conversation_id=cid, client=B)["conversation_id"] == cid


def test_reconstructed_payload_equals_ask(env):
    c, gid = env
    j = ask(c, gid, Q1)
    d = c.get(f"/api/conversations/{j['conversation_id']}", headers=hdr(A)).json()
    assert d["game_id"] == gid and [x["role"] for x in d["messages"]] == ["user", "assistant"]
    u, a = d["messages"]
    assert u["text"] == Q1 and u["answer"] is None
    got = a["answer"]
    for k in ("answer", "lang", "refusal", "citations", "understood_as", "hint", "continues", "citation_spans",
              "auto_documents", "simplified", "mode", "model", "provider", "fallback_used", "latency_s", "timings",
              "tokens", "message_id", "conversation_id"):
        assert got[k] == j[k], k
    assert j["citations"] and a["id"] == j["message_id"]
    assert j["citations"][0]["chunk_id"] and got["citations"][0]["chunk_id"] == j["citations"][0]["chunk_id"]


def test_old_rows_get_defaults(env, db):
    c, gid = env
    j = ask(c, gid)
    msg = db.get(m.Message, j["message_id"])
    msg.answer_json = {"citations": [{"document_id": "d", "page": 1, "quote": "q"}], "refusal": True}
    msg.tokens_json = None
    db.commit()
    a = c.get(f"/api/conversations/{j['conversation_id']}", headers=hdr(A)).json()["messages"][1]["answer"]
    assert a["refusal"] is True and a["hint"] is None and a["citation_spans"] == [] and a["timings"] is None
    assert a["tokens"] == {"prompt": 0, "completion": 0} and a["citations"][0]["chunk_id"] is None


def test_web_answer_is_rebuilt(env, db):
    c, gid = env
    j = ask(c, gid)
    cid = j["conversation_id"]
    src = {"title": "t", "url": "http://x", "domain": "x", "kind": "web", "verified": True}
    db.add(m.Message(conversation_id=cid, role=m.MessageRole.assistant, text="web text", lang="en",
                     answer_json={"web": True, "sources": [src], "refusal": False, "weak": True, "cached": False,
                                  "credits_used": 2, "web_for": j["message_id"], "citations": []},
                     model="mm", provider="pp"))
    db.commit()
    last = c.get(f"/api/conversations/{cid}", headers=hdr(A)).json()["messages"][-1]
    assert last["answer"] is None and last["web_for"] == j["message_id"]
    w = last["web_answer"]
    assert w["answer"] == "web text" and w["weak"] is True and w["credits_used"] == 2 and w["notice"]
    assert w["sources"][0]["url"] == "http://x"
