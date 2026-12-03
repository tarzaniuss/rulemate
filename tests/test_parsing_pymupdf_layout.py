from collections import Counter
from pathlib import Path

import pymupdf
import pytest

from ragrules.parsing import get_parser
from ragrules.parsing.pymupdf_layout import (PyMuPDFLayoutParser, find_repeating, hf_key,
                                             over_real_image)
from ragrules.parsing.textlayer import page_words
from ragrules.schemas import Block
from ragrules.textnorm import words

SEED = Path(__file__).resolve().parents[1] / "data" / "seed_pdfs"


@pytest.fixture
def pdf(tmp_path):
    p = tmp_path / "s.pdf"
    doc = pymupdf.open()
    for i in range(2):
        pg = doc.new_page()
        pg.insert_text((50, 100), f"Heading number {i}", fontsize=22)
        pg.insert_text((50, 200), "Body text of the page goes here and continues on.", fontsize=11)
        pg.insert_text((50, 300), "Another paragraph with rules for players.", fontsize=11)
    doc.save(p)
    return p


def test_registered():
    assert get_parser("pymupdf_layout").name == "pymupdf_layout"


def test_synthetic(pdf):
    parser = PyMuPDFLayoutParser()
    bl = parser.parse(pdf, "doc")
    assert bl and all(isinstance(b, Block) for b in bl)
    assert {b.page for b in bl} == {1, 2}
    assert [b.order for b in bl] == list(range(len(bl)))
    assert len({b.id for b in bl}) == len(bl)
    assert all(b.id.startswith(f"doc:pymupdf_layout:p{b.page}:b") for b in bl)
    assert all(b.parser == "pymupdf_layout" and b.section_path == [] for b in bl)
    assert all((b.header_level is not None) == (b.region == "title") for b in bl)
    assert parser.last_failures == []
    assert [b.id for b in PyMuPDFLayoutParser().parse(pdf, "doc")] == [b.id for b in bl]
    only2 = PyMuPDFLayoutParser().parse(pdf, "doc", pages=[2])
    assert only2 and {b.page for b in only2} == {2}


def test_hf_key_and_repeating():
    assert hf_key("Page 12 of 40") == hf_key("page 7 of 40") == "page # of #"
    entries = [(p, "page #") for p in range(1, 11)] + [(1, "rare"), (2, "rare")] + \
              [(3, "three"), (4, "three"), (5, "three")]
    # 10 pages: need max(3, ceil(3.0)) = 3 pages
    assert find_repeating(entries, 10) == {"page #", "three"}
    # 20 pages: need 6 pages
    assert find_repeating(entries, 20) == {"page #"}
    # tiny doc: minimum of 3 pages
    assert find_repeating([(1, "a"), (2, "a")], 2) == set()
    assert find_repeating([(1, "")] * 3, 3) == set()


def test_over_real_image():
    area = 600 * 800
    imgs = [(100, 100, 200, 200), (0, 0, 600, 800)]  # second is a full-page background
    assert over_real_image((120, 120, 160, 140), imgs, area)
    assert not over_real_image((300, 300, 340, 320), imgs, area)  # only background there
    assert not over_real_image((190, 190, 260, 210), imgs, area)  # centre (225,200) outside


def _cov(pdf, blocks, page):
    ref = Counter(page_words(pdf, page))
    got = Counter(w for b in blocks if b.page == page
                  for w in words(b.text))
    return sum((ref & got).values()) / max(1, sum(ref.values())), sum(ref.values())


@pytest.mark.slow
@pytest.mark.parametrize("name", ["carcassonne", "wingspan"])
def test_real_pdf(name):
    path = SEED / f"{name}.pdf"
    if not path.exists():
        pytest.skip("seed pdf missing")
    bl = PyMuPDFLayoutParser().parse(path, name)
    assert any(b.region == "title" for b in bl)
    assert [b.order for b in bl] == list(range(len(bl)))
    with pymupdf.open(path) as d:
        n = d.page_count
    bad = []
    for p in range(1, n + 1):
        c, total = _cov(path, bl, p)
        if total >= 5 and c < 0.98:
            bad.append((p, round(c, 3), total))
    # all regions counted: header_footer blocks are kept (just labelled), so nothing may be lost.
    # Carcassonne cover is a scan without text layer (total == 0, skipped)
    assert not bad, bad
    if name == "wingspan":
        tot = sum(len(words(b.text)) for b in bl)
        pic = sum(len(words(b.text)) for b in bl if b.region == "picture")
        assert pic / tot < 0.189


PDFS = Path(__file__).resolve().parents[1] / "data" / "pdfs"


@pytest.mark.slow
@pytest.mark.parametrize("doc,page", [("catan-seafarers", 10), ("meadow-card-index", 3),
                                      ("wingspan-appendix", 4)])
def test_single_page_no_failure(doc, page):
    """Regression: layout boxes with textlines=None used to raise TypeError."""
    path = PDFS / f"{doc}.pdf"
    if not path.exists():
        pytest.skip("pdf missing")
    ps = PyMuPDFLayoutParser()
    bl = ps.parse(path, doc, pages=[page])
    assert ps.last_failures == [] and {b.page for b in bl} <= {page}


@pytest.mark.slow
def test_empty_textlines_fallback():
    path = PDFS / "coraquest-questbook.pdf"
    if not path.exists():
        pytest.skip("pdf missing")
    bl = PyMuPDFLayoutParser().parse(path, "cq", pages=[13])
    c, total = _cov(path, bl, 13)
    assert c >= 0.95, (c, total)
