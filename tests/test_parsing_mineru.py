import json
import os
from collections import Counter
from pathlib import Path

import pymupdf
import pytest

from ragrules.parsing import get_parser
from ragrules.parsing.mineru_adapter import MinerUParser, map_middle
from ragrules.parsing.textlayer import page_words
from ragrules.schemas import Block
from ragrules.textnorm import words

FIX = Path(__file__).parent / "fixtures"
SEED = Path(__file__).resolve().parents[1] / "data" / "seed_pdfs"
MINERU_PY = Path(os.environ.get("MINERU_PYTHON", MinerUParser().python))


def _blocks(offset=0, sizes=None):
    mid = json.loads((FIX / "mineru_middle_sample.json").read_text(encoding="utf-8"))
    cl = json.loads((FIX / "mineru_content_list_sample.json").read_text(encoding="utf-8"))
    return map_middle(mid, "doc", "mineru", cl, page_offset=offset, page_sizes=sizes)


def test_registered():
    assert get_parser("mineru").name == "mineru"
    assert get_parser("mineru_vlm").name == "mineru_vlm"
    assert get_parser("mineru_vlm").backend == "vlm-auto-engine"


def test_mapping():
    bl = _blocks()
    assert all(isinstance(b, Block) for b in bl)
    assert [b.order for b in bl] == list(range(len(bl)))
    assert len({b.id for b in bl}) == len(bl)
    # empty / picture-only blocks dropped: title, text, caption, table, discarded, title, aside
    assert [b.region for b in bl] == ["title", "text", "caption", "table", "header_footer",
                                      "title", "sidebar"]
    assert bl[0].id == "doc:mineru:p1:b0" and bl[5].id == "doc:mineru:p2:b0"
    assert [b.header_level for b in bl] == [1, None, None, None, None, 2, None]
    assert bl[1].text == "Each player takesx^2 three cards."
    assert bl[3].text == "Birds 5 Eggs 2"
    assert all(b.parser == "mineru" and b.section_path == [] for b in bl)


def test_page_offset_and_scaling():
    bl = _blocks(offset=4, sizes={5: (612, 792), 6: (612, 792)})
    assert {b.page for b in bl} == {5, 6}
    assert bl[0].bbox == (20.0, 20.0, 200.0, 60.0)  # 2x scale
    assert bl[0].id == "doc:mineru:p5:b0"


def test_title_level_default_without_content_list():
    mid = json.loads((FIX / "mineru_middle_sample.json").read_text(encoding="utf-8"))
    bl = map_middle(mid, "doc", "mineru")
    assert [b.header_level for b in bl if b.region == "title"] == [1, 1]


def _cov(pdf, blocks, page):
    ref = Counter(page_words(pdf, page))
    got = Counter(w for b in blocks if b.page == page for w in words(b.text))
    return sum((ref & got).values()), sum(ref.values())


@pytest.mark.slow
@pytest.mark.skipif(not MINERU_PY.exists() or not (SEED / "carcassonne.pdf").exists(),
                    reason="mineru env or seed pdf missing")
def test_real_carcassonne():
    path = SEED / "carcassonne.pdf"
    parser = MinerUParser()
    bl = parser.parse(path, "carcassonne")
    assert parser.last_failures == []
    assert bl and all(isinstance(b, Block) for b in bl)
    assert any(b.region == "title" for b in bl)
    assert [b.order for b in bl] == list(range(len(bl)))
    with pymupdf.open(path) as d:
        n = d.page_count
        w, h = d[1].rect.width, d[1].rect.height
    for b in bl:
        if b.page == 2:
            assert -2 <= b.bbox[0] <= b.bbox[2] <= w + 2 and -2 <= b.bbox[1] <= b.bbox[3] <= h + 2
    covs = [_cov(path, bl, p) for p in range(1, n + 1)]
    overall = sum(c for c, _ in covs) / sum(t for _, t in covs)
    assert overall >= 0.90, overall
    assert parser.last_meta["pages"] == n
    only = parser.parse(path, "carcassonne", pages=[3])
    assert only and {b.page for b in only} == {3}
