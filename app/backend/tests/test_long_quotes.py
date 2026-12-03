"""Long quotes (a whole rules step with follow-up sentences, 150-300 words) must pass every code check (DECISIONS 34)."""
import fitz

from rulesapp.pdf.highlight import find_quote
from rulesapp.qa import cite_align as ca
from rulesapp.qa import generation as g
from rulesapp.qa import quote_translation as qt
from rulesapp.qa.retrieval import RetrievedChunk

from test_cite_align import fake_embed

SENT = ["Place %d tiles on the board next to the market and shuffle the remaining tokens with great care.",
        "Do not place any tiles on the ocean spaces until the second round has started and everybody agreed.",
        "Return the remaining 5 tiles to the box and keep the lid closed during the whole game session."]


def long_text(n_sent=14, seed=0):
    return " ".join(SENT[i % 3] % (i + seed) if "%d" in SENT[i % 3] else SENT[i % 3] + f" Note {i} applies." for i in range(n_sent))


def test_check_citations_long_quote_one_chunk_and_across_two_chunks():
    text = long_text()
    assert 200 <= len(text.split()) <= 320
    half = len(text) // 2
    c1 = RetrievedChunk("c1", "d", [3], None, text, 1.0, 400)
    one = g.check_citations([type("C", (), {"doc": "d", "page": 3, "quote": text})()], [c1])
    assert one[0].verified and one[0].page_match and one[0].chunk_id == "c1"
    a = RetrievedChunk("a", "d", [3], None, text[:half], 1.0, 200)
    b = RetrievedChunk("b", "d", [4], None, text[half:], 1.0, 200)
    other = RetrievedChunk("x", "other", [1], None, "unrelated words here", 1.0, 5)
    q = type("C", (), {"doc": "d", "page": 3, "quote": text})()
    res = g.check_citations([q], [a, other, b])               # not adjacent in the list (other document between)
    assert res[0].verified is False
    res = g.check_citations([q], [a, b])                      # adjacent: spans the boundary
    assert res[0].verified and res[0].chunk_id in ("a", "b")
    wrong = type("C", (), {"doc": "d", "page": 3, "quote": "completely different invented sentence " * 40})()
    assert g.check_citations([wrong], [a, b])[0].verified is False


def test_translation_check_accepts_long_quote():
    orig = long_text(12)
    tr = " ".join(orig.split()).replace("Place", "Покладіть").replace("tiles", "плиток")   # same numbers, similar length
    ok, flag = qt.finalize(orig, tr, skip=False)
    assert flag is True and ok
    dropped = " ".join(orig.split()[:40])                       # half of the content gone: length ratio fails
    assert qt.finalize(orig, dropped, skip=False)[1] is False


def test_prompt_has_no_citation_caps():
    s = g.SYSTEM_TEMPLATE + g.SEQUENCE_ADDENDUM
    assert "1-3 items" not in s and "up to 6" not in s and "one sentence at most" not in s
    assert "STATES SOMETHING TAKEN FROM THE RULES" in s and "WHOLE step" in s and "WHOLE \"quote\"" in s
    assert g.PROMPT_VERSION == "app-answer-v14"


def test_cite_align_long_quote_still_attaches():
    quote = long_text(10)
    text = "Place 0 tiles on the board next to the market. Something else entirely about scoring."
    spans = ca.align(text, [{"quote": quote}], "en", embed=fake_embed)
    assert spans and spans[0].citation_indexes == [0]


def _page(paragraph, width=330):
    d = fitz.open()
    p = d.new_page()
    p.insert_textbox(fitz.Rect(40, 40, 40 + width, 800), paragraph, fontsize=9)
    return d


def test_highlight_long_quote_exact_and_approx():
    text = long_text(10)                                       # ~150-200 words, dozens of lines in a narrow column
    d = _page(text, width=200)
    assert len(d[0].get_text().splitlines()) > 20
    f = find_quote(d[0], text)
    assert f.kind == "exact" and f.rects
    words = text.split()
    altered = " ".join(w if i % 17 else "zzz%d" % i for i, w in enumerate(words))    # ~6% words differ
    f = find_quote(d[0], altered)
    assert f.kind in ("exact", "approx") and f.coverage and f.coverage >= 0.9 and f.rects
