"""Figure descriptions in the product: B2 selection rule inside the real selection, storage idempotency, the understanding gate,
citation kind. Synthetic data, no network, no real models."""
import pymupdf

from rulesapp.config import get_settings
from rulesapp.figdesc import store
from rulesapp.ingest import indexer as ix
from rulesapp.ingest import pipeline
from rulesapp.qa import generation, service
from rulesapp.qa import retrieval as rv
from rulesapp.qa.retrieval import RetrievedChunk, select_with_slots
from rulesapp.understanding import store as ustore

from test_retrieval import P, SPECS, build, db, fake_embed, fake_rerank, qd  # noqa: F401  (fixtures)


def tc(i, score, tokens=100):
    return RetrievedChunk(f"d:structural:{i}", "d", [i + 1], "S", " ".join(["w"] * round(tokens * 0.75)), score, tokens)


def fc(i, score, tokens=100):
    return RetrievedChunk(f"d:figdesc:p{i}r0", "d", [i], "S", " ".join(["w"] * round(tokens * 0.75)), score, tokens)


def ranked(*c):
    return sorted(c, key=lambda x: -x.rerank_score)


def test_no_figdesc_selection_unchanged():
    cands = ranked(*[tc(i, 10 - i) for i in range(12)])
    sel = select_with_slots(cands, 500, [])
    assert [c.id for c in sel] == [f"d:structural:{i}" for i in range(5)]
    assert rv.figdesc_pool(cands, 500) == cands


def test_figdesc_cap_and_bar():
    text = [tc(i, 10 - i) for i in range(12)]                       # budget 500 = 5 chunks, the lowest kept text score is 6
    figs = [fc(1, 9.5), fc(2, 9.0), fc(3, 8.0), fc(4, 7.0), fc(5, 5.9), fc(6, 3.0)]
    sel = select_with_slots(ranked(*text, *figs), 500, [])
    ids = [c.id for c in sel]
    assert sum(":figdesc:" in i for i in ids) <= 3
    assert all(c.rerank_score >= 6 for c in sel)                     # nothing below the bar enters
    assert len(sel) == 5                                             # same budget: figdesc chunks displace the lowest text ones
    assert "d:figdesc:p5r0" not in ids and "d:figdesc:p6r0" not in ids
    pool = rv.figdesc_pool(ranked(*text, *figs), 500, [])
    assert [c.id for c in pool if ":figdesc:" in c.id] == ["d:figdesc:p1r0", "d:figdesc:p2r0", "d:figdesc:p3r0"]   # cap 3, best first


def test_figdesc_below_bar_never_added_and_cap_setting(monkeypatch):
    text = [tc(i, 10 - i) for i in range(8)]
    low = [fc(1, 1.0), fc(2, 0.5)]
    assert [c.id for c in select_with_slots(ranked(*text, *low), 500, [])] == [f"d:structural:{i}" for i in range(5)]
    high = [fc(1, 9.9), fc(2, 9.8)]
    monkeypatch.setattr(get_settings(), "FIGDESC_MAX_IN_CONTEXT", 1)
    assert sum(":figdesc:" in c.id for c in select_with_slots(ranked(*text, *high), 500, [])) == 1
    monkeypatch.setattr(get_settings(), "FIGDESC_MAX_IN_CONTEXT", 0)
    assert not any(":figdesc:" in c.id for c in select_with_slots(ranked(*text, *high), 500, []))


def rows_for(doc, n):
    return [{"id": f"{doc}:figdesc:p{i + 1}r0", "page": i + 1, "k": 0, "bbox": [10, 10, 200, 200], "title": "BUILD",
             "description": "Action card side I allows one building; side II allows several buildings of total size five."}
            for i in range(n)]


def test_idempotent_insert_and_index(db, qd):
    build(db, qd, SPECS[:1])
    doc = P + "base"
    calls = []

    def enc(texts):
        calls.append(len(texts))
        return fake_embed(texts)

    rows = rows_for(doc, 5)
    assert store.upsert_chunks(db, doc, rows)["added"] == 5
    assert store.index_chunks(db, doc, enc, qd)["encoded"] == 5
    n_pts = qd.count(ix.collection_name("structural")).count
    assert n_pts == 4 + 5
    # second run: nothing added, nothing re-encoded, no duplicate points
    assert store.upsert_chunks(db, doc, rows)["added"] == 0
    assert store.index_chunks(db, doc, enc, qd)["encoded"] == 0
    assert calls == [5] and qd.count(ix.collection_name("structural")).count == n_pts
    assert store.count_chunks(db, doc) == 5
    # the text indexer keeps figure points, the verified count of text chunks still matches
    ix.index_document(db, doc, "structural", encode=fake_embed, client=qd)
    assert qd.count(ix.collection_name("structural")).count == n_pts
    assert pipeline.verify_indexed(db, doc, "structural", client=qd) == 4
    pts = qd.scroll(ix.collection_name("structural"), limit=50, with_payload=True)[0]
    assert sum((p.payload or {}).get("kind") == "figure" for p in pts) == 5
    # a changed description updates the chunk text and re-encodes only that point
    rows[0]["description"] = "Changed description of the figure showing a different rule with many words in it for length."
    assert store.upsert_chunks(db, doc, rows)["updated"] == 1
    assert store.index_chunks(db, doc, enc, qd)["encoded"] == 1


def test_understanding_gate_unaffected(db, qd):
    build(db, qd, SPECS[:1])
    doc = P + "base"
    ids = [c.id for c in ustore.structural_chunks(db, doc)]
    ustore.save_contexts(db, doc, "uk", {i: ("Контекст розділу про правила гри.", 1.0) for i in ids[:4]}, "stub")
    before = ustore.contexts_status(db, doc)
    assert before["complete"] and before["total"] == 4
    store.upsert_chunks(db, doc, rows_for(doc, 30))
    after = ustore.contexts_status(db, doc)
    assert after == before and after["total"] == 4 and after["complete"]
    assert len(ustore.structural_chunks(db, doc)) == 4


def test_retrieve_includes_at_most_cap_figdesc(db, qd):
    g = build(db, qd, SPECS[:1], chunk_text="{d} rule number {n} about robbers and dice")
    doc = P + "base"
    rows = rows_for(doc, 10)
    for r in rows:
        r["description"] = "Figure about robbers and dice and rule number: robbers dice robbers dice robbers dice robbers."
    store.upsert_chunks(db, doc, rows)
    store.index_chunks(db, doc, fake_embed, qd)
    r = rv.retrieve(db, g.id, [], "robbers and dice rule number", embed=fake_embed, rerank=fake_rerank, qdrant=qd,
                    budget_tokens=100000, n_candidates=30)
    n_fig = sum(rv.is_figdesc(c) for c in r.chunks)
    assert 0 < n_fig <= 3
    assert sum(rv.is_figdesc(c) for c in r.candidates) == n_fig
    assert sum(not rv.is_figdesc(c) for c in r.chunks) == 4


def test_game_without_figdesc_unaffected(db, qd):
    g = build(db, qd, SPECS[:1])
    r = rv.retrieve(db, g.id, [], "robbers and dice", embed=fake_embed, rerank=fake_rerank, qdrant=qd, budget_tokens=100000)
    assert len(r.chunks) == 4 and not any(rv.is_figdesc(c) for c in r.chunks)


def test_citation_kind_and_text_preferred():
    assert service._kind("ark-nova:figdesc:p6r0") == "figure"
    assert service._kind("ark-nova:structural:3") is None and service._kind(None) is None
    text = "Build action side one lets you build exactly one building of any size on your zoo map."
    label = "[Description of the figure on page 3 - not a verbatim quote of the rulebook]\n"
    chunks = [RetrievedChunk("d:figdesc:p3r0", "d", [3], None, label + text, 5.0, 50),
              RetrievedChunk("d:structural:7", "d", [3], None, text, 4.0, 50)]
    q = type("C", (), {"doc": "d", "page": 3, "quote": text})()
    c = generation.check_citations([q], chunks)[0]
    assert c.verified and c.chunk_id == "d:structural:7"            # rulebook text first
    only = generation.check_citations([q], chunks[:1])[0]
    assert only.verified and service._kind(only.chunk_id) == "figure"   # verified by the stored description


def test_citation_schema_has_optional_kind():
    from rulesapp import schemas_api as S
    c = S.Citation(document_id="d", page=1, quote="q", kind="figure")
    assert c.model_dump()["kind"] == "figure" and S.Citation(document_id="d", page=1, quote="q").kind is None


def test_highlight_of_figure_returns_its_box(db, qd, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from rulesapp.main import app
    monkeypatch.setattr(get_settings(), "DATA_DIR", tmp_path)
    build(db, qd, SPECS[:1])
    doc = P + "base"
    pdf = pymupdf.open()
    for _ in range(3):
        pdf.new_page(width=300, height=400).insert_text((20, 40), "Some page text here")
    (tmp_path / "pdfs").mkdir()
    pdf.save(tmp_path / "pdfs" / f"{doc}.pdf")
    store.upsert_chunks(db, doc, rows_for(doc, 3))
    cl = TestClient(app)
    cid = f"{doc}:figdesc:p2r0"
    r = cl.get(f"/api/documents/{doc}/highlight", params={"page": 2, "quote": "Action card side I allows one building", "chunk_id": cid})
    assert r.status_code == 200
    j = r.json()
    assert j["kind"] == "chunk" and j["page"] == 2 and not j["page_corrected"] and j["rects"] == [{"x0": 10, "y0": 10, "x1": 200, "y1": 200}]
