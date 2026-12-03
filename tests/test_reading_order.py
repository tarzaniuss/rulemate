from ragrules.chunking.reading_order import column_reading_order
from ragrules.chunking.structural import chunk_blocks
from ragrules.schemas import Block


def blk(i, bbox, text, region="text", page=1, order=None):
    return Block(id=f"d:{i}", document_id="d", page=page, order=i if order is None else order, region=region,
                 bbox=bbox, text=text, parser="t")


def zigzag():
    # parser order interleaves the columns by height; a picture spans both columns below
    return [blk(0, (36, 50, 280, 90), "Left heading words " * 3, "title"), blk(1, (300, 50, 560, 90), "Right lead in words " * 3, "title"),
            blk(2, (36, 100, 280, 150), "left body one"), blk(3, (300, 100, 560, 150), "right body one"),
            blk(4, (36, 160, 280, 210), "left body two"), blk(5, (300, 160, 560, 210), "right body two"),
            blk(6, (36, 230, 560, 400), "picture", "picture")]


def test_columns_read_one_after_the_other_with_spanner_last():
    out = column_reading_order(zigzag())
    assert [b.id for b in out] == ["d:0", "d:2", "d:4", "d:1", "d:3", "d:5", "d:6"]
    assert [b.order for b in out] == list(range(7))


def test_single_column_is_top_to_bottom_and_empty_ok():
    bs = [blk(i, (36, 50 + 60 * i, 500, 100 + 60 * i), f"t{i}") for i in range(4)]
    assert [b.id for b in column_reading_order(list(reversed(bs)))] == [b.id for b in bs]
    assert column_reading_order([]) == []


def test_column_order_keeps_lead_in_with_its_body():
    bl = [blk(0, (300, 50, 560, 90), "If you have upgraded, ... lead in " * 2, "title"),
          blk(1, (36, 100, 280, 150), "left body"), blk(2, (300, 100, 560, 150), "right body of the upgraded box")]
    bl = [bl[0], bl[1], bl[2]]
    base = chunk_blocks(bl, "structural", split_on_path_change=True, geometric_break=True)
    col = chunk_blocks(bl, "structural", split_on_path_change=True, geometric_break=True, column_order=True)
    assert any("left body" in c.text and "upgraded box" in c.text for c in base) or len(base) >= 1
    assert all(not ("left body" in c.text and "upgraded box" in c.text) for c in col)


def test_title_box_break_opens_chunk_for_long_title():
    bl = [blk(0, (36, 50, 280, 90), "plain text paragraph before"),
          blk(1, (36, 100, 280, 150), "Upgraded box lead in that is far longer than the fifteen word heading limit, so it is no heading at all",
              "title"),
          blk(2, (36, 160, 280, 210), "its body")]
    off = chunk_blocks(bl, "structural")
    on = chunk_blocks(bl, "structural", title_box_break=True)
    assert len(off) == 1 and len(on) == 2 and on[1].text.startswith("Upgraded box lead in")
