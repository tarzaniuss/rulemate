import fitz
import pytest
from fastapi.testclient import TestClient

from rulesapp.config import get_settings
from rulesapp.main import create_app
from rulesapp import schemas_api as S


@pytest.fixture
def client(tmp_path, monkeypatch):
    from rulesapp.db import Base, get_engine
    Base.metadata.create_all(get_engine())        # documents are checked for visibility (accounts, DECISIONS 35)
    monkeypatch.setattr(get_settings(), "DATA_DIR", tmp_path)
    (tmp_path / "pdfs").mkdir()
    doc = fitz.open()
    pg = doc.new_page()
    pg.insert_text((72, 100), "Each player draws 5 cards at the start.", fontsize=11)
    pg.insert_text((72, 130), "Keep up to 5 bird cards and discard", fontsize=11)
    pg.insert_text((72, 145), "the others. For each bird you keep.", fontsize=11)
    doc.new_page().insert_text((72, 100), "Second page", fontsize=11)
    doc.save(tmp_path / "pdfs" / "demo.pdf")
    (tmp_path / "secret.pdf").write_bytes(b"%PDF-secret")
    return TestClient(create_app())


def test_pdf_ok_and_range(client):
    r = client.get("/api/documents/demo/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    r2 = client.get("/api/documents/demo/pdf", headers={"Range": "bytes=0-9"})
    assert r2.status_code == 206 and r2.content == r.content[:10]


@pytest.mark.parametrize("bad", ["missing", "..%2Fsecret", "%2E%2E%2Fsecret", "a%5Cb", "..", "secret"])
def test_pdf_404_and_unsafe(client, bad):
    assert client.get(f"/api/documents/{bad}/pdf").status_code in (404,)


def test_highlight_found(client):
    h = S.HighlightResponse.model_validate(
        client.get("/api/documents/demo/highlight", params={"page": 1, "quote": "draws 5 cards"}).json())
    assert h.page == 1 and len(h.rects) == 1 and h.rects[0].x1 > h.rects[0].x0
    assert h.page_size[0] > 0


def test_highlight_across_line_break_and_case(client):
    q = "Keep up to 5 bird cards and discard the others. For each bird you keep"
    h = client.get("/api/documents/demo/highlight", params={"page": 1, "quote": q}).json()
    assert len(h["rects"]) == 2
    h = client.get("/api/documents/demo/highlight", params={"page": 1, "quote": "KEEP up to 5 bird\ncards, and discard"}).json()
    assert len(h["rects"]) >= 1


def test_highlight_not_found_and_range(client):
    r = client.get("/api/documents/demo/highlight", params={"page": 1, "quote": "nothing like this anywhere"})
    assert r.status_code == 200 and r.json()["rects"] == []
    assert client.get("/api/documents/demo/highlight", params={"page": 9, "quote": "x"}).status_code == 404
    assert client.get("/api/documents/nope/highlight", params={"page": 1, "quote": "x"}).status_code == 404


def test_page_image_jpeg_cached_and_etag(client, tmp_path):
    from rulesapp.pdf import api as pa
    r = client.get("/api/documents/demo/page-image", params={"page": 1, "scale": 1.6})
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content[:2] == b"\xff\xd8"
    assert "max-age" in r.headers["cache-control"] and r.headers["etag"]
    f = tmp_path / "page_cache" / "demo" / "1@1.6.jpg"
    assert f.is_file()
    n, m = pa._render_count, f.stat().st_mtime_ns
    r2 = client.get("/api/documents/demo/page-image", params={"page": 1, "scale": 1.6})
    assert r2.content == r.content and pa._render_count == n and f.stat().st_mtime_ns == m
    r3 = client.get("/api/documents/demo/page-image", params={"page": 1, "scale": 1.6},
                    headers={"If-None-Match": r.headers["etag"]})
    assert r3.status_code == 304
    # scale rounds to 0.2 steps
    client.get("/api/documents/demo/page-image", params={"page": 2, "scale": 1.75})
    assert (tmp_path / "page_cache" / "demo" / "2@1.8.jpg").is_file()


def test_page_image_errors(client):
    assert client.get("/api/documents/demo/page-image", params={"page": 9}).status_code == 404
    assert client.get("/api/documents/demo/page-image", params={"page": 0}).status_code == 422
    assert client.get("/api/documents/demo/page-image", params={"page": 1, "scale": 5}).status_code == 422
    assert client.get("/api/documents/demo/page-image", params={"page": 1, "scale": 0.5}).status_code == 422
    for bad in ["missing", "..%2Fsecret", "a%5Cb", "secret"]:
        assert client.get(f"/api/documents/{bad}/page-image", params={"page": 1}).status_code == 404


def test_page_image_concurrent_renders_once(client):
    from concurrent.futures import ThreadPoolExecutor
    from rulesapp.pdf import api as pa
    n = pa._render_count
    with ThreadPoolExecutor(6) as ex:
        rs = list(ex.map(lambda _: client.get("/api/documents/demo/page-image", params={"page": 2, "scale": 2.0}), range(6)))
    assert all(r.status_code == 200 for r in rs) and pa._render_count == n + 1


def test_is_heavy(client, tmp_path, monkeypatch):
    from rulesapp.pdf import api as pa
    assert pa.is_heavy("demo") is False and pa.is_heavy("nope") is False
    monkeypatch.setattr(pa, "HEAVY_BYTES", 100)
    assert pa.is_heavy("demo") is True


def test_page_thumb_small_cached_and_errors(client, tmp_path):
    r = client.get("/api/documents/demo/page-thumb", params={"page": 2})
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    pix = fitz.Pixmap(r.content)
    assert 100 <= pix.width <= 200                      # a small picture, not a full page render
    assert (tmp_path / "page_cache" / "demo" / "2@thumb.jpg").is_file()
    assert client.get("/api/documents/demo/page-thumb", params={"page": 2},
                      headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    assert client.get("/api/documents/demo/page-thumb", params={"page": 9}).status_code == 404
    assert client.get("/api/documents/demo/page-thumb", params={"page": 0}).status_code == 422
    for bad in ["missing", "..%2Fsecret", "secret"]:
        assert client.get(f"/api/documents/{bad}/page-thumb", params={"page": 1}).status_code == 404
