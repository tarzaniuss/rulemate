from pathlib import Path

import pymupdf
import pytest

from ragrules.parsing import get_parser, read_blocks_jsonl, write_blocks_jsonl
from ragrules.parsing.textlayer import TextLayerParser, page_words
from ragrules.schemas import Block
from ragrules.textnorm import normalize, words


@pytest.fixture
def pdf(tmp_path):
    p = tmp_path / "s.pdf"
    doc = pymupdf.open()
    pg = doc.new_page()
    pg.insert_text((50, 80), "Title of page one")
    pg.insert_text((50, 300), "Second block here")
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), False)
    pix.clear_with(200)
    pg.insert_image(pymupdf.Rect(300, 400, 400, 500), pixmap=pix)
    pg2 = doc.new_page()
    pg2.insert_text((50, 80), "Page two text")
    pg2.insert_text((50, 200), "Привіт світе", fontname="arial", fontfile="C:/Windows/Fonts/arial.ttf")
    doc.save(p)
    return p


def test_parse_basic(pdf):
    bl = TextLayerParser().parse(pdf, "doc")
    assert len(bl) == 4
    assert all(isinstance(b, Block) for b in bl)
    assert [b.page for b in bl] == [1, 1, 2, 2]
    assert [b.order for b in bl] == [0, 1, 2, 3]
    assert bl[0].text == "Title of page one"
    assert all(b.region == "text" and b.parser == "textlayer" and b.header_level is None
               and b.section_path == [] for b in bl)
    assert words(bl[3].text) == ["привіт", "світе"]


def test_ids_stable_and_page_filter(pdf):
    a = TextLayerParser().parse(pdf, "doc")
    b = TextLayerParser().parse(pdf, "doc")
    assert [x.id for x in a] == [x.id for x in b]
    assert a[0].id == "doc:textlayer:p1:b0" and a[2].id == "doc:textlayer:p2:b0"
    only2 = get_parser("textlayer").parse(pdf, "doc", pages=[2])
    assert [x.page for x in only2] == [2, 2]
    assert only2[0].id == "doc:textlayer:p2:b0"


def test_roundtrip(pdf, tmp_path):
    bl = TextLayerParser().parse(pdf, "doc")
    out = tmp_path / "x" / "b.jsonl"
    write_blocks_jsonl(bl, out)
    assert read_blocks_jsonl(out) == bl


def test_unknown_parser():
    with pytest.raises(KeyError):
        get_parser("nope")


def test_page_words(pdf):
    assert page_words(pdf, 2) == ["page", "two", "text", "привіт", "світе"]


def test_textnorm():
    assert normalize("  Hello,   WORLD!\n\tOk. ") == "hello world ok"
    assert words("Don't stop: it's 3-4 players") == ["dont", "stop", "its", "3", "4", "players"]
    assert words("Це — м’яч, Їжак; ґанок") == ["це", "мяч", "їжак", "ґанок"]
    assert words("") == [] and words("...") == []


SEED = Path(__file__).resolve().parents[1] / "data" / "seed_pdfs" / "carcassonne.pdf"


@pytest.mark.skipif(not SEED.exists(), reason="seed pdf missing")
def test_carcassonne_coverage():
    bl = TextLayerParser().parse(SEED, "carc")
    with pymupdf.open(str(SEED)) as d:
        n = d.page_count
    checked = 0
    for p in range(1, n + 1):
        pw = page_words(SEED, p)
        if not pw:
            continue
        pb = [b for b in bl if b.page == p]
        assert pb, f"no blocks on page {p}"
        got = {w for b in pb for w in words(b.text)}
        cov = sum(w in got for w in pw) / len(pw)
        assert cov >= 0.99, (p, cov)
        checked += 1
    assert checked > 0
    print("pages checked", checked)
