from collections import Counter
from pathlib import Path

import pymupdf
import pytest

from ragrules.parsing import get_parser
from ragrules.parsing.docling_adapter import DoclingParser, to_topleft
from ragrules.parsing.textlayer import page_words
from ragrules.schemas import Block
from ragrules.textnorm import words

MIN_COV = {"carcassonne": 0.95, "wingspan": 0.80}
SEED = Path(__file__).resolve().parents[1] / "data" / "seed_pdfs"


def test_to_topleft():
    # block drawn near the top: BOTTOMLEFT t=780,b=760 on an 800pt page -> y0=20,y1=40
    assert to_topleft((10, 760, 100, 780), 800) == (10.0, 20.0, 100.0, 40.0)


def test_registered():
    assert get_parser("docling").name == "docling"


@pytest.fixture
def pdf(tmp_path):
    p = tmp_path / "s.pdf"
    doc = pymupdf.open()
    for i in range(2):
        pg = doc.new_page()
        pg.insert_text((50, 80), f"Heading number {i}", fontsize=22)
        pg.insert_text((50, 200), "Body text of the page goes here and continues on.", fontsize=11)
        pg.insert_text((50, 300), "Another paragraph with rules for players.", fontsize=11)
    doc.save(p)
    return p


@pytest.mark.slow
def test_synthetic(pdf):
    parser = DoclingParser()
    bl = parser.parse(pdf, "doc")
    assert bl and all(isinstance(b, Block) for b in bl)
    assert {b.page for b in bl} == {1, 2}
    assert [b.order for b in bl] == list(range(len(bl)))
    assert len({b.id for b in bl}) == len(bl)
    assert all(b.id.startswith(f"doc:docling:p{b.page}:b") for b in bl)
    assert all(b.parser == "docling" and b.section_path == [] for b in bl)
    assert all((b.header_level is not None) == (b.region == "title") for b in bl)
    assert parser.last_failures == []
    with pymupdf.open(pdf) as d:
        w, h = d[0].rect.width, d[0].rect.height
    for b in bl:
        x0, y0, x1, y1 = b.bbox
        assert -1 <= x0 < x1 <= w + 1 and -1 <= y0 < y1 <= h + 1
    top = [b for b in bl if "Heading" in b.text]
    assert top and all(b.bbox[1] < h * 0.2 for b in top)  # top-left origin
    only2 = parser.parse(pdf, "doc", pages=[2])
    assert only2 and {b.page for b in only2} == {2}


def _cov(pdf, blocks, page):
    ref = Counter(page_words(pdf, page))
    got = Counter(w for b in blocks if b.page == page for w in words(b.text))
    return sum((ref & got).values()) / max(1, sum(ref.values())), sum(ref.values())


@pytest.mark.slow
@pytest.mark.parametrize("name", ["carcassonne", "wingspan"])
def test_real_pdf(name):
    path = SEED / f"{name}.pdf"
    if not path.exists():
        pytest.skip("seed pdf missing")
    parser = DoclingParser()
    bl = parser.parse(path, name)
    assert parser.last_failures == []
    assert any(b.region == "title" for b in bl)
    assert [b.order for b in bl] == list(range(len(bl)))
    with pymupdf.open(path) as d:
        n = d.page_count
    covs = [_cov(path, bl, p) for p in range(1, n + 1)]
    tot = sum(t for _, t in covs)
    overall = sum(c * t for c, t in covs) / tot
    # Docling drops text lying over pictures; measured 0.9735 (carcassonne) and 0.8256 (wingspan).
    assert overall >= MIN_COV[name], overall


@pytest.mark.slow
def test_timeout_becomes_failure(pdf, monkeypatch):
    import ragrules.parsing.docling_adapter as da
    monkeypatch.setattr(da, "TIMEOUT_BASE_S", 0.5)
    monkeypatch.setattr(da, "TIMEOUT_PER_PAGE_S", 0.0)
    parser = DoclingParser()
    assert parser.parse(pdf, "doc", pages=[1, 2]) == []
    assert parser.last_failures == [1, 2]
    parser.close()


@pytest.mark.slow
def test_page_subsets_from_cache(pdf):
    parser = DoclingParser()
    all_b = parser.parse(pdf, "doc")
    p2 = parser.parse(pdf, "doc", pages=[2])
    assert p2 and {b.page for b in p2} == {2}
    assert {b.text for b in p2} == {b.text for b in all_b if b.page == 2}
    parser.close()
