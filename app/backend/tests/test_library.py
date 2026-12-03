"""Game library: GET /api/games, POST /api/games/upload, DELETE /api/games/{id}. No LLM, fake embeddings."""
import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from rulesapp import models as m
from rulesapp.config import get_settings
from rulesapp.db import Base, get_engine
from rulesapp.games import library
from rulesapp.ingest import pipeline as ing
from rulesapp.main import create_app

from test_ingest import _pdf_bytes, fake_index  # noqa: F401  (fixture)


def _clean(s):
    s.execute(text("DELETE FROM games WHERE slug LIKE 'tlib-%'"))
    s.execute(text("DELETE FROM documents WHERE id LIKE 'tlib-%' OR id LIKE 't\\_lib\\_%'"))
    s.commit()


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "DATA_DIR", tmp_path)
    monkeypatch.setattr(get_settings(), "CONTENT_PREWARM", False)
    eng = get_engine()
    Base.metadata.create_all(eng)
    with Session(eng, expire_on_commit=False) as s:
        _clean(s)
        yield s
        s.rollback()
        _clean(s)


@pytest.fixture()
def client(db):
    from conftest import signed_in_client
    return signed_in_client(create_app())     # adding games needs an account (DECISIONS 35)


def up(client, data, name="tlib_Test_Game.pdf", title=None):
    return client.post("/api/games/upload", files={"file": (name, io.BytesIO(data), "application/pdf")},
                       data={"title": title} if title else {})


def mk_game(db, slug, title, status, pages=None, src="http://x"):
    d = m.Document(id=f"t_lib_{slug}", title=title, source_url=src, pages=pages)
    g = m.Game(slug=slug, title=title, status=status, base_document_id=d.id)
    db.add(d)
    db.flush()
    db.add(g)
    db.flush()
    db.add(m.GameDocument(game_id=g.id, document_id=d.id, role=m.DocRole.base))
    db.commit()
    return g


def test_list_sorted_ready_first_then_title(db, client):
    mk_game(db, "tlib-b", "TLib Beta", m.GameStatus.ready, pages=10)
    mk_game(db, "tlib-z", "TLib Zeta", m.GameStatus.preparing)
    mk_game(db, "tlib-a", "TLib alpha", m.GameStatus.failed)
    mk_game(db, "tlib-c", "TLib Gamma", m.GameStatus.ready, pages=5)
    items = [i for i in client.get("/api/games").json() if i["slug"].startswith("tlib-")]
    assert [i["slug"] for i in items] == ["tlib-b", "tlib-c", "tlib-a", "tlib-z"]
    b = items[0]
    assert b["documents_count"] == 1 and b["pages_total"] == 10 and b["is_custom"] is False and b["created_at"]
    assert set(b) == {"game_id", "slug", "title", "status", "documents_count", "pages_total", "created_at", "is_custom", "understanding", "is_public", "can_edit"} | {"cover_url", "cover_source", "cover_thumb_url", "min_players", "max_players", "playing_time", "min_age", "bgg_url", "bgg_status"}


def test_upload_valid_creates_records_and_job(db, client):
    data = _pdf_bytes(2, True)
    r = up(client, data)
    assert r.status_code == 200
    gid, jid = r.json()["game_id"], r.json()["job_id"]
    g = db.get(m.Game, gid)
    assert g.title == "tlib Test Game" and g.slug == "tlib-test-game" and library.is_custom(g)
    d = g.base_document
    assert d.source_url == "local:upload" and d.kind == m.DocKind.standalone and d.classified_by == "user"
    assert d.id.startswith("tlib-test-game-") and d.language == "en"
    assert (get_settings().DATA_DIR / "pdfs" / f"{d.id}.pdf").read_bytes() == data
    assert db.get(m.GameDocument, (gid, d.id)).role == m.DocRole.base
    job = db.get(m.Job, jid)
    assert job.type == m.JobType.prepare_game and job.game_id == gid
    item = next(i for i in client.get("/api/games").json() if i["game_id"] == gid)
    assert item["is_custom"] is True


def test_upload_custom_title(db, client):
    r = up(client, _pdf_bytes(1, True), title="  TLib My Title ")
    assert db.get(m.Game, r.json()["game_id"]).title == "TLib My Title"


def test_upload_rejects(db, client, monkeypatch):
    assert up(client, _pdf_bytes(1, True), name="a.txt").status_code == 400
    assert up(client, b"").status_code == 400
    assert up(client, b"<html>not a pdf</html>").status_code == 400
    assert up(client, b"%PDF-1.4 garbage").status_code == 400  # header ok, unreadable
    monkeypatch.setattr(library, "MAX_BYTES", 1000)
    assert up(client, _pdf_bytes(3, True)).status_code == 413
    assert db.scalars(select(m.Game).where(m.Game.slug.like("tlib-%"))).first() is None


def test_upload_duplicate_returns_same_game(db, client):
    data = _pdf_bytes(1, True)
    a = up(client, data).json()
    b = up(client, data, name="tlib_other_name.pdf").json()
    assert a["game_id"] == b["game_id"] and a["job_id"] == b["job_id"]
    assert len(db.scalars(select(m.Game).where(m.Game.slug.like("tlib-%"))).all()) == 1


def test_same_title_other_file_gets_unique_slug(db, client):
    a = up(client, _pdf_bytes(1, True), title="TLib Same").json()
    b = up(client, _pdf_bytes(2, True), title="TLib Same").json()
    assert a["game_id"] != b["game_id"]
    assert db.get(m.Game, b["game_id"]).slug.startswith("tlib-same-")


def test_local_document_is_never_downloaded(db, tmp_path, monkeypatch):
    def boom(url):
        raise AssertionError("network")
    monkeypatch.setattr(ing, "fetch_pdf", boom)
    db.add(m.Document(id="t_lib_doc", title="x", source_url="local:upload"))
    db.commit()
    with pytest.raises(ValueError, match="missing"):
        ing.download_document(db.get(m.Document, "t_lib_doc"))
    p = ing.pdf_path("t_lib_doc")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(_pdf_bytes(1, True))
    path, sha, downloaded = ing.download_document(db.get(m.Document, "t_lib_doc"))
    assert path == p and len(sha) == 64 and downloaded is False


class Ctx:
    def __init__(self, gid):
        self.game_id, self.params, self.job_id = gid, {"method": "structural"}, "j"
        self.steps = []

    def report(self, p, s=None):
        self.steps.append((p, s))


def test_ingest_upload_to_ready_then_delete(db, client, monkeypatch, fake_index):
    from qdrant_client import models as qm
    from rulesapp.ingest import indexer as ix
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: (_ for _ in ()).throw(AssertionError("network")))
    gid = up(client, _pdf_bytes(3, True)).json()["game_id"]
    doc_id = db.get(m.Game, gid).base_document_id
    ing.prepare_game_handler(Ctx(gid))
    db.expire_all()
    g = db.get(m.Game, gid)
    assert g.status == m.GameStatus.ready and g.base_document.status == m.DocStatus.ready
    assert g.base_document.pages == 3
    cl = ix.get_client()
    flt = qm.Filter(must=[qm.FieldCondition(key="document_id", match=qm.MatchValue(value=doc_id))])
    assert cl.count(fake_index.name, count_filter=flt, exact=True).count > 0
    assert client.delete(f"/api/games/{gid}").status_code == 204
    db.expire_all()
    assert db.get(m.Game, gid) is None and db.get(m.Document, doc_id) is None
    assert db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc_id)).first() is None
    assert cl.count(fake_index.name, count_filter=flt, exact=True).count == 0
    assert not (get_settings().DATA_DIR / "pdfs" / f"{doc_id}.pdf").exists()
    assert client.delete(f"/api/games/{gid}").status_code == 404


def test_scan_upload_fails_with_explanation(db, client, fake_index):
    gid = up(client, _pdf_bytes(3, False)).json()["game_id"]
    with pytest.raises(RuntimeError, match="unsupported_scan"):
        ing.prepare_game_handler(Ctx(gid))
    db.expire_all()
    assert db.get(m.Game, gid).status == m.GameStatus.failed
    assert db.get(m.Game, gid).base_document.status == m.DocStatus.unsupported_scan


def test_delete_non_custom_is_403(db, client):
    g = mk_game(db, "tlib-pilot", "TLib Pilot", m.GameStatus.ready)
    assert client.delete(f"/api/games/{g.id}").status_code == 403
    assert db.get(m.Game, g.id) is not None


def test_understanding_status_in_list_and_card(db, client):
    from rulesapp.jobs import service as jobs
    g = mk_game(db, "tlib-u", "TLib Understanding", m.GameStatus.ready, pages=3)

    def und():
        item = next(i for i in client.get("/api/games").json() if i["game_id"] == g.id)
        card = client.get(f"/api/games/{g.id}").json()
        assert item["understanding"] == card["understanding"]
        return card["understanding"]

    assert und() == {"status": "missing", "progress": None}
    j = jobs.create_job(db, "content", g.id, {"kind": "understanding", "lang": "uk"})
    jobs.update_progress(db, j.id, 42, "understanding: contexts")
    assert und() == {"status": "building", "progress": 42}
    db.get(m.Job, j.id).status = m.JobState.failed
    db.commit()
    assert und()["status"] == "failed"
