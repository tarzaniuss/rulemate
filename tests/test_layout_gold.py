import pytest

from ragrules.eval.layout_gold import (aggregate, evaluate_page, kendall_tau_b, level_pairs, macro_accuracy,
                                       match_block)
from ragrules.schemas import Block


def pb(i, bbox, text="x", region="text", level=None, order=None):
    return Block(id=f"d:p:p1:b{i}", document_id="d", page=1, bbox=bbox, text=text, region=region,
                 header_level=level, section_path=[], parser="p", order=i if order is None else order)


def gb(i, bbox, region="text", order=None, **kw):
    d = dict(block_id=f"g{i}", bbox=bbox, text_preview="", region=region, header_level=None, order=order,
             heading_text=None, ambiguous=False, score_order=True)
    d.update(kw)
    return d


def gold(*blocks):
    return {"document_id": "d", "page": 1, "blocks": list(blocks)}


def test_match_overlap_and_not_found():
    g = (0, 0, 10, 10)
    a = pb(0, (0, 0, 10, 4))      # covers 40% -> below threshold
    b = pb(1, (0, 0, 10, 6))      # 60%
    c = pb(2, (0, 0, 10, 100))    # 100% but huge: wins on coverage
    assert match_block(g, [a]) is None
    assert match_block(g, [a, b]).id == b.id
    assert match_block(g, [a, b, c]).id == c.id
    # equal coverage: tighter block (larger IoU) wins
    d = pb(3, (0, 0, 10, 10))
    assert match_block(g, [c, d]).id == d.id


def test_not_found_counts_as_region_error():
    g = gold(gb(0, (0, 0, 10, 10), "title", order=0, header_level=1), gb(1, (0, 20, 10, 30), "text", order=1))
    r = evaluate_page(g, [pb(0, (0, 0, 10, 10), "T", "title", 1)])
    assert r["n_not_found"] == 1
    assert r["region_correct"] == {"title": 1, "text": 0}
    assert r["confusion"]["text"] == {"not_found": 1}


def fused_gold():
    blk = gb(0, (0, 0, 100, 50), "title", order=0, header_level=2, heading_text="2. Trade Y")
    return gold(blk)


def test_strict_vs_lenient_fused_heading():
    # parser fused heading and body into one title block -> lenient only
    fused = [pb(0, (0, 0, 100, 50), "2. Trade Afterwards you may trade freely with other players", "title")]
    r = evaluate_page(fused_gold(), fused)
    assert r["title_strict"]["tp"] == 0 and r["title_strict"]["fn"] == 1
    assert r["title_lenient"]["tp"] == 1
    # parser separated the heading line -> both
    sep = [pb(0, (0, 0, 100, 10), "2. Trade", "title"), pb(1, (0, 10, 100, 50), "Afterwards you may trade", "text")]
    r = evaluate_page(fused_gold(), sep)
    assert r["title_strict"]["tp"] == 1 and r["title_strict"]["fp"] == 0
    # parser labelled the heading as text -> neither
    r = evaluate_page(fused_gold(), [pb(0, (0, 0, 100, 10), "2. Trade", "text")])
    assert r["title_strict"]["tp"] == 0 and r["title_lenient"]["tp"] == 0


def test_fused_excluded_from_confusion():
    r = evaluate_page(fused_gold(), [pb(0, (0, 0, 100, 50), "2. Trade body", "text")])
    assert r["region_total"] == {} and r["confusion"] == {}


def test_level_pairs():
    assert level_pairs([(1, 1), (2, 2), (3, 3)]) == (3, 3)
    assert level_pairs([(1, 1), (2, 1)]) == (0, 1)          # parser flattens levels
    assert level_pairs([(1, 1), (2, 3)]) == (1, 1)          # relative order kept, exact level wrong
    assert level_pairs([(1, 3), (2, 1)]) == (0, 1)          # reversed
    assert level_pairs([(2, 1), (2, 2), (3, 3)]) == (2, 2)  # equal gold levels skipped
    assert level_pairs([(None, 1), (2, 2)]) == (0, 0)


def test_levels_na_without_parser_levels():
    g = gold(gb(0, (0, 0, 10, 10), "title", header_level=1, order=0), gb(1, (0, 20, 10, 30), "title", header_level=2, order=1))
    r = evaluate_page(g, [pb(0, (0, 0, 10, 10), "A", "title"), pb(1, (0, 20, 10, 30), "B", "title")])
    assert r["level_pairs_total"] == 0 and r["level_parser_has_levels"] is False
    assert aggregate([r])["levels_agree"] is None


def test_macro_average():
    assert macro_accuracy({"text": 9, "title": 1}, {"text": 10, "title": 2}) == pytest.approx((0.9 + 0.5) / 2)
    assert macro_accuracy({}, {}) is None
    # classes absent from gold do not count
    assert macro_accuracy({"text": 1}, {"text": 1, "picture": 0}) == 1.0


def test_kendall():
    assert kendall_tau_b([0, 1, 2, 3], [5, 6, 7, 8]) == pytest.approx(1.0)
    assert kendall_tau_b([0, 1, 2, 3], [8, 7, 6, 5]) == pytest.approx(-1.0)
    assert kendall_tau_b([0], [1]) is None
    assert kendall_tau_b([0, 1, 2], [1, 1, 1]) is None
    assert kendall_tau_b([0, 1, 2], [0, 0, 1]) == pytest.approx(2 / (6 ** 0.5))


def test_order_in_page_and_score_order_flag():
    gs = [gb(i, (0, 10 * i, 10, 10 * i + 8), order=i) for i in range(3)]
    gs.append(gb(3, (0, 40, 10, 48), order=3, score_order=False))
    perfect = [pb(i, (0, 10 * i, 10, 10 * i + 8)) for i in range(4)]
    assert evaluate_page(gold(*gs), perfect)["kendall_tau"] == pytest.approx(1.0)
    rev = [pb(i, (0, 10 * i, 10, 10 * i + 8), order=10 - i) for i in range(4)]
    r = evaluate_page(gold(*gs), rev)
    assert r["kendall_tau"] == pytest.approx(-1.0) and r["order_n"] == 3


def test_ambiguous_excluded():
    g = gold(gb(0, (0, 0, 10, 10), "sidebar", order=0, ambiguous=True), gb(1, (0, 20, 10, 30), "text", order=1))
    parser = [pb(0, (0, 0, 10, 10), "x", "text"), pb(1, (0, 20, 10, 30), "y", "text")]
    r = evaluate_page(g, parser)
    assert r["region_total"] == {"text": 1} and r["n_gold_scored"] == 1
    r2 = evaluate_page(g, parser, include_ambiguous=True)
    assert r2["region_total"] == {"sidebar": 1, "text": 1} and r2["region_correct"]["sidebar"] == 0


def test_ambiguous_title_not_false_positive():
    g = gold(gb(0, (0, 0, 10, 10), "title", order=0, header_level=3, ambiguous=True))
    r = evaluate_page(g, [pb(0, (0, 0, 10, 10), "H", "title")])
    assert r["title_strict"] == {"tp": 0, "fn": 0, "fp": 0}
