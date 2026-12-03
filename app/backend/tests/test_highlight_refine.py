"""refine_rects / find_quote coverage on small synthetic PDFs (no real rulebooks)."""
import pymupdf as fitz

from rulesapp.pdf.highlight import find_quote, refine_rects
from ragrules.textnorm import normalize


def _page(items):
    doc = fitz.open()
    pg = doc.new_page()
    for (x, y, text, size) in items:
        pg.insert_text((x, y), text, fontsize=size)
    return pg


def _share(pg, quote, rects):
    qw = normalize(quote).split()
    got = 0
    for w in pg.get_text("words"):
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        if normalize(w[4]) in qw and any(r.x0 <= cx <= r.x1 and r.y0 <= cy <= r.y1 for r in rects):
            got += 1
    return got / len(qw)


def test_separate_number_on_same_line_is_added():
    pg = _page([(50, 100, "Place the cubes on the board", 11), (400, 100, "3", 11)])
    rects, cov = refine_rects(pg, normalize("Place the cubes on the board 3").split(),
                              [fitz.Rect(pg.search_for("Place the cubes on the board")[0])])
    assert cov == 1.0 and _share(pg, "Place the cubes on the board 3", rects) == 1.0


def test_adjacent_line_word_is_added():
    pg = _page([(50, 100, "Each player takes seven cards", 11), (50, 114, "plus one", 11), (300, 600, "plus", 11)])
    q = "Each player takes seven cards plus one"
    f = find_quote(pg, q)
    assert f.kind == "exact" and f.coverage == 1.0
    assert _share(pg, q, f.rects) == 1.0
    assert not any(r.y0 > 500 for r in f.rects)     # unrelated word far away is not highlighted


def test_heading_block_close_to_match_is_added():
    pg = _page([(50, 80, "Give cards", 18), (50, 100, "to every player", 11)])
    q = "Give cards to every player"
    rects, cov = refine_rects(pg, normalize(q).split(), [fitz.Rect(pg.search_for("to every player")[0])])
    assert cov == 1.0 and _share(pg, q, rects) == 1.0


def test_unrelated_far_word_not_added_and_absent_words_excluded():
    pg = _page([(50, 100, "Roll the dice", 11), (50, 700, "dice", 11)])
    f = find_quote(pg, "Roll the dice zzzz")      # 'zzzz' is not on the page
    assert f.rects and f.coverage == 1.0
    assert not any(r.y0 > 600 for r in f.rects)


def test_far_words_stay_uncovered_and_coverage_is_honest():
    pg = _page([(50, 100, "alpha beta gamma delta", 11), (50, 600, "epsilon zeta", 11)])
    q = "alpha beta gamma delta epsilon zeta"
    rects, cov = refine_rects(pg, q.split(), [fitz.Rect(pg.search_for("alpha beta gamma delta")[0])])
    assert abs(cov - 4 / 6) < 0.01
    assert not any(r.y0 > 500 for r in rects)
