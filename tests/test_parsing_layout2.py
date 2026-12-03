from collections import Counter
from pathlib import Path

import pymupdf
import pytest

from ragrules.parsing import get_parser
from ragrules.parsing.hybrid2 import dedup_residual
from ragrules.parsing.pymupdf_layout2 import classify_picture_block, is_noise, level_for_size
from ragrules.textnorm import words

SEED = Path(__file__).resolve().parents[1] / "data" / "seed_pdfs"


def sp(size, bold=False):
    return [{"size": size, "bold": bold}]


def test_noise_tokens_stay_picture():
    assert is_noise("A\nB\nC") and is_noise("1 2 3") and is_noise("")
    assert classify_picture_block("1 2", sp(30), 10) == "picture"
    assert not is_noise("Illustration C")


def test_large_short_text_becomes_title():
    assert classify_picture_block("bonus cards", sp(30), 10) == "title"
    assert classify_picture_block("bonus cards", sp(12.0), 10) == "title"      # exactly 1.2x


def test_not_large_enough_becomes_text():
    assert classify_picture_block("bonus cards", sp(11.9), 10) == "text"
    assert classify_picture_block("Illustration C", sp(11.4), 11.5) == "text"


def test_long_large_text_is_text_not_title():
    t = "one two three four five six seven eight nine"
    assert classify_picture_block(t, sp(30), 10) == "text"


def test_no_span_info_gives_text():
    assert classify_picture_block("Burrowing Owl", [], 10) == "text"


def test_level_for_size():
    assert level_for_size(30, {1: 28.0, 2: 16.0}, 10) == 1
    assert level_for_size(15, {1: 28.0, 2: 16.0}, 10) == 2
    assert level_for_size(30, {}, 10) == 2 or level_for_size(30, {}, 10) == 1
    assert level_for_size(30, {}, 10) == 1 and level_for_size(20, {}, 10) == 2 and level_for_size(12, {}, 10) == 3


def test_dedup_never_exceeds_reference():
    ref = Counter(words("the cat sat on the mat the end"))
    out_words = Counter(words("the cat"))            # already in layout output
    need = ref.copy(); need.subtract(out_words)
    need = Counter({w: n for w, n in need.items() if n > 0})
    resid = [(0, 0, 1, 1, "the cat sat\non the mat", "text"),
             (0, 2, 1, 3, "the the the end", "text"),
             (0, 4, 1, 5, "cat cat", "text")]
    kept = dedup_residual(resid, need)
    total = out_words + Counter(w for r in kept for w in words(r[4]))
    assert all(total[w] <= ref[w] for w in total)
    assert total == ref or sum(total.values()) <= sum(ref.values())
    assert not any("cat" in words(r[4]) for r in kept)       # cat was already present


def test_dedup_drops_empty_and_marks_fragments():
    need = Counter({"a": 1, "xyz": 1})
    kept = dedup_residual([(0, 0, 1, 1, "zzz qqq", "text"), (0, 1, 1, 2, "a", "text"),
                           (0, 2, 1, 3, "xyz", "text")], need)
    assert [r[4] for r in kept] == ["a", "xyz"]
    assert kept[0][5] == "picture" and kept[1][5] == "text"


@pytest.mark.skipif(not (SEED / "wingspan.pdf").exists(), reason="seed pdf missing")
def test_layout_residual2_end_to_end_no_overcount():
    pdf = SEED / "wingspan.pdf"
    p = get_parser("layout_residual2")
    blocks = p.parse(pdf, "wingspan", pages=[11])
    assert blocks and all(b.parser == "layout_residual2" for b in blocks)
    with pymupdf.open(str(pdf)) as d:
        ref = Counter(words(d[10].get_text("text")))
    lay = get_parser("pymupdf_layout2").parse(pdf, "wingspan", pages=[11])
    lay_c = Counter(w for b in lay for w in words(b.text))
    res_c = Counter(w for b in blocks for w in words(b.text)) - lay_c
    for w, n in res_c.items():
        assert lay_c[w] + n <= max(ref[w], lay_c[w])
