from ragrules.chunking.structural import block_section_paths, chunk_blocks
from ragrules.schemas import Block


def B(i, page, bbox, text, region="text", lvl=None, order=None):
    return Block(id=f"d:{i}", document_id="d", page=page, bbox=bbox, text=text, region=region,
                 header_level=lvl, parser="t", order=i if order is None else order)


def two_col():
    # page 1: H1 spans the page; left column has H2 "Left sub"; right column has none
    return [
        B(0, 1, (50, 50, 550, 70), "Chapter", "title", 1),
        B(1, 1, (50, 100, 280, 120), "Left sub", "title", 2),
        B(2, 1, (50, 130, 280, 200), "Left body text here."),
        B(3, 1, (320, 130, 550, 200), "Right body text here."),
    ]


def test_left_column_heading_does_not_apply_to_right_column():
    p = block_section_paths(two_col())
    assert p["d:2"] == ["Chapter", "Left sub"]
    assert p["d:3"] == ["Chapter"]


def test_heading_block_path_includes_itself():
    p = block_section_paths(two_col())
    assert p["d:1"] == ["Chapter", "Left sub"]
    assert p["d:0"] == ["Chapter"]


def test_single_column_matches_sequential_stack():
    bl = [B(0, 1, (50, 10, 500, 30), "A", "title", 1), B(1, 1, (50, 40, 500, 60), "A1", "title", 2),
          B(2, 1, (50, 70, 500, 90), "t1"), B(3, 1, (50, 100, 500, 120), "A2", "title", 2),
          B(4, 1, (50, 130, 500, 150), "t2"), B(5, 1, (50, 160, 500, 180), "B", "title", 1),
          B(6, 1, (50, 190, 500, 210), "t3")]
    p = block_section_paths(bl)
    assert p["d:2"] == ["A", "A1"] and p["d:4"] == ["A", "A2"] and p["d:6"] == ["B"]
    assert p["d:5"] == ["B"]


def test_inherits_from_previous_page():
    bl = [B(0, 1, (50, 10, 500, 30), "A", "title", 1), B(1, 1, (50, 40, 500, 60), "A1", "title", 2),
          B(2, 2, (50, 10, 500, 60), "continued text"),
          B(3, 2, (50, 70, 500, 90), "A3", "title", 2), B(4, 2, (50, 100, 500, 130), "more")]
    p = block_section_paths(bl)
    assert p["d:2"] == ["A", "A1"]
    assert p["d:4"] == ["A", "A3"]


def test_right_column_inherits_previous_page_when_no_own_heading():
    bl = [B(0, 1, (50, 10, 500, 30), "A", "title", 1), B(1, 1, (50, 40, 500, 60), "A1", "title", 2),
          B(2, 2, (50, 100, 280, 120), "Left only", "title", 2),
          B(3, 2, (320, 130, 550, 200), "right text"), B(4, 2, (50, 130, 280, 200), "left text")]
    p = block_section_paths(bl)
    assert p["d:3"] == ["A", "A1"]
    assert p["d:4"] == ["A", "Left only"]


def test_chunk_section_path_uses_geometry():
    ch = chunk_blocks(two_col(), target=6, hard_cap=20, min_flush=1)
    right = [c for c in ch if "Right body" in c.text][0]
    assert "Left sub" not in right.section_path
