from ragrules.parsing.mineru_fallback import compose_blocks, page_uses_fallback
from ragrules.schemas import Block


def blk(page, i, text, parser, order=None, doc="d"):
    return Block(id=f"{doc}:{parser}:p{page}:b{i}", document_id=doc, page=page, bbox=(0, 0, 1, 1), text=text,
                 region="text", header_level=None, section_path=[], parser=parser, order=order if order is not None else page * 10 + i)


def test_rule():
    assert page_uses_fallback(None, 2.0)
    assert page_uses_fallback({"error": "x", "lost_pct": 0.0}, 2.0)
    assert page_uses_fallback({"lost_pct": 2.01}, 2.0)
    assert not page_uses_fallback({"lost_pct": 2.0}, 2.0)       # strictly greater
    assert not page_uses_fallback({"lost_pct": None, "empty_page": True}, 2.0)


def test_compose():
    prim = [blk(1, 0, "m1", "mineru"), blk(2, 0, "m2a", "mineru"), blk(2, 1, "m2b", "mineru"), blk(3, 0, "m3", "mineru")]
    fb = [blk(1, 0, "f1", "pymupdf_layout2"), blk(2, 0, "f2", "pymupdf_layout2"), blk(3, 0, "f3", "pymupdf_layout2"),
          blk(3, 1, "f3b", "pymupdf_layout2")]
    rows = {1: {"lost_pct": 0.5}, 2: {"lost_pct": 50.0}}   # page 3: no record -> fallback
    out, src = compose_blocks(prim, fb, rows, 2.0, [1, 2, 3])
    assert src == {1: "mineru", 2: "fallback", 3: "fallback"}
    assert [b.text for b in out] == ["m1", "f2", "f3", "f3b"]
    assert [b.order for b in out] == [0, 1, 2, 3]
    assert [b.id for b in out] == ["d:mineru_fallback:p1:b0", "d:mineru_fallback:p2:b0",
                                   "d:mineru_fallback:p3:b0", "d:mineru_fallback:p3:b1"]
    assert {b.parser for b in out} == {"mineru_fallback"}
    # threshold param
    _, src2 = compose_blocks(prim, fb, rows, 60.0, [1, 2, 3])
    assert src2[2] == "mineru"


def test_empty_fallback_keeps_mineru():
    prim = [blk(1, 0, "m1", "mineru")]
    out, src = compose_blocks(prim, [], {1: {"lost_pct": 90.0}}, 2.0, [1])
    assert src[1] == "mineru" and out[0].text == "m1"
