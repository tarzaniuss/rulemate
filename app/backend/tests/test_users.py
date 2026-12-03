"""Accounts (DECISIONS 35): register/login/logout, cookie session, private games, history moves into the account,
per-user state, console commands. Fake LLM, no network."""
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from rulesapp import models as m
from rulesapp.deps import get_router
from rulesapp.users import security
from rulesapp.users import service as users
from test_ask_api import P, Q1, db, make_router, world  # noqa: F401  (fixtures)

PW = "correct horse battery"


@pytest.fixture()
def env(world, db, tmp_path):
    app, c, gid = world
    app.dependency_overrides[get_router] = lambda: make_router(tmp_path)
    db.execute(text("DELETE FROM users WHERE email LIKE '%@t-users.test'"))
    db.commit()
    yield app, c, gid
    db.rollback()
    db.execute(text("DELETE FROM users WHERE email LIKE '%@t-users.test'"))
    db.commit()


def client(app):
    return TestClient(app)


def register(c, name="ann", **kw):
    r = c.post("/api/auth/register", json={"email": f"{name}@t-users.test", "password": PW, "name": name.title()}, **kw)
    assert r.status_code == 200, r.text
    return r.json()


def test_password_hash():
    h = security.hash_password(PW)
    assert h.startswith("scrypt$") and PW not in h
    assert security.verify_password(PW, h) and not security.verify_password(PW + "x", h)
    assert security.hash_password(PW) != h                     # salted
    assert not security.verify_password(PW, "garbage")


def test_register_login_logout(env):
    app, _, _ = env
    c = client(app)
    assert c.get("/api/auth/me").json() is None
    me = register(c)
    assert me["email"] == "ann@t-users.test" and me["name"] == "Ann" and not me["is_admin"]
    assert c.cookies.get("rm_session") and c.get("/api/auth/me").json()["id"] == me["id"]
    assert c.post("/api/auth/register", json={"email": "ANN@t-users.test", "password": PW}).status_code == 409
    assert c.post("/api/auth/register", json={"email": "bob@t-users.test", "password": "short"}).status_code == 422
    assert c.post("/api/auth/register", json={"email": "not-an-email", "password": PW}).status_code == 422
    assert c.post("/api/auth/logout").status_code == 204
    assert c.get("/api/auth/me").json() is None
    c2 = client(app)
    assert c2.post("/api/auth/login", json={"email": "ann@t-users.test", "password": "wrong pass"}).status_code == 401
    assert c2.post("/api/auth/login", json={"email": " Ann@T-users.test ", "password": PW}).status_code == 200
    assert c2.get("/api/auth/me").json()["id"] == me["id"]


def test_session_token_only_hashed(env, db):
    app, _, _ = env
    c = client(app)
    register(c)
    tok = c.cookies.get("rm_session")
    rows = db.scalars(select(m.UserSession.token_hash)).all()
    assert security.token_hash(tok) in rows and tok not in rows


def test_private_game_visibility(env, db):
    app, _, gid = env
    ann, bob, guest = client(app), client(app), client(app)
    register(ann, "ann")
    register(bob, "bob")
    g = db.get(m.Game, gid)
    users.add_to_shelf(db, users.authenticate(db, "ann@t-users.test", PW), g, new=True)   # Ann's own game
    assert not db.get(m.Game, gid).is_public
    mine = [x for x in ann.get("/api/games").json() if x["game_id"] == gid]
    assert len(mine) == 1 and mine[0]["is_public"] is False
    for c in (bob, guest):
        assert gid not in [x["game_id"] for x in c.get("/api/games").json()]
        assert c.get(f"/api/games/{gid}").status_code == 404
        assert c.get(f"/api/games/{gid}/content/overview").status_code == 404
        assert c.post(f"/api/games/{gid}/ask", json={"question": Q1}).status_code == 404
        assert c.get(f"/api/documents/{P}base/highlight?page=1&quote=rule").status_code == 404
    assert ann.get(f"/api/games/{gid}").status_code == 200
    # the administrator sees it and can move it into the common library
    adm = db.scalars(select(m.User).where(m.User.email == "bob@t-users.test")).one()
    assert bob.post(f"/api/games/{gid}/publish", json={"public": True}).status_code == 403
    adm.is_admin = True
    db.commit()
    assert bob.get(f"/api/games/{gid}").status_code == 200
    assert bob.post(f"/api/games/{gid}/publish", json={"public": True}).json() == {"game_id": gid, "is_public": True}
    assert guest.get(f"/api/games/{gid}").status_code == 200


def test_adding_games_needs_sign_in(env):
    app, c, _ = env
    assert c.post("/api/games", json={"api_id": "x"}).status_code == 401
    assert c.post("/api/games/upload", files={"file": ("a.pdf", b"%PDF-1.4", "application/pdf")}).status_code == 401
    assert c.delete("/api/games/1").status_code == 401


def test_remove_private_game_from_shelf(env, db):
    app, _, gid = env
    ann = client(app)
    register(ann)
    u = users.authenticate(db, "ann@t-users.test", PW)
    users.add_to_shelf(db, u, db.get(m.Game, gid), new=True)
    assert ann.delete(f"/api/games/{gid}").status_code == 204       # not uploaded: the prepared game stays
    assert db.get(m.Game, gid) is not None and not users.on_shelf(db, u, gid)
    assert ann.get(f"/api/games/{gid}").status_code == 404


def test_public_game_delete_admin_only(env):
    app, _, gid = env
    ann = client(app)
    register(ann)
    assert ann.delete(f"/api/games/{gid}").status_code == 403


def test_history_is_for_signed_in_users_and_moves_into_the_account(env):
    app, _, gid = env
    c = client(app)
    browser = {"X-Client-Id": str(uuid.uuid4())}
    r = c.post(f"/api/games/{gid}/ask", json={"question": Q1, "document_ids": [P + "exp"]}, headers=browser)
    cid = r.json()["conversation_id"]
    assert c.get(f"/api/conversations/{cid}", headers=browser).status_code == 200    # the current chat works
    assert c.get("/api/conversations", headers=browser).json() == []                 # but no history for guests
    register(c, headers=browser)                                                     # this browser's chats move in
    assert [x["id"] for x in c.get("/api/conversations", headers=browser).json()] == [cid]
    other = client(app)
    register(other, "bob")
    assert other.get(f"/api/conversations/{cid}").status_code == 404
    c.post("/api/auth/logout")
    assert c.get(f"/api/conversations/{cid}", headers=browser).status_code == 404    # now owned by the account


def test_user_state(env):
    app, c, _ = env
    assert c.get("/api/me/state").status_code == 401
    ann = client(app)
    register(ann)
    assert ann.put("/api/me/state/settings", json={"lang": "en", "theme": "dark"}).status_code == 204
    assert ann.put("/api/me/state/quiz:7", json={"v": 2, "levels": {"basic": {"best": 5}}}).status_code == 204
    assert ann.put("/api/me/state/quiz:7", json={"v": 2, "levels": {"basic": {"best": 6}}}).status_code == 204
    assert ann.put("/api/me/state/../etc", json=1).status_code in (404, 422)
    assert ann.put("/api/me/state/other", json=1).status_code == 422
    assert ann.put("/api/me/state/settings", json={"x": "y" * 70_000}).status_code == 413
    st = ann.get("/api/me/state").json()
    assert st == {"settings": {"lang": "en", "theme": "dark"}, "quiz:7": {"v": 2, "levels": {"basic": {"best": 6}}}}
    bob = client(app)
    register(bob, "bob")
    assert bob.get("/api/me/state").json() == {}


def test_cli_make_admin_and_reset(env, db, monkeypatch, capsys):
    from rulesapp.users.__main__ import main
    app, _, _ = env
    ann = client(app)
    register(ann)
    main(["make-admin", "ann@t-users.test"])
    db.expire_all()
    assert db.scalars(select(m.User).where(m.User.email == "ann@t-users.test")).one().is_admin
    monkeypatch.setattr("getpass.getpass", lambda *_: "a brand new password")
    main(["reset-password", "ann@t-users.test"])
    assert ann.get("/api/auth/me").json() is None                   # all sessions ended
    assert client(app).post("/api/auth/login", json={"email": "ann@t-users.test",
                                                     "password": "a brand new password"}).status_code == 200


def test_profile_rename_and_password_change(env):
    app, _, _ = env
    a, other = client(app), client(app)
    register(a, "pia")
    other.post("/api/auth/login", json={"email": "pia@t-users.test", "password": PW})
    assert other.get("/api/auth/me").json()["name"] == "Pia"
    # name
    assert a.patch("/api/me", json={"name": "  Пія   Ок "}).json()["name"] == "Пія Ок"
    assert a.patch("/api/me", json={"name": "   "}).status_code == 422
    assert client(app).patch("/api/me", json={"name": "x"}).status_code == 401
    # password: the current one is checked, the new one must be long enough
    assert a.post("/api/me/password", json={"current": "wrong one!", "new": "another long pass"}).status_code == 403
    assert a.post("/api/me/password", json={"current": PW, "new": "short"}).status_code == 422
    r = a.post("/api/me/password", json={"current": PW, "new": "another long pass"})
    assert r.status_code == 200 and r.json()["email"] == "pia@t-users.test"
    assert a.get("/api/auth/me").json()["name"] == "Пія Ок"          # this browser stays signed in
    assert other.get("/api/auth/me").json() is None                 # other browsers are signed out
    assert client(app).post("/api/auth/login", json={"email": "pia@t-users.test", "password": PW}).status_code == 401
    assert client(app).post("/api/auth/login", json={"email": "pia@t-users.test", "password": "another long pass"}).status_code == 200
