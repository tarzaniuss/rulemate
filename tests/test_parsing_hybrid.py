from collections import Counter
from pathlib import Path

import pymupdf
import pytest

from ragrules.parsing import get_parser
from ragrules.parsing.hybrid import LayoutTextResidualParser
from ragrules.parsing.textlayer import page_words
from ragrules.schemas import Block
from ragrules.textnorm import words

SEED = Path(__file__).resolve().parents[1] / "data" / "seed_pdfs"


class FakeLayout:
    """Layout stand-in: one block per page covering only the top part of the page."""
    name = "pymupdf_layout"
    last_failures: list = []

    def __init__(self, y_max=150.0):
        self.y_max = y_max

    def parse(self, pdf_path, document_id, pages=None):
        out = []
        with pymupdf.open(str(pdf_path)) as doc:
            for p in (pages or range(1, doc.page_count + 1)):
                page = doc[p - 1]
                r = pymupdf.Rect(0, 0, page.rect.width, self.y_max)
                txt = page.get_textbox(r)
                out.append(Block(id=f"{document_id}:pymupdf_layout:p{p}:b0", document_id=document_id,
                                 page=p, bbox=tuple(r), text=txt, region="title", header_level=1,
                                 section_path=[], parser="pymupdf_layout", order=len(out)))
        return out


@pytest.fixture
def pdf(tmp_path):
    p = tmp_path / "h.pdf"
    doc = pymupdf.open()
    for i in range(2):
        pg = doc.new_page()
        pg.insert_text((50, 100), f"Heading number {i}", fontsize=20)
        pg.insert_text((50, 300), "Hidden card text alpha beta gamma", fontsize=11)
        pg.insert_text((50, 500), "Map label delta epsilon", fontsize=11)
    doc.save(p)
    return p


def _cov(pdf, blocks, page):
    ref = Counter(page_words(pdf, page))
    got = Counter(w for b in blocks if b.page == page and b.region != "picture" for w in words(b.text))
    return sum((ref & got).values()) / max(1, sum(ref.values())), got, ref


def test_registered():
    assert get_parser("layout_residual").name == "layout_residual"


def test_residual_added_no_duplicates(pdf):
    ps = LayoutTextResidualParser(base=FakeLayout())
    bl = ps.parse(pdf, "doc")
    assert all(isinstance(b, Block) and b.parser == "layout_residual" for b in bl)
    for p in (1, 2):
        c, got, ref = _cov(pdf, bl, p)
        assert c == pytest.approx(1.0)
        assert got == ref  # nothing duplicated, nothing invented
        assert p in ps.last_residual_stats
    st = ps.last_residual_stats[1]
    assert st["blocks"] >= 2 and st["words"] == 10
    # layout-covered text is not repeated
    resid = [b for b in bl if b.page == 1 and b.header_level is None and b.region == "text"]
    assert all("heading" not in words(b.text) for b in resid)


def test_ids_order_valid(pdf):
    bl = LayoutTextResidualParser(base=FakeLayout()).parse(pdf, "doc")
    assert [b.order for b in bl] == list(range(len(bl)))
    assert len({b.id for b in bl}) == len(bl)
    p1 = [b for b in bl if b.page == 1]
    assert [b.id for b in p1] == [f"doc:layout_residual:p1:b{i}" for i in range(len(p1))]
    assert [b.page for b in bl] == sorted(b.page for b in bl)
    # reading order inside the page follows y within the same column
    ys = [b.bbox[1] for b in p1]
    assert ys == sorted(ys)


def test_picture_rule(tmp_path):
    p = tmp_path / "pic.pdf"
    doc = pymupdf.open()
    pg = doc.new_page()
    pm = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), False)
    pm.clear_with(200)
    rect = pymupdf.Rect(50, 300, 250, 400)
    pg.insert_image(rect, pixmap=pm)
    pg.insert_text((60, 350), "Token on image", fontsize=11)
    pg.insert_text((50, 600), "Plain text elsewhere", fontsize=11)
    doc.save(p)
    bl = LayoutTextResidualParser(base=FakeLayout(y_max=10)).parse(p, "doc")
    reg = {b.region for b in bl if "token" in words(b.text)}
    assert reg == {"picture"}
    assert {b.region for b in bl if "plain" in words(b.text)} == {"text"}


@pytest.mark.slow
def test_wingspan_full_coverage():
    path = SEED / "wingspan.pdf"
    if not path.exists():
        pytest.skip("seed pdf missing")
    ps = LayoutTextResidualParser()
    bl = ps.parse(path, "wingspan")
    assert [b.order for b in bl] == list(range(len(bl)))
    with pymupdf.open(path) as d:
        n = d.page_count
    bad = []
    tot_ref = tot_hit = 0
    for pno in range(1, n + 1):
        ref = Counter(page_words(path, pno))
        if not ref:
            continue
        got = Counter(w for b in bl if b.page == pno for w in words(b.text))
        c = sum((ref & got).values()) / sum(ref.values())
        tot_ref += sum(ref.values()); tot_hit += sum((ref & got).values())
        # per page >= 98%: layout's own span-joining artefacts ("go al", "bird2") cost up to ~1.5%
        # of words on short pages; the residual step itself adds nothing that is covered already
        if c < 0.98:
            bad.append((pno, round(c, 4)))
    assert not bad, bad
    assert tot_hit / tot_ref >= 0.995


class SwallowingLayout(FakeLayout):
    """Box covers the whole page but its text holds only the heading (a swallowed-lines case)."""

    def parse(self, pdf_path, document_id, pages=None):
        bl = super().parse(pdf_path, document_id, pages)
        out = []
        for b in bl:
            with pymupdf.open(str(pdf_path)) as d:
                r = d[b.page - 1].rect
            out.append(b.model_copy(update={"bbox": tuple(r), "text": f"Heading number {b.page - 1}"}))
        return out


def test_verify_words_recovers_swallowed_lines(pdf):
    geom = LayoutTextResidualParser(base=SwallowingLayout(), verify_words=False).parse(pdf, "d")
    ver = LayoutTextResidualParser(base=SwallowingLayout()).parse(pdf, "d")
    assert len(geom) == 2  # pure geometry sees everything as covered
    c, got, ref = _cov(pdf, ver, 1)
    assert c == pytest.approx(1.0) and got == ref
