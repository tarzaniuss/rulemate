"""Own covers (page of the PDF / uploaded image) and renaming from the library card menu. No LLM, no network."""
import io

from PIL import Image
from fastapi.testclient import TestClient
from sqlalchemy import select

from rulesapp import models as m
from rulesapp.config import get_settings
from rulesapp.games import covers
from rulesapp.main import create_app

from conftest import signed_in_client
from test_ingest import _pdf_bytes
from test_library import client, db, mk_game, up  # noqa: F401  (fixtures)


def _img(fmt="PNG", size=(40, 60), mode="RGB") -> bytes:
    b = io.BytesIO()
    Image.new(mode, size, (200, 30, 30) if mode == "RGB" else (200, 30, 30, 128)).save(b, fmt)
    return b.getvalue()


def _item(c, gid):
    return next(i for i in c.get("/api/games").json() if i["game_id"] == gid)


def _admin(db, app):
    c = signed_in_client(app, "admin")
    uid = c.get("/api/auth/me").json()["id"]
    db.get(m.User, uid).is_admin = True
    db.commit()
    return c


def _upload_cover(c, gid, data, name="c.png"):
    return c.post(f"/api/games/{gid}/cover/image", files={"file": (name, io.BytesIO(data), "image/png")})


def test_uploaded_game_gets_page_one_cover(db, client):
    gid = up(client, _pdf_bytes(3, True)).json()["game_id"]
    item, card = _item(client, gid), client.get(f"/api/games/{gid}").json()
    assert item["cover_source"] == card["cover_source"] == "pdf"
    assert item["cover_url"].startswith(f"/api/games/{gid}/cover?v=") and item["cover_thumb_url"] == item["cover_url"]
    assert item["can_edit"] and card["can_edit"]
    r = client.get(item["cover_url"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content[:3] == b"\xff\xd8\xff"
    assert "private" in r.headers["cache-control"]
    doc = db.get(m.Game, gid).base_document_id
    assert (get_settings().DATA_DIR / "page_cache" / doc / "1@cover.jpg").is_file()      # rendered once, cached
    assert client.get(item["cover_url"], headers={"if-none-match": r.headers["etag"]}).status_code == 304


def test_choose_page_and_reset(db, client):
    gid = up(client, _pdf_bytes(3, True)).json()["game_id"]
    first = _item(client, gid)["cover_url"]
    r = client.put(f"/api/games/{gid}/cover", json={"page": 3})
    assert r.status_code == 200 and r.json()["cover_source"] == "pdf" and r.json()["cover_url"] != first
    assert db.get(m.Game, gid).cover == "page:3"
    assert client.get(r.json()["cover_url"]).status_code == 200
    assert client.put(f"/api/games/{gid}/cover", json={"page": 4}).status_code == 422
    assert client.put(f"/api/games/{gid}/cover", json={"page": 0}).status_code == 422
    r = client.delete(f"/api/games/{gid}/cover")
    assert r.status_code == 200 and r.json()["cover_url"] == first
    db.expire_all()
    assert db.get(m.Game, gid).cover is None


def test_upload_image_validated_and_reencoded(db, client):
    gid = up(client, _pdf_bytes(2, True)).json()["game_id"]
    for data, ok in ((_img("PNG", mode="RGBA"), True), (_img("JPEG"), True), (_img("WEBP"), True)):
        r = _upload_cover(client, gid, data)
        assert r.status_code == 200, r.text
        assert r.json()["cover_source"] == "upload"
        img = client.get(r.json()["cover_url"])
        assert img.status_code == 200 and img.content[:3] == b"\xff\xd8\xff"      # stored as JPEG
    files = list(covers.cover_dir(gid).iterdir())
    assert len(files) == 1                                                       # older uploads removed
    assert _upload_cover(client, gid, b"%PDF-1.4 not an image").status_code == 415
    assert _upload_cover(client, gid, _img("GIF")).status_code == 415
    assert _upload_cover(client, gid, b"\x89PNG\r\n\x1a\n" + b"0" * 100).status_code == 422   # broken
    assert _upload_cover(client, gid, b"").status_code == 400
    big = b"\xff\xd8\xff" + b"0" * (covers.MAX_IMAGE_BYTES + 10)
    assert _upload_cover(client, gid, big).status_code == 413
    assert _upload_cover(client, gid, _img("PNG", size=(8, 8))).status_code == 422
    assert db.get(m.Game, gid).cover.startswith("upload:")                       # failures keep the last good one
    client.delete(f"/api/games/{gid}/cover")
    assert not any(covers.cover_dir(gid).iterdir())


def test_bgg_cover_kept_unless_chosen(db, client):
    gid = up(client, _pdf_bytes(2, True)).json()["game_id"]
    db.add(m.GameExternal(game_id=gid, bgg_id=1, status=m.ExternalStatus.auto, image_url="https://bgg/i.jpg",
                          thumbnail_url="https://bgg/t.jpg"))
    db.commit()
    item = _item(client, gid)
    assert item["cover_url"] == "https://bgg/i.jpg" and item["cover_source"] == "bgg"
    assert client.get(f"/api/games/{gid}/cover").status_code == 404           # no own cover
    client.put(f"/api/games/{gid}/cover", json={"page": 2})
    item = _item(client, gid)
    assert item["cover_source"] == "pdf" and item["bgg_url"]                     # facts and BGG link stay
    client.delete(f"/api/games/{gid}/cover")
    assert _item(client, gid)["cover_url"] == "https://bgg/i.jpg"
    row = db.scalars(select(m.GameExternal).where(m.GameExternal.game_id == gid)).one()
    db.refresh(row)
    assert row.image_url == "https://bgg/i.jpg"                                  # the match itself is never touched


def test_catalogue_game_without_bgg_has_no_auto_cover(db, client):
    g = mk_game(db, "tlib-cat", "TLib Catalogue", m.GameStatus.ready, pages=3)
    item = _item(client, g.id)
    assert item["cover_url"] is None and item["cover_source"] is None and not item["can_edit"]


def test_rename(db, client):
    gid = up(client, _pdf_bytes(1, True)).json()["game_id"]
    r = client.patch(f"/api/games/{gid}", json={"title": "  Моя   гра  "})
    assert r.status_code == 200 and r.json()["title"] == "Моя гра"
    assert client.get(f"/api/games/{gid}").json()["title"] == "Моя гра"
    assert client.patch(f"/api/games/{gid}", json={"title": "   "}).status_code == 422
    assert client.patch(f"/api/games/{gid}", json={"title": "x" * 121}).status_code == 422
    assert client.patch(f"/api/games/{gid}", json={"title": "x" * 120}).status_code == 200


def test_permissions(db, client):
    app = client.app
    gid = up(client, _pdf_bytes(2, True)).json()["game_id"]
    cover = _item(client, gid)["cover_url"]
    other, guest = signed_in_client(app, "other"), TestClient(app)
    # a private game of another user does not exist for them
    for c, code in ((other, 404), (guest, 404)):
        assert c.get(cover).status_code == code
        assert c.patch(f"/api/games/{gid}", json={"title": "x"}).status_code in (401, 404)
        assert c.put(f"/api/games/{gid}/cover", json={"page": 1}).status_code in (401, 404)
        assert _upload_cover(c, gid, _img()).status_code in (401, 404)
        assert c.delete(f"/api/games/{gid}/cover").status_code in (401, 404)
    # public now: everyone sees the cover, only the administrator changes it
    admin = _admin(db, app)
    assert admin.post(f"/api/games/{gid}/publish", json={"public": True}).status_code == 200
    assert guest.get(cover).status_code == 200
    assert not _item(other, gid)["can_edit"] and not _item(client, gid)["can_edit"]
    assert other.patch(f"/api/games/{gid}", json={"title": "x"}).status_code == 403
    assert client.put(f"/api/games/{gid}/cover", json={"page": 2}).status_code == 403
    assert guest.patch(f"/api/games/{gid}", json={"title": "x"}).status_code == 401
    assert _item(admin, gid)["can_edit"]
    assert admin.patch(f"/api/games/{gid}", json={"title": "Admin name"}).status_code == 200
    assert admin.put(f"/api/games/{gid}/cover", json={"page": 2}).status_code == 200
    # a catalogue game on a user's shelf is shared preparation: not editable by that user
    g = mk_game(db, "tlib-shared", "TLib Shared", m.GameStatus.ready, pages=3)
    g.is_public = False
    uid = client.get("/api/auth/me").json()["id"]
    db.add(m.UserGame(user_id=uid, game_id=g.id))
    db.commit()
    assert not _item(client, g.id)["can_edit"]
    assert client.patch(f"/api/games/{g.id}", json={"title": "x"}).status_code == 403


def test_delete_game_removes_cover_files(db, client):
    gid = up(client, _pdf_bytes(1, True)).json()["game_id"]
    assert _upload_cover(client, gid, _img()).status_code == 200
    assert covers.cover_dir(gid).is_dir()
    assert client.delete(f"/api/games/{gid}").status_code == 204
    assert not covers.cover_dir(gid).exists()


def test_create_app_has_routes():
    paths = create_app().openapi()["paths"]
    assert {"get", "put", "delete"} <= set(paths["/api/games/{game_id}/cover"])
    assert "post" in paths["/api/games/{game_id}/cover/image"] and "patch" in paths["/api/games/{game_id}"]
