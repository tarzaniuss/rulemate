"""Hyphenation-aware matching and the compactness guards of refine_rects on a synthetic two-page spread
(no real rulebooks): wide page, two text columns, words broken with a hyphen at the line end."""
import pymupdf as fitz

import rulesapp.pdf.highlight as H
from rulesapp.pdf.highlight import find_quote, refine_rects
from ragrules.textnorm import normalize

LEFT, RIGHT = 55, 558
RIGHT_LINES = [
    "1) Open the door",
    "Reveal the top card of the do-",
    "ors deck. If it is a monster, you",
    "must fight it right away. If you",
    "kill it you gain a level and the",
    "matching number of treasures.",
]
LATER = ["", "2) Look for trouble",
         "If it is a monster, you must fight it",
         "if it is not, you may play one from",
         "your hand. Finish the turn."]
QUOTE = ("1) Open the door Reveal the top card of the doors deck. If it is a monster, you must fight it right away. "
         "If you kill it you gain a level and the matching number of treasures.")


def _spread():
    doc = fitz.open()
    pg = doc.new_page(width=750, height=560)
    y = 60
    for t in RIGHT_LINES + LATER:
        pg.insert_text((RIGHT, y), t, fontsize=9)
        y += 12
    for i in range(8):                           # left column: unrelated text
        pg.insert_text((LEFT, 60 + 12 * i), f"Left page filler sentence number {i} about nothing", fontsize=9)
    return pg


def _bbox(rects):
    u = fitz.Rect(rects[0])
    for r in rects[1:]:
        u |= r
    return u


def test_line_end_hyphenation_matches_exactly_and_stays_compact():
    pg = _spread()
    assert pg.rect.width / pg.rect.height > 1.2
    f = find_quote(pg, QUOTE)
    assert f.kind == "exact" and f.coverage >= 0.97
    u = _bbox(f.rects)
    assert u.x0 >= RIGHT - 2 and u.y1 <= 60 + 12 * len(RIGHT_LINES) + 2      # only the quote's own lines, right column
    assert not any(r.x1 < RIGHT - 2 for r in f.rects)                       # nothing from the left page


def test_hyphen_fragments_are_both_highlighted():
    pg = _spread()
    f = find_quote(pg, "Reveal the top card of the doors deck")
    assert f.kind == "exact"
    ys = sorted({round(r.y0) for r in f.rects})
    assert len(ys) == 2                      # 'do-' on one line and 'ors' on the next are both inside


def test_soft_hyphen_and_unbroken_quote_still_work():
    doc = fitz.open()
    pg = doc.new_page()
    pg.insert_text((50, 100), "Players draw one card from the de­", fontsize=11)
    pg.insert_text((50, 112), "ck and play it.", fontsize=11)
    assert find_quote(pg, "Players draw one card from the deck and play it").kind == "exact"
    assert find_quote(pg, "Players draw one card").kind == "exact"


def test_repeated_phrase_far_below_is_not_pulled_into_the_highlight():
    pg = _spread()
    # a quote that only partly matches: the repeated words ('If it is a monster, you must fight it') also occur
    # in section 2 below; the match must stay on the section it mostly belongs to.
    q = "Reveal the top card of the doors deck. If it is a monster, you must fight it right away. Then shuffle."
    f = find_quote(pg, q)
    assert f.rects
    assert _bbox(f.rects).y1 <= 60 + 12 * len(RIGHT_LINES) + 2


def test_same_block_word_far_away_is_not_added():
    doc = fitz.open()
    pg = doc.new_page()
    body = "\n".join(["alpha beta gamma"] + [f"filler line number {i} here" for i in range(30)] + ["delta"])
    pg.insert_textbox(fitz.Rect(50, 50, 400, 800), body, fontsize=9)
    first = fitz.Rect(pg.search_for("alpha beta gamma")[0])
    rects, cov = refine_rects(pg, "alpha beta gamma delta".split(), [first])
    assert cov < 1.0 and _bbox(rects).y1 < 100          # 'delta' sits ~30 lines lower: not added


def test_line_ratio_guard_falls_back_to_tight_result(monkeypatch):
    pg = _spread()
    qw = normalize("Reveal the top card").split()
    tight = [fitz.Rect(pg.search_for("Reveal the top card")[0])]
    huge = tight + [fitz.Rect(RIGHT, 60 + 12 * i, 700, 70 + 12 * i) for i in range(1, 12)]
    monkeypatch.setattr(H, "refine_rects", lambda *_a, **_k: (huge, 1.0))
    out = H._finish(pg, qw, H.Found(tight, "exact", 1.0))
    assert out.rects == tight
