import hashlib
import json
import re

import numpy as np
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from rulesapp import models as m
from rulesapp.config import REPO_ROOT, get_settings
from rulesapp.db import Base, get_engine
from rulesapp.ingest import indexer as ix
from rulesapp.qa import retrieval as rv

P = "t_ret_"
SLUG = "t-ret-game"
DIM = 1024


def fake_embed(texts):
    out = np.zeros((len(texts), DIM), dtype=np.float32)
    for i, t in enumerate(texts):
        for w in re.findall(r"\w+", t.lower()):
            out[i, int(hashlib.md5(w.encode()).hexdigest(), 16) % DIM] += 1
    return out


def fake_rerank(q, texts):  # word overlap with the question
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
def qd():
    from qdrant_client import QdrantClient
    return QdrantClient(":memory:")


def build(db, qd, specs, chunk_text="{d} rule number {n} about robbers and dice"):
    """specs: list of (suffix, role, kind, lang). Each doc gets 4 chunks."""
    g = m.Game(slug=SLUG, title="T")
    db.add(g)
    db.flush()
    for suf, role, kind, lang in specs:
        did = P + suf
        db.add(m.Document(id=did, title=did, kind=kind, language=lang, status=m.DocStatus.ready))
        db.flush()
        db.add(m.GameDocument(game_id=g.id, document_id=did, role=role))
        for n in range(4):
            db.add(m.Chunk(id=f"{did}:structural:{n}", document_id=did, method="structural", pages=[n + 1],
                           section_path=f"S{n}", text=chunk_text.format(d=suf, n=n), tokens=100))
    if specs:
        g.base_document_id = P + specs[0][0]
    db.commit()
    for suf, *_ in specs:
        ix.index_document(db, P + suf, "structural", encode=fake_embed, client=qd)
    return g


SPECS = [("base", m.DocRole.base, m.DocKind.standalone, "en"),
         ("exp", m.DocRole.expansion, m.DocKind.expansion, "en"),
         ("app", m.DocRole.appendix, m.DocKind.appendix, "en"),
         ("comp", m.DocRole.compatible, m.DocKind.standalone_compatible, "en"),
         ("other", m.DocRole.unknown, m.DocKind.other_game, "en")]


def test_scope_for(db, qd):
    g = build(db, qd, SPECS)
    assert rv.scope_for(db, g.id, []) == [P + "app", P + "base"]
    assert rv.scope_for(db, g.id, [P + "exp"]) == [P + "app", P + "base", P + "exp"]
    assert rv.scope_for(db, g.id, [P + "comp", P + "exp", "nonexistent"]) == [
        P + "app", P + "base", P + "comp", P + "exp"]
    assert P + "other" not in rv.scope_for(db, g.id, [P + "other"])  # other_game is never searched


def test_scope_never_empty_without_base(db, qd):
    g = build(db, qd, [("u1", m.DocRole.unknown, m.DocKind.unknown, "en"),
                       ("u2", m.DocRole.unknown, m.DocKind.unknown, "en")])
    g.base_document_id = None
    db.commit()
    assert rv.scope_for(db, g.id, []) == [P + "u1"]
    assert rv.retrieve(db, g.id, [], "robbers and dice", embed=fake_embed, rerank=fake_rerank, qdrant=qd).chunks


def test_retrieve_scope_filter_and_fields(db, qd):
    g = build(db, qd, SPECS)
    r = rv.retrieve(db, g.id, [], "What are the rules about robbers and dice", embed=fake_embed, rerank=fake_rerank, qdrant=qd,
                    budget_tokens=10000)
    assert {c.document_id for c in r.chunks} == {P + "base", P + "app"} and len(r.chunks) == 8
    assert r.lang == "en" and r.mode == "dense" and r.scope == [P + "app", P + "base"]
    c = r.chunks[0]
    assert c.id.startswith(c.document_id) and c.pages and c.tokens == 100 and c.rerank_score is not None
    r2 = rv.retrieve(db, g.id, [P + "exp"], "robbers and dice rule", embed=fake_embed, rerank=fake_rerank,
                     qdrant=qd, budget_tokens=10000)
    assert P + "exp" in {c.document_id for c in r2.chunks}


def test_budget_whole_chunks_and_order(db, qd):
    from ragrules.chunking.structural import est_tokens
    g = build(db, qd, SPECS[:1])
    rr = lambda q, ts: [float(int(re.search(r"number (\d)", t).group(1))) for t in ts]  # prefers higher n
    r = rv.retrieve(db, g.id, [], "robbers", embed=fake_embed, rerank=rr, qdrant=qd, budget_tokens=2500)
    assert [c.id[-1] for c in r.chunks] == ["3", "2", "1", "0"]
    one = est_tokens(r.chunks[0].text)
    r = rv.retrieve(db, g.id, [], "robbers", embed=fake_embed, rerank=rr, qdrant=qd, budget_tokens=2 * one)
    assert len(r.chunks) == 2 and len(r.candidates) == 4
    assert sum(est_tokens(c.text) for c in r.chunks) <= 2 * one
    r = rv.retrieve(db, g.id, [], "robbers", embed=fake_embed, rerank=rr, qdrant=qd, budget_tokens=1)
    assert len(r.chunks) == 1   # at least one chunk


def test_empty_scope_and_bad_mode(db, qd):
    g = build(db, qd, [])
    r = rv.retrieve(db, g.id, [], "anything at all here", embed=fake_embed, rerank=fake_rerank, qdrant=qd)
    assert r.chunks == [] and r.scope == []
    with pytest.raises(ValueError):
        rv.retrieve(db, g.id, [], "q", mode="x", embed=fake_embed, rerank=fake_rerank, qdrant=qd)


def test_hybrid_adds_bm25_candidates(db, qd):
    g = build(db, qd, SPECS[:1], chunk_text="alpha {n} filler")
    ch = db.get(m.Chunk, P + "base:structural:2")
    ch.text = "zebra unicorn"   # changed only in DB: qdrant vectors still hold the old text, BM25 sees the new one
    db.commit()
    rr = lambda q, ts: [1.0 if "zebra" in t else 0.0 for t in ts]
    r = rv.retrieve(db, g.id, [], "zebra", embed=fake_embed, rerank=rr, qdrant=qd, mode="hybrid")
    assert r.mode == "hybrid" and r.chunks[0].text == "zebra unicorn"


def test_switch_resolves_by_language(db, qd):
    g = build(db, qd, SPECS[:1])
    en = rv.retrieve(db, g.id, [], "How many robbers are there in the base game rules?", embed=fake_embed,
                     rerank=fake_rerank, qdrant=qd, mode="switch")
    uk = rv.retrieve(db, g.id, [], "Скільки розбійників є в базовій грі за правилами?", embed=fake_embed,
                     rerank=fake_rerank, qdrant=qd, mode="switch")
    assert (en.lang, en.mode) == ("en", "hybrid") and (uk.lang, uk.mode) == ("uk", "dense")


# ---------------------------------------------------------------- integration (real bge-m3 + reranker)
CATAN_PDF = REPO_ROOT / "data" / "pdfs" / "catan.pdf"
E2 = REPO_ROOT / "runs" / "2026-10-10_e2" / "results.jsonl"


@pytest.mark.slow
@pytest.mark.skipif(not (CATAN_PDF.exists() and E2.exists()), reason="pilot data not available")
def test_catan_matches_pilot_e2_dense(db, qd, tmp_path, monkeypatch):
    import shutil
    from rulesapp.ingest import pipeline as ing
    monkeypatch.setattr(get_settings(), "DATA_DIR", tmp_path)
    monkeypatch.setattr(ing, "fetch_pdf", lambda u: (_ for _ in ()).throw(AssertionError("no download")))
    (tmp_path / "pdfs").mkdir()
    shutil.copy(CATAN_PDF, tmp_path / "pdfs" / (P + "catan.pdf"))
    reg = json.loads(next(l for l in (REPO_ROOT / "data" / "registry.jsonl").read_text(encoding="utf-8")
                          .splitlines() if '"id":"catan"' in l))
    g = m.Game(slug=SLUG, title="Catan")
    db.add(g)
    db.add(m.Document(id=P + "catan", title="Catan", kind=m.DocKind.standalone, language="en",
                      source_url=reg["source_url"], sha256=reg["sha256"]))
    db.flush()
    db.add(m.GameDocument(game_id=g.id, document_id=P + "catan", role=m.DocRole.base))
    g.base_document_id = P + "catan"
    db.commit()
    ing.ingest_document(db, P + "catan", "structural")
    ix.index_document(db, P + "catan", "structural", client=qd)
    pilot = {}
    for l in E2.read_text(encoding="utf-8").splitlines():
        r = json.loads(l)
        if r["variant"] == "dense" and r["question_id"] in ("bgg_catan_01", "bgg_catan_02", "bgg_catan_03"):
            pilot[r["question_id"]] = r["retrieved_chunk_ids"]
    qs = {}
    for l in (REPO_ROOT / "annotations" / "questions" / "bgg.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(l)
        if r["id"] in pilot:
            qs[r["id"]] = r["text"]
    assert len(qs) == 3
    # Since 2026-10-18 (commit 21adf83) contents / index chunks are dropped from the candidates (qa/toc.py): the pilot
    # E2 run (2026-10-10) still had them. Expected = the pilot list without such chunks, same order; the budget they
    # freed may only be filled by the next ranked chunks AFTER it. No such chunk in the pilot list -> identical.
    from rulesapp.qa import toc
    for qid, qt in qs.items():
        res = rv.retrieve(db, g.id, [], qt, qdrant=qd)
        got = [c.id.replace(P, "", 1) for c in res.chunks]
        dropped = [i for i in pilot[qid] if toc.is_toc_chunk(db.get(m.Chunk, P + i).text)]
        expected = [i for i in pilot[qid] if i not in dropped]
        assert got[:len(expected)] == expected, qid
        if not dropped:
            assert got == pilot[qid], qid
        assert not set(got[len(expected):]) & set(pilot[qid]), qid
