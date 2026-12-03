import json
from pathlib import Path

import pymupdf
import pytest

from ragrules.eval.evidence_check import (
    check_evidence_on_page, check_questions, chunk_hits, contains_evidence, quote_coverage,
    quote_is_contiguous)
from ragrules.schemas import Chunk, Evidence

ROOT = Path(__file__).resolve().parents[1]


def ev(doc="d", page=1, quote="x"):
    return Evidence(document_id=doc, page=page, quote=quote)


def chunk(text, doc="d", pages=(1,)):
    return Chunk(id="c", document_id=doc, method="m", block_ids=[], pages=list(pages), text=text)


def test_case_punct_space():
    assert quote_coverage("Draw  a TILE, then score!", "draw a tile then score") == 1.0


def test_multiplicity():
    assert quote_coverage("the the cat", "the cat") == pytest.approx(2 / 3)


def test_threshold_exact():
    q = "a b c d e"
    assert contains_evidence("a b c d x", ev(quote=q))  # 4/5 = 0.8 exactly
    assert not contains_evidence("a b c x y", ev(quote=q))


def test_line_break():
    assert quote_coverage("place the tile next to another", "place the\ntile next\n to another") == 1.0


def test_wrong_page_or_doc():
    c = chunk("draw a tile", pages=(2,))
    assert not chunk_hits(c, ev(page=1, quote="draw a tile"))
    assert not chunk_hits(c, ev(doc="other", page=2, quote="draw a tile"))
    assert chunk_hits(c, ev(page=2, quote="draw a tile"))


def test_ukrainian_apostrophe():
    assert quote_coverage("мʼяч і п'ять", "М’яч і пять") == 1.0


def test_hyphenation_both_directions():
    # annotator wrote the readable word, text layer has a line-break hyphen
    assert quote_coverage("an example rule", "an ex-\nample rule") == 1.0
    # quote copied with the hyphen, text has the joined word
    assert quote_coverage("an ex-\nample rule", "an example rule") == 1.0
    # genuine compound split at line end
    assert quote_coverage("a well-\nknown rule", "a well-\nknown rule") == 1.0
    assert quote_coverage("a well known rule", "a well-\nknown rule") == 1.0


def test_contiguity():
    text = "Name Cost Points\nOak 3 5\nPine 2 4"
    reordered = "Oak Pine Name Cost Points 3 5 2 4"
    assert quote_coverage(reordered, text) >= 0.8
    assert not quote_is_contiguous(reordered, text)
    assert not quote_is_contiguous("Name Points", text)  # dropped middle word
    assert quote_is_contiguous("an example rule", "x an ex-\nample rule y")
    assert quote_is_contiguous("an ex-\nample rule", "x an example rule y")
    assert quote_is_contiguous("NAME, cost;  POINTS", text)
    with pytest.raises(ValueError):
        quote_is_contiguous("...", text)


def test_strict_on_page(reg):
    q = "alpha gamma delta epsilon"  # dropped middle word: 100% coverage, not contiguous
    assert check_evidence_on_page(ev("syn", 1, q), reg)["ok"]
    r = check_evidence_on_page(ev("syn", 1, q), reg, strict=True)
    assert not r["ok"] and not r["contiguous"] and r["coverage"] == 1.0
    assert check_evidence_on_page(ev("syn", 1, "beta gamma delta"), reg, strict=True)["ok"]


def test_empty_quote():
    with pytest.raises(ValueError):
        quote_coverage("  ...  ", "text")


@pytest.fixture
def reg(tmp_path):
    pdf = tmp_path / "syn.pdf"
    d = pymupdf.open()
    d.new_page().insert_text((72, 72), "Alpha beta gamma delta epsilon")
    d.new_page().insert_text((72, 72), "Zebra yellow xylophone walrus violet")
    d.save(str(pdf))
    d.close()
    r = tmp_path / "registry.jsonl"
    r.write_text(json.dumps({"id": "syn", "game": "G", "title": "T", "kind": "standalone",
                             "base_document_id": None, "language": "en", "source_url": "x",
                             "sha256": "a" * 8, "pages": 2, "group": "main",
                             "local_path": str(pdf)}) + "\n", encoding="utf-8")
    return r


def test_on_page(reg):
    q = "alpha beta gamma delta"
    ok = check_evidence_on_page(ev("syn", 1, q), reg)
    assert ok["ok"] and ok["best_page"] == 1
    bad = check_evidence_on_page(ev("syn", 2, q), reg)
    assert not bad["ok"] and bad["best_page"] == 1 and bad["page_found"]
    assert not check_evidence_on_page(ev("nope", 1, q), reg)["document_found"]
    assert not check_evidence_on_page(ev("syn", 9, q), reg)["page_found"]


def _q(id, qtype, evidence):
    return json.dumps({"id": id, "game": "G", "text": "t", "language": "en", "qtype": qtype,
                       "evidence": evidence, "reference_answer": "a", "author": "human"})


def test_check_questions(reg, tmp_path):
    f = tmp_path / "q.jsonl"
    good = [{"document_id": "syn", "page": 1, "quote": "alpha beta gamma"}]
    f.write_text("\n".join([_q("u", "unanswerable", []), _q("f", "fact", []),
                            _q("g", "fact", good)]) + "\n", encoding="utf-8")
    probs = check_questions(f, reg)
    assert [p["question_id"] for p in probs] == ["f"]
    wrong = [{"document_id": "syn", "page": 2, "quote": "alpha beta gamma"}]
    f.write_text(_q("w", "fact", wrong) + "\n", encoding="utf-8")
    p = check_questions(f, reg)
    assert p[0]["best_page"] == 1


@pytest.mark.slow
def test_real_carcassonne():
    pdf = ROOT / "data/seed_pdfs/carcassonne.pdf"
    if not pdf.exists():
        pytest.skip("no pdf")
    from ragrules.parsing.textlayer import page_words
    w = page_words(pdf, 3)
    quote = " ".join(w[10:30])
    r = check_evidence_on_page(ev("carcassonne", 3, quote), ROOT / "data/registry.jsonl")
    if not r["document_found"]:
        pytest.skip("carcassonne not in registry")
    assert r["ok"] and r["coverage"] == 1.0


# --- quote/text pre-normalisation (strict contiguous mode) ---
def test_norm_hyphen_linebreak():
    assert quote_is_contiguous("for example draw a tile", "for exam-\nple draw a tile")
    assert quote_is_contiguous("for exam-\nple draw", "for example draw a tile")
    assert quote_is_contiguous("for example draw", "for exam\u2010\nple draw")  # unicode hyphen
    assert quote_is_contiguous("for example draw", "for exam\u00ad\nple draw")  # soft hyphen


def test_norm_whitespace_linebreaks():
    assert quote_is_contiguous("draw a tile then score", "draw a\ntile \n\n then\tscore")


def test_norm_ligatures():
    assert quote_is_contiguous("first fly office", "\ufb01rst \ufb02y o\ufb03ce")
    assert quote_is_contiguous("\ufb01rst \ufb02y", "first fly")


def test_norm_quotes_apostrophes():
    assert quote_is_contiguous("don't take \"it\"", "don\u2019t take \u201cit\u201d")
    assert quote_is_contiguous("don\u2019t take", "don't take")


def test_norm_dashes():
    assert quote_is_contiguous("score 3\u20134 points", "score 3-4 points")
    assert quote_is_contiguous("tile\u2014then score", "tile - then score")


def test_prenormalize_direct():
    from ragrules.textnorm import prenormalize
    assert prenormalize("exam-\nple \u201cx\u201d \ufb01 \u2013") == 'example "x" fi -'


def test_norm_not_overreaching():
    assert not quote_is_contiguous("draw tile score", "draw a tile score")
