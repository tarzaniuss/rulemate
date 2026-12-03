import fitz
import pytest
from fastapi.testclient import TestClient

from rulesapp import schemas_api as S
from rulesapp.config import get_settings
from rulesapp.main import create_app
from rulesapp.pdf import api as pdf_api
from rulesapp.pdf.highlight import (clean_quote, find_quote, pick_chunk_region, quote_recall,
                                    strip_numerator)


@pytest.mark.parametrize("raw,want", [
    ("5 Place the board", "Place the board"),
    ("5a Place 1 partner zoo", "Place 1 partner zoo"),
    ("C1 Take a card", "Take a card"),
    ("A  Take a random map", "Take a random map"),
    ("- Draw two cards", "Draw two cards"),
    ("• Draw two cards", "Draw two cards"),
    ("Place the board", "Place the board"),
    ("12 Place", "Place"),
])
def test_strip_numerator(raw, want):
    assert strip_numerator(raw) == want


def test_clean_hyphenation():
    assert clean_quote("Deal 6 face- down cards") == "Deal 6 face-down cards"


def _doc(draw):
    d = fitz.open()
    draw(d.new_page())
    return d


def test_exact_with_numerator_and_hyphen():
    def draw(p):
        p.insert_text((72, 100), "Place the Association board next to the game board.", fontsize=11)
        p.insert_text((72, 130), "Deal 6 face-", fontsize=11)
        p.insert_text((72, 145), "down cards from the deck.", fontsize=11)
    d = _doc(draw)
    f = find_quote(d[0], "5a Place the Association board next to the game board.")
    assert f.kind == "exact" and f.rects
    f = find_quote(d[0], "Deal 6 face- down cards from the deck.")
    assert f.kind == "exact"


def test_exact_ignores_icon_letters_on_page():
    def draw(p):
        p.insert_text((72, 100), "Put the token on the space marked with X now deal the cards.", fontsize=11)
    f = find_quote(_doc(draw)[0], "Put the token on the space marked with . now deal the cards.")
    assert f.kind == "exact"


def test_approx_blocks_in_unusual_order():
    def draw(p):
        # second half of the sentence is drawn first (different reading order / block)
        p.insert_textbox(fitz.Rect(300, 400, 560, 470), "and one row of cards below the board before play begins", fontsize=10)
        p.insert_textbox(fitz.Rect(40, 100, 280, 170), "Place the Association board next to the game board leaving enough room for one row of cards above", fontsize=10)
        p.insert_textbox(fitz.Rect(40, 250, 280, 300), "Scoring happens at the very end of the game", fontsize=10)
        p.insert_textbox(fitz.Rect(40, 600, 280, 660), "Completely unrelated text about scoring and tokens", fontsize=10)
    f = find_quote(_doc(draw)[0],
                   "Place the Association board next to the game board, leaving enough room for one row of cards "
                   "above and one row of cards below the board.")
    assert f.kind in ("exact", "approx") and f.coverage >= 0.6      # all words found in two blocks: exact (>= 0.9)
    assert len(f.rects) >= 2 and not any(240 < r.y0 < 320 for r in f.rects)   # both halves, not the block between
    assert not any(r.y0 > 590 for r in f.rects)


def test_none_for_unrelated_quote():
    def draw(p):
        p.insert_text((72, 100), "Each player draws 5 cards at the start.", fontsize=11)
    f = find_quote(_doc(draw)[0], "Trade resources with the harbour master at sunset")
    assert f.kind == "none" and f.rects == []


def test_pick_chunk_region():
    chunks = [
        ("c1", "Place the Association board next to the game board", {"3": [[10, 20, 100, 200]], "4": [[0, 0, 1, 1]]}),
        ("c2", "Scoring at the end of the game counts conservation points", {"3": [[1, 1, 2, 2]]}),
        ("c3", "Place the Association board next to the game board", None),
    ]
    q = "5 Place the Association board next to the game board, leaving room."
    assert pick_chunk_region(q, 3, chunks)[0] == "c1"
    assert pick_chunk_region(q, 3, chunks, chunk_id="c1")[1] == [(10, 20, 100, 200)]
    assert pick_chunk_region("something entirely different about harbours", 3, chunks) is None
    assert pick_chunk_region(q, 9, chunks) is None            # no boxes on that page
    assert quote_recall("", "x") == 0.0


def test_pick_chunk_region_chunk_id_wins_without_word_overlap():
    chunks = [("c1", "Scoring at the end of the game", {"3": [[10, 20, 100, 200]]}),
              ("c2", "Place the Association board next to the game board", {"3": [[1, 1, 2, 2]]}),
              ("c4", "Nothing relevant", {"4": [[5, 5, 6, 6]]})]
    q = "Place the Association board next to the game board"
    assert pick_chunk_region(q, 3, chunks, chunk_id="c1") == ("c1", [(10, 20, 100, 200)])   # words do not match c1
    assert pick_chunk_region(q, 3, chunks, chunk_id="c4")[0] == "c2"       # c4 has no box on page 3: best-overlap guess
    assert pick_chunk_region(q, 3, chunks)[0] == "c2"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "DATA_DIR", tmp_path)
    (tmp_path / "pdfs").mkdir()
    d = fitz.open()
    d.new_page().insert_text((72, 100), "Each player draws 5 cards at the start.", fontsize=11)
    d.save(tmp_path / "pdfs" / "demo.pdf")
    return TestClient(create_app())


def test_api_kinds(client, monkeypatch):
    monkeypatch.setattr(pdf_api, "_chunk_region", lambda *a: None)
    h = S.HighlightResponse.model_validate(client.get(
        "/api/documents/demo/highlight", params={"page": 1, "quote": "2 Each player draws 5 cards"}).json())
    assert h.kind == "exact" and h.rects and h.coverage == 1.0
    h = S.HighlightResponse.model_validate(client.get(
        "/api/documents/demo/highlight", params={"page": 1, "quote": "nothing like this anywhere"}).json())
    assert h.kind == "none" and h.rects == [] and h.page_size[0] > 0


def test_api_chunk_fallback(client, monkeypatch):
    seen = {}

    def fake(doc, page, quote, chunk_id):
        seen.update(doc=doc, page=page, chunk_id=chunk_id)
        return "c9", [(10.0, 20.0, 110.0, 220.0)]
    monkeypatch.setattr(pdf_api, "_chunk_region", fake)
    r = client.get("/api/documents/demo/highlight",
                   params={"page": 1, "quote": "nothing like this anywhere", "chunk_id": "c9"}).json()
    assert r["kind"] == "chunk" and r["rects"] == [{"x0": 10.0, "y0": 20.0, "x1": 110.0, "y1": 220.0}]
    assert seen["chunk_id"] == "c9" and seen["page"] == 1


def test_api_chunk_region_without_db_column_is_none(client):
    # real _chunk_region against the test DB (may lack rows or the column): must degrade to none, not 500
    r = client.get("/api/documents/demo/highlight", params={"page": 1, "quote": "nothing like this anywhere"})
    assert r.status_code == 200 and r.json()["kind"] == "none"


def test_chunk_bboxes_union_per_page():
    from ragrules.schemas import Block, Chunk
    from rulesapp.ingest.pipeline import chunk_bboxes
    mk = lambda i, pg, bb: Block(id=i, document_id="d", page=pg, bbox=bb, text="t", region="text", parser="x", order=0)  # noqa: E731
    blocks = [mk("b1", 1, (1, 2, 3, 4)), mk("b2", 1, (5, 6, 7, 8)), mk("b3", 2, (9, 9, 10, 10))]
    ch = Chunk(id="d:s:0", document_id="d", method="s", block_ids=["b1", "b2", "b3", "zz"], pages=[1, 2], text="t")
    assert chunk_bboxes([ch], blocks) == {"d:s:0": {"1": [[1, 2, 3, 4], [5, 6, 7, 8]], "2": [[9, 9, 10, 10]]}}


@pytest.fixture
def client2(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "DATA_DIR", tmp_path)
    (tmp_path / "pdfs").mkdir()
    d = fitz.open()
    d.new_page().insert_text((72, 100), "Intro page about nothing.", fontsize=11)
    d.new_page().insert_text((72, 100), "Setup text on page two.", fontsize=11)
    d.new_page().insert_text((72, 100), "Place the Association board next to the game board.", fontsize=11)
    d.save(tmp_path / "pdfs" / "ark.pdf")
    monkeypatch.setattr(pdf_api, "_chunk_region", lambda *a: None)
    return TestClient(create_app())


def test_page_correction_next_page(client2):
    r = client2.get("/api/documents/ark/highlight", params={"page": 2, "quote": "5 Place the Association board next to the game board."}).json()
    assert r["page"] == 3 and r["requested_page"] == 2 and r["page_corrected"] is True and r["kind"] == "exact" and r["rects"]


def test_page_correction_previous_page_and_none(client2):
    r = client2.get("/api/documents/ark/highlight", params={"page": 3, "quote": "Setup text on page two."}).json()
    assert r["page"] == 2 and r["page_corrected"] is True
    r = client2.get("/api/documents/ark/highlight", params={"page": 2, "quote": "absent everywhere in this document"}).json()
    assert r["kind"] == "none" and r["page"] == 2 and r["page_corrected"] is False and r["requested_page"] == 2


def test_no_correction_when_found_on_requested_page(client2):
    r = client2.get("/api/documents/ark/highlight", params={"page": 2, "quote": "Setup text on page two."}).json()
    assert r["page"] == 2 and r["page_corrected"] is False


def test_all_words_found_across_blocks_is_exact_not_approx():
    """Words of a two-line quote split by an icon/other block: coverage >= 0.9 is shown as exact (live: Ark Nova p.3)."""
    from rulesapp.pdf import highlight as h
    assert h.EXACT_MIN <= 0.95 and h.APPROX_MIN < h.EXACT_MIN
