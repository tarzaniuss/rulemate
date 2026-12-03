import json
from pathlib import Path

import pymupdf
import pytest
import hashlib

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from rulesapp import models as m
from rulesapp.config import REPO_ROOT, get_settings
from rulesapp.db import Base, get_engine
from rulesapp.ingest import pipeline as ing

CATAN_PDF = REPO_ROOT / "data" / "pdfs" / "catan.pdf"
PILOT = sorted((REPO_ROOT / "data" / "p8_chunks" / "structural").glob("catan_*.jsonl"))


@pytest.fixture()
def db():
    eng = get_engine()
    Base.metadata.create_all(eng)
    with Session(eng, expire_on_commit=False) as s:
        s.execute(text("DELETE FROM documents WHERE id LIKE 't_ing_%'"))
        s.commit()
        yield s
        s.rollback()
        s.execute(text("DELETE FROM documents WHERE id LIKE 't_ing_%'"))
        s.commit()


@pytest.fixture()
def datadir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "DATA_DIR", tmp_path)
    return tmp_path


def _pdf_bytes(pages: int, with_text: bool) -> bytes:
    d = pymupdf.open()
    for i in range(pages):
        p = d.new_page()
        if with_text:
            p.insert_text((72, 100), "Setup", fontsize=20)
            p.insert_text((72, 140), f"Each player takes five cards and places a pawn on page {i + 1}. " * 3,
                          fontsize=11)
    b = d.tobytes()
    d.close()
    return b


def _doc(db, id, url="http://x/a.pdf", sha=None):
    db.add(m.Document(id=id, title=id, source_url=url, sha256=sha))
    db.commit()


def test_download_skip_when_sha_matches(db, datadir, monkeypatch):
    data = _pdf_bytes(1, True)
    calls = []
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: calls.append(u) or data)
    _doc(db, "t_ing_text")
    doc = db.get(m.Document, "t_ing_text")
    p, sha, dl = ing.download_document(doc)
    assert dl and p == datadir / "pdfs" / "t_ing_text.pdf" and len(sha) == 64
    doc.sha256 = sha
    _, sha2, dl2 = ing.download_document(doc)
    assert not dl2 and sha2 == sha and len(calls) == 1
    doc.sha256 = "0" * 64  # mismatch -> re-download
    assert ing.download_document(doc)[2] and len(calls) == 2


def test_download_rejects_non_pdf(db, datadir, monkeypatch):
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: b"<html>")
    _doc(db, "t_ing_text")
    with pytest.raises(ValueError):
        ing.download_document(db.get(m.Document, "t_ing_text"))


def test_scan_is_unsupported(db, datadir, monkeypatch):
    monkeypatch.setattr(get_settings(), "OCR_ENABLED", False)
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: _pdf_bytes(3, False))
    _doc(db, "t_ing_scan")
    r = ing.ingest_document(db, "t_ing_scan", "structural")
    d = db.get(m.Document, "t_ing_scan")
    assert r["status"] == "unsupported_scan" and r["chunks"] == 0
    assert d.is_scan and d.status == m.DocStatus.unsupported_scan and d.pages == 3


def _scan_bytes(pages: int) -> bytes:
    """Image-only PDF: the text pages rendered to pictures (no text layer), same page size."""
    src, out = pymupdf.open("pdf", _pdf_bytes(pages, True)), pymupdf.open()
    for page in src:
        p = out.new_page(width=page.rect.width, height=page.rect.height)
        p.insert_image(p.rect, pixmap=page.get_pixmap(dpi=200))
    b = out.tobytes()
    src.close()
    out.close()
    return b


def test_scan_is_recognised_with_ocr(db, datadir, monkeypatch):
    from rulesapp.ingest import ocr
    if not ocr.available():
        pytest.skip("Tesseract language data is not installed")
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: _scan_bytes(2))
    _doc(db, "t_ing_ocr")
    r = ing.ingest_document(db, "t_ing_ocr", "structural")
    d = db.get(m.Document, "t_ing_ocr")
    assert r["status"] == "preparing" and r["chunks"] > 0
    assert d.is_scan and d.pages == 2 and d.language == "en"           # recognised scan: is_scan stays true
    assert (datadir / "pdfs" / "t_ing_ocr.scan.pdf").exists()          # the original scan is kept
    text = " ".join(db.scalars(select(m.Chunk.text).where(m.Chunk.document_id == "t_ing_ocr")))
    assert "Each player takes five cards" in text
    with pymupdf.open(str(datadir / "pdfs" / "t_ing_ocr.pdf")) as pdf:   # same page size as the scan
        assert round(pdf[0].rect.width) == 595 and round(pdf[0].rect.height) == 842
    r2 = ing.ingest_document(db, "t_ing_ocr", "structural")             # re-run: no second OCR, nothing re-parsed
    assert r2["skipped"] and db.get(m.Document, "t_ing_ocr").is_scan


def test_blank_scan_stays_unsupported_with_ocr(db, datadir, monkeypatch):
    from rulesapp.ingest import ocr
    if not ocr.available():
        pytest.skip("Tesseract language data is not installed")
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: _pdf_bytes(2, False))
    _doc(db, "t_ing_blank")
    r = ing.ingest_document(db, "t_ing_blank", "structural")
    assert r["status"] == "unsupported_scan" and db.get(m.Document, "t_ing_blank").status == m.DocStatus.unsupported_scan


def test_ingest_text_idempotent(db, datadir, monkeypatch):
    data = _pdf_bytes(2, True)
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: data)
    _doc(db, "t_ing_text")
    r1 = ing.ingest_document(db, "t_ing_text", "structural")
    assert r1["chunks"] > 0 and not r1["skipped"]
    ids1 = sorted(db.scalars(select(m.Chunk.id).where(m.Chunk.document_id == "t_ing_text")))
    r2 = ing.ingest_document(db, "t_ing_text", "structural")
    assert r2["skipped"] and r2["chunks"] == r1["chunks"]
    assert sorted(db.scalars(select(m.Chunk.id).where(m.Chunk.document_id == "t_ing_text"))) == ids1
    c = db.get(m.Chunk, ids1[0])
    assert c.method == "structural" and c.tokens > 0 and c.pages


def test_handler_reports_progress(db, datadir, monkeypatch, fake_index):
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: _pdf_bytes(1, True))
    _doc(db, "t_ing_text")
    steps = []

    class Ctx:
        game_id = None
        params = {"document_ids": ["t_ing_text"], "method": "structural"}

        def report(self, p, s=None):
            steps.append((p, s))

    ing.prepare_game_handler(Ctx())
    assert steps[0][0] == 0 and steps[-1] == (100, "ingest done")
    # every stage is reported on its own, in order (the preparation screen ticks them off)
    names = [s.split()[0] for _, s in steps]
    assert names == ["download", "parse", "index", "ingest"]
    assert steps[0][1] == "download t_ing_text (1/1)"
    assert db.scalars(select(m.Chunk).where(m.Chunk.document_id == "t_ing_text")).first() is not None


@pytest.fixture()
def fake_index(monkeypatch):
    """Fake encoder + dedicated test collection on the real Qdrant server (deleted afterwards)."""
    import uuid
    from rulesapp.ingest import indexer as ix
    name = f"app_chunks_test_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(ix, "collection_name", lambda method: name)
    calls = []
    monkeypatch.setattr(ix, "get_encoder", lambda: fake_encode(calls))
    yield type("F", (), {"name": name, "calls": calls})
    ix.get_client().delete_collection(name)


def fake_encode(calls):
    import numpy as np

    def enc(texts):
        calls.append(len(texts))
        out = np.zeros((len(texts), 1024), dtype=np.float32)
        for i, t in enumerate(texts):
            out[i, int(hashlib.sha256(t.encode()).hexdigest()[:6], 16) % 1024] = 1.0
        return out
    return enc


def test_index_no_recompute_and_game_status(db, datadir, monkeypatch, fake_index):
    from rulesapp.ingest import indexer as ix
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: _pdf_bytes(2, True))
    _doc(db, "t_ing_text")
    db.add(m.Game(slug="t-ing-game", title="T")); db.commit()
    g = db.scalar(select(m.Game).where(m.Game.slug == "t-ing-game"))
    try:
        db.add(m.GameDocument(game_id=g.id, document_id="t_ing_text")); db.commit()

        class Ctx:
            game_id = g.id
            params = {"method": "structural"}

            def report(self, p, s=None):
                pass

        ing.prepare_game_handler(Ctx())
        db.expire_all()
        n = db.scalar(select(func.count()).select_from(m.Chunk).where(m.Chunk.document_id == "t_ing_text"))
        assert n > 0 and sum(fake_index.calls) == n
        assert db.get(m.Document, "t_ing_text").status == m.DocStatus.ready
        assert db.get(m.Game, g.id).status == m.GameStatus.ready
        client = ix.get_client()
        assert client.count(fake_index.name).count == n
        pt = client.retrieve(fake_index.name, ids=[ix.point_id("t_ing_text:structural:0")])[0]
        assert pt.payload["game_ids"] == [g.id] and pt.payload["document_id"] == "t_ing_text"
        assert {"chunk_id", "pages", "section_path"} <= set(pt.payload)
        ing.prepare_game_handler(Ctx())  # second run: nothing re-encoded, nothing duplicated
        assert sum(fake_index.calls) == n and client.count(fake_index.name).count == n
        # changed text of one chunk -> only that one is re-encoded
        c = db.get(m.Chunk, "t_ing_text:structural:0")
        c.text += " extra words"; db.commit()
        r = ix.index_document(db, "t_ing_text", "structural", encode=fake_encode(fake_index.calls))
        assert r["encoded"] == 1 and r["existing"] == n - 1
    finally:
        db.execute(text("DELETE FROM games WHERE slug='t-ing-game'")); db.commit()


def test_game_ready_with_scan(db, datadir, monkeypatch, fake_index):
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: _pdf_bytes(3, False))
    _doc(db, "t_ing_scan")
    db.add(m.Game(slug="t-ing-game2", title="T")); db.commit()
    g = db.scalar(select(m.Game).where(m.Game.slug == "t-ing-game2"))
    try:
        db.add(m.GameDocument(game_id=g.id, document_id="t_ing_scan")); db.commit()

        class Ctx:
            game_id = g.id
            params = {}

            def report(self, p, s=None):
                pass

        ing.prepare_game_handler(Ctx())
        db.expire_all()
        assert db.get(m.Game, g.id).status == m.GameStatus.ready and not fake_index.calls
    finally:
        db.execute(text("DELETE FROM games WHERE slug='t-ing-game2'")); db.commit()


@pytest.mark.slow
@pytest.mark.skipif(not CATAN_PDF.exists(), reason="pilot data not available")
def test_catan_real_bge_m3_timing(db, datadir, monkeypatch, fake_index):
    import shutil, time
    from rulesapp.ingest import indexer as ix
    monkeypatch.setattr(ix, "get_encoder", ix.default_encoder)  # real model
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: (_ for _ in ()).throw(AssertionError("no download")))
    (datadir / "pdfs").mkdir()
    t = time.perf_counter(); shutil.copy(CATAN_PDF, datadir / "pdfs" / "t_ing_catan.pdf")
    reg = json.loads(next(l for l in (REPO_ROOT / "data" / "registry.jsonl").read_text(encoding="utf-8")
                          .splitlines() if '"id":"catan"' in l))
    _doc(db, "t_ing_catan", reg["source_url"], reg["sha256"])
    doc = db.get(m.Document, "t_ing_catan")
    T = {}
    t = time.perf_counter(); path, sha, _ = ing.download_document(doc); T["download"] = time.perf_counter() - t
    t = time.perf_counter(); ing.check_text_layer(path); T["scan_check"] = time.perf_counter() - t
    t = time.perf_counter(); chunks = ing.parse_and_chunk(path, "t_ing_catan", "structural"); T["parse+chunk"] = time.perf_counter() - t
    t = time.perf_counter(); ing.ingest_document(db, "t_ing_catan", "structural"); T["ingest_total_db"] = time.perf_counter() - t
    t = time.perf_counter(); ix.default_encoder(); T["model_load"] = time.perf_counter() - t
    t = time.perf_counter(); r = ix.index_document(db, "t_ing_catan", "structural"); T["embed+qdrant"] = time.perf_counter() - t
    t = time.perf_counter(); r2 = ix.index_document(db, "t_ing_catan", "structural"); T["rerun"] = time.perf_counter() - t
    assert r["encoded"] == len(chunks) == 59 and r2["encoded"] == 0
    out = REPO_ROOT / "reports" / "system" / "s1_prepare_timing.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"| {k} | {v:.2f} |" for k, v in T.items()]
    out.write_text(
        "# S1 fast stage timing (Catan, measured by test_catan_real_bge_m3_timing)\n\n"
        f"Device: {ix._default.get('device')}; bge-m3 fp16; chunks: {len(chunks)}; pages: {doc.pages}\n\n"
        "| stage | seconds |\n|---|---|\n" + "\n".join(lines) + "\n\n"
        "`ingest_total_db` repeats parse+chunk (+DB write), not additive; `embed+qdrant` = embedding all chunks "
        "+ upsert; `rerun` = presence check only (no encoding).\n", encoding="utf-8")


def test_registered_in_worker():
    from rulesapp.jobs.worker import HANDLERS
    assert HANDLERS["prepare_game"] is ing.prepare_game_handler


def test_default_method_from_config():
    assert ing.default_method() == "structural"


@pytest.mark.skipif(not CATAN_PDF.exists() or not PILOT, reason="pilot data not available")
def test_catan_identical_to_pilot(db, datadir, monkeypatch):
    import shutil
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: (_ for _ in ()).throw(AssertionError("no download")))
    (datadir / "pdfs").mkdir()
    shutil.copy(CATAN_PDF, datadir / "pdfs" / "t_ing_catan.pdf")  # copy goes to tmp, not into git
    reg = json.loads(next(l for l in (REPO_ROOT / "data" / "registry.jsonl").read_text(encoding="utf-8")
                          .splitlines() if '"id":"catan"' in l))
    _doc(db, "t_ing_catan", reg["source_url"], reg["sha256"])
    r = ing.ingest_document(db, "t_ing_catan", "structural")
    assert not r["downloaded"]
    pilot = [json.loads(x) for x in PILOT[0].read_text(encoding="utf-8").splitlines() if x.strip()]
    got = {int(c.id.rsplit(":", 1)[1]): c
           for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == "t_ing_catan"))}
    assert len(got) == len(pilot) == 59
    for p in pilot:
        i = int(p["id"].rsplit(":", 1)[1])
        assert got[i].id == f"t_ing_catan:structural:{i}"
        assert got[i].text == p["text"] and got[i].pages == p["pages"]


def test_ready_only_when_qdrant_count_matches(db, datadir, monkeypatch, fake_index):
    """Chunks in DB but points missing from Qdrant (interrupted indexing) -> no ready; a re-run completes it."""
    from rulesapp.ingest import indexer as ix
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: _pdf_bytes(2, True))
    _doc(db, "t_ing_text")
    db.add(m.Game(slug="t-ing-game3", title="T")); db.commit()
    g = db.scalar(select(m.Game).where(m.Game.slug == "t-ing-game3"))
    try:
        db.add(m.GameDocument(game_id=g.id, document_id="t_ing_text")); db.commit()

        class Ctx:
            game_id = g.id
            params = {"method": "structural"}

            def report(self, p, s=None):
                pass

        real = ix.index_document
        monkeypatch.setattr(ix, "index_document", lambda *a, **k: {"chunks": 0, "encoded": 0, "existing": 0})
        with pytest.raises(ing.IndexIncomplete):
            ing.prepare_game_handler(Ctx())
        db.expire_all()
        assert db.scalar(select(func.count()).select_from(m.Chunk).where(m.Chunk.document_id == "t_ing_text")) > 0
        assert db.get(m.Document, "t_ing_text").status != m.DocStatus.ready
        assert db.get(m.Game, g.id).status != m.GameStatus.ready
        monkeypatch.setattr(ix, "index_document", real)
        ing.prepare_game_handler(Ctx())  # restart after the interruption: completes consistently
        db.expire_all()
        assert db.get(m.Document, "t_ing_text").status == m.DocStatus.ready
        assert db.get(m.Game, g.id).status == m.GameStatus.ready
    finally:
        db.execute(text("DELETE FROM games WHERE slug='t-ing-game3'")); db.commit()


@pytest.fixture()
def scan_game(db, monkeypatch):
    from rulesapp.ingest import ocr
    monkeypatch.setattr(ocr, "available", lambda: True)
    g = m.Game(slug="t_ing_game", title="T Ing Game", status=m.GameStatus.ready)
    db.add(g)
    db.flush()
    for i, (st, kind) in enumerate([(m.DocStatus.unsupported_scan, m.DocKind.unknown),   # old scan, never recognised
                                    (m.DocStatus.unsupported_scan, m.DocKind.unknown),   # OCR ran (copy kept), no text
                                    (m.DocStatus.unsupported_scan, m.DocKind.other_game),
                                    (m.DocStatus.ready, m.DocKind.expansion)]):
        db.add(m.Document(id=f"t_ing_s{i}", title=f"s{i}", source_url="http://x/a.pdf", status=st, kind=kind,
                          is_scan=st == m.DocStatus.unsupported_scan))
        db.flush()
        db.add(m.GameDocument(game_id=g.id, document_id=f"t_ing_s{i}", role=m.DocRole.unknown))
    db.commit()
    yield g
    db.rollback()
    db.execute(text("DELETE FROM jobs WHERE game_id = :g"), {"g": g.id})
    db.execute(text("DELETE FROM game_documents WHERE game_id = :g"), {"g": g.id})
    db.execute(text("DELETE FROM games WHERE id = :g"), {"g": g.id})
    db.commit()


def test_old_scans_are_prepared_again_once_ocr_is_available(db, datadir, scan_game):
    (datadir / "pdfs").mkdir()
    (datadir / "pdfs" / "t_ing_s1.scan.pdf").write_bytes(b"%PDF")
    ids = ing.requeue_unrecognised_scans(db)
    jobs = db.scalars(select(m.Job).where(m.Job.game_id == scan_game.id)).all()
    assert [j.id for j in jobs] == ids and len(jobs) == 1
    assert jobs[0].type == m.JobType.prepare_game and jobs[0].params_json["document_ids"] == ["t_ing_s0"]
    assert ing.requeue_unrecognised_scans(db) == []          # a prepare job is already queued: no second one


def test_no_retry_without_ocr(db, datadir, scan_game, monkeypatch):
    from rulesapp.ingest import ocr
    monkeypatch.setattr(ocr, "available", lambda: False)
    assert ing.requeue_unrecognised_scans(db) == []


def test_recognised_scan_is_classified_after_ocr(db, scan_game):
    d = db.get(m.Document, "t_ing_s0")
    d.status, d.classified_by = m.DocStatus.ready, None      # recognised by OCR, classification found no text before
    db.commit()
    ing._classify_recognised(db, scan_game.id, ["t_ing_s0", "t_ing_s3"])
    job = db.scalars(select(m.Job).where(m.Job.game_id == scan_game.id)).one()
    assert job.type == m.JobType.classify and job.params_json["document_ids"] == ["t_ing_s0"]
    assert job.params_json["base_title"] == "T Ing Game"
