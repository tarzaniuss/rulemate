"""Figure blocks (label clusters, picture boxes without raster), figure chunks, geometric break, purity metric."""
from ragrules.chunking.structural import chunk_blocks
from ragrules.eval.chunk_purity import purity
from ragrules.parsing.pymupdf_layout import PyMuPDFLayoutParser, is_label_cluster
from ragrules.schemas import Block


def L(*texts):
    return [{"spans": [{"text": t, "bbox": (0, 10 * i, 50, 10 * i + 9)}]} for i, t in enumerate(texts)]


def blk(i, text, bbox, region="text", page=1, level=None):
    return Block(id=f"d:p:p{page}:b{i}", document_id="d", page=page, bbox=bbox, text=text, region=region,
                 header_level=level, parser="t", order=i)


PROSE = "Each player takes a card and then moves the pawn to a neighbouring city on the board."


def test_label_cluster_rule():
    assert is_label_cluster(L("Atlanta", "Chicago", "San Francisco", "Washington"))
    assert not is_label_cluster(L("Atlanta", "Chicago", "Drive / Ferry.", "Washington"))   # sentence punctuation
    assert not is_label_cluster(L("Atlanta", "Chicago", "Washington"))                       # too few lines
    assert not is_label_cluster(L(*([PROSE] * 5)))                                           # long lines


def box(cls, lines, y=0):
    return {"boxclass": cls, "x0": 0, "y0": y, "x1": 100, "y1": y + 60, "textlines": lines}


def test_convert_box_figure_flag():
    pic = box("picture", L("Direct Flight", "Charter Flight", "Shuttle"))
    off = PyMuPDFLayoutParser._convert_box(1, pic, [], 1e6)
    on = PyMuPDFLayoutParser._convert_box(1, pic, [], 1e6, figure_blocks=True)
    assert [r[1] for r in off] == ["text"] and [r[1] for r in on] == ["figure"]
    assert on[0][3] == off[0][3]                                    # same words, only the region changes
    lab = box("text", L("Atlanta", "Chicago", "Essen", "Paris"))
    assert PyMuPDFLayoutParser._convert_box(1, lab, [], 1e6)[0][1] == "text"
    assert PyMuPDFLayoutParser._convert_box(1, lab, [], 1e6, figure_blocks=True)[0][1] == "figure"
    prose = box("text", L(*([PROSE] * 5)))
    assert PyMuPDFLayoutParser._convert_box(1, prose, [], 1e6, figure_blocks=True)[0][1] == "text"


def test_default_flags_off_unchanged():
    bl = [blk(0, PROSE, (0, 0, 100, 20)), blk(1, "Atlanta\nChicago", (0, 30, 100, 50), region="figure"),
          blk(2, PROSE, (0, 60, 100, 80))]
    base = chunk_blocks(bl)
    assert len(base) == 1 and "Atlanta" in base[0].text           # flag off: figure text is chunked like text


def test_figure_chunks():
    bl = [blk(0, PROSE, (0, 0, 100, 20)), blk(1, "Atlanta\nChicago", (0, 30, 100, 50), region="figure"),
          blk(2, PROSE + " More.", (0, 60, 100, 80))]
    ch = chunk_blocks(bl, figure_chunks=True)
    main = [c for c in ch if ":fig:" not in c.id]
    fig = [c for c in ch if ":fig:" in c.id]
    assert len(main) == 1 and "Atlanta" not in main[0].text
    assert main[0].id == "d:structural:0"
    assert len(fig) == 1 and fig[0].text == "Atlanta\nChicago" and fig[0].id == "d:structural:fig:0"
    assert fig[0].block_ids == ["d:p:p1:b1"]
    # no word is dropped
    assert sorted(" ".join(c.text for c in ch).split()) == sorted(" ".join(b.text for b in bl).split())


def test_geometric_break():
    # left column bottom -> right column top: no horizontal overlap and next starts above
    bl = [blk(0, PROSE, (0, 0, 100, 20)), blk(1, "Left bottom text of the page.", (0, 300, 100, 320)),
          blk(2, "Right top sidebar text here.", (200, 10, 300, 30))]
    assert len(chunk_blocks(bl)) == 1
    ch = chunk_blocks(bl, geometric_break=True)
    assert len(ch) == 2 and "Right top" in ch[1].text and "Right top" not in ch[0].text
    # normal downward flow in one column: no break
    bl2 = [blk(0, PROSE, (0, 0, 100, 20)), blk(1, PROSE, (0, 30, 100, 50))]
    assert len(chunk_blocks(bl2, geometric_break=True)) == 1
    # other page: no break
    bl3 = [blk(0, PROSE, (0, 300, 100, 320)), blk(1, PROSE, (200, 10, 300, 30), page=2)]
    assert len(chunk_blocks(bl3, geometric_break=True)) == 1


def test_purity():
    a = blk(0, "Special case: you keep the Longest Road card when tied.", (0, 0, 100, 20))
    b = blk(1, "Direct Flight Charter Flight Shuttle", (0, 30, 100, 50))
    ch = chunk_blocks([a, b])[0]
    by = {x.id: x for x in (a, b)}
    p = purity("you keep the Longest Road card when tied", ch, by)
    assert p["boxes"] == 2 and 0.3 < p["outside"] < 0.5
    solo = chunk_blocks([a])[0]
    assert purity("you keep the Longest Road card", solo, by) == {"boxes": 1, "outside": 0.0}
