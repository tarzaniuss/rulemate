from pathlib import Path

import pytest

from ragrules.chunking import chunk_document
from ragrules.chunking.structural import chunk_blocks, clean_heading_text
from ragrules.eval.chunk_eval import heading_equal, nearest_heading_rows
from ragrules.schemas import Block

ROOT = Path(__file__).resolve().parents[1]


def test_junk_trailing_letter_strict():
    assert heading_equal("3. Build", "3. Build Y") == (True, True)
    assert heading_equal("2. Trade •", "2. Trade Y") == (True, True)


def test_glued_split_letters_strict():
    assert heading_equal("Draw Cards", "Dra w Cards") == (True, True)


def test_wording_soft_not_strict():
    assert heading_equal("Bird Powers", "Bird Powers: Food Related") == (False, True)
    assert heading_equal("Bird Powers: Food Related", "bird powers") == (False, True)


def test_legit_single_letter_kept_when_gold_has_it():
    assert heading_equal("Phase A", "Phase A") == (True, True)
    assert heading_equal("Phase A", "Phase B")[0] is False      # B is stripped to "phase", not equal to "phase a"


def test_unrelated_and_too_many_extra_words():
    assert heading_equal("Setup", "Scoring") == (False, False)
    assert heading_equal("Setup", "Setup of the whole game now")[1] is False   # 4 extra words
    assert heading_equal("", "x") == (False, False)


def test_clean_heading_text():
    assert clean_heading_text("2. Trade Y") == "2. Trade"
    assert clean_heading_text("a) Road Y Requires: Brick & Lumber") == "a) Road Requires: Brick & Lumber"
    assert clean_heading_text("Age I") == "Age I"
    assert clean_heading_text("Illustration A") == "Illustration A"
    assert clean_heading_text("Illustration E\n•••8E") == "Illustration E 8E"
    assert clean_heading_text("Y") == "Y"


def B(i, page, text, region="text", lvl=None, y=0.0, order=None):
    return Block(id=f"d:{i}", document_id="d", page=page, bbox=(0, y, 100, y + 5), text=text, region=region,
                 header_level=lvl, section_path=[], parser="t", order=i if order is None else order)


def doc():
    body = " ".join(["word"] * 20) + "."
    return [B(0, 1, "Intro", "title", 1, 0), B(1, 1, body, y=10),
            B(2, 1, "Sub A", "title", 2, 20), B(3, 1, body, y=30),
            B(4, 1, "Sub B", "title", 2, 40), B(5, 1, body, y=50)]


def test_defaults_unchanged_and_ids_stable():
    a = chunk_blocks(doc())
    b = chunk_blocks(doc(), heading_flush_level=None, split_on_path_change=False, clean_headings=False)
    assert [c.model_dump() for c in a] == [c.model_dump() for c in b]
    assert len(a) == 1 and a[0].id == "d:structural:0"          # tiny sections merged (min_flush)
    assert a[0].section_path == ["Intro"]
    assert chunk_document(doc(), "structural")[0].id == "d:structural:0"


def test_flush_rule_splits_sections():
    ch = chunk_blocks(doc(), heading_flush_level=9)
    assert len(ch) == 3
    assert [c.section_path for c in ch] == [["Intro"], ["Intro", "Sub A"], ["Intro", "Sub B"]]
    # level threshold: only level-1 headings flush -> sub-headings still merge
    assert len(chunk_blocks(doc(), heading_flush_level=1)) == 1
    v2 = chunk_document(doc(), "structural_v2")
    assert len(v2) == 3 and v2[0].id == "d:structural_v2:0" and v2[0].method == "structural_v2"


def test_clean_flag_only_changes_path_text():
    bl = doc()
    bl[2] = B(2, 1, "Sub A Y", "title", 2, 20)
    assert chunk_blocks(bl, heading_flush_level=9)[1].section_path[-1] == "Sub A Y"
    assert chunk_blocks(bl, heading_flush_level=9, clean_headings=True)[1].section_path[-1] == "Sub A"


def test_nearest_rows_use_chunk_start_path():
    bl = doc()
    gold = {"page": 1, "blocks": [{"block_id": "g", "bbox": [0, 50, 100, 55], "region": "text", "section": "Sub B"}]}
    base = nearest_heading_rows(gold, bl, chunk_blocks(bl))[0]
    assert base["chunk_start_strict"] is False and base["block_strict"] is True and base["cause"] == "multi_section"
    v2 = nearest_heading_rows(gold, bl, chunk_blocks(bl, heading_flush_level=9))[0]
    assert v2["chunk_start_strict"] is True and v2["cause"] == "ok"


@pytest.mark.skipif(not (ROOT / "runs/2026-10-08_parse_pymupdf_layout2/blocks/catan.jsonl").exists(), reason="parsed blocks not present")
def test_default_chunk_counts_match_attempt2():
    from ragrules.parsing.base import read_blocks_jsonl
    tot = 0
    for p in sorted((ROOT / "runs/2026-10-08_parse_pymupdf_layout2/blocks").glob("*.jsonl")):
        if p.stem in {"carcassonne-expansion-3--the-princess--the-dragon", "carcassonne", "catan", "catan-seafarers", "dominion",
                      "dominion-intrigue", "pandemic", "pandemic-on-the-brink", "wingspan", "wingspan-european-expansion"}:
            tot += len(chunk_blocks(read_blocks_jsonl(p)))
    assert tot == 378                                               # attempt-2 value
