import numpy as np
import pytest

from ragrules.chunking import METHODS, chunk_document
from ragrules.chunking.sentences import block_sentences
from ragrules.chunking.structural import est_tokens
from ragrules.eval.chunk_eval import chunk_boundary_metrics, ref_sentences, section_correctness
from ragrules.schemas import Block


def fake_embed(texts):
    # deterministic: topic = first letter of first word; same topic -> same vector
    out = []
    for t in texts:
        v = np.zeros(8)
        v[ord(t[0].lower()) % 8] = 1.0
        out.append(v)
    return np.array(out)


def mk(per_page_order=True, pages=6, per=5, sents=4):
    out, n = [], 0
    for p in range(1, pages + 1):
        if p % 2 == 1:
            out.append(Block(id=f"d:{n}", document_id="d", page=p, bbox=(0, 0, 1, 1), text=f"Heading {p}",
                             region="title", header_level=1, section_path=[], parser="t", order=-1 if False else 0))
            n += 1
        for j in range(per):
            text = " ".join(f"Alpha{p}x{j}s{k} word word word word word word word word word word."
                            for k in range(sents))
            out.append(Block(id=f"d:{n}", document_id="d", page=p, bbox=(0, 0, 1, 1), text=text, region="text",
                             section_path=[], parser="t", order=j + 1 if per_page_order else n))
            n += 1
    out.append(Block(id="d:hf", document_id="d", page=1, bbox=(0, 0, 1, 1), text="PAGE NUMBER 1", region="header_footer",
                     section_path=[], parser="t", order=99))
    out.append(Block(id="d:pic", document_id="d", page=1, bbox=(0, 0, 1, 1), text="picture text", region="picture",
                     section_path=[], parser="t", order=98))
    return out


def run(method, blocks, **extra):
    kw = {"embed_fn": fake_embed} if method == "semantic" else {}
    kw.update(extra)
    return chunk_document(blocks, method, **kw)


@pytest.mark.parametrize("method", METHODS)
def test_ids_deterministic_and_method(method):
    a, b = run(method, mk()), run(method, mk())
    assert [c.id for c in a] == [c.id for c in b] == [f"d:{method}:{i}" for i in range(len(a))]
    assert [c.text for c in a] == [c.text for c in b]
    assert all(c.method == method for c in a) and len(a) > 1


@pytest.mark.parametrize("method", METHODS)
def test_skips_picture_and_header_footer(method):
    for c in run(method, mk()):
        assert "d:hf" not in c.block_ids and "d:pic" not in c.block_ids
        assert "PAGE NUMBER" not in c.text and "picture text" not in c.text


@pytest.mark.parametrize("method", METHODS)
def test_no_page_mixing_with_restarting_order(method):
    shuffled = list(reversed(mk(True)))     # file order must not matter either
    extra = {"size": 100, "overlap": 10} if method == "fixed" else {}
    for c in run(method, shuffled, **extra):
        assert max(c.pages) - min(c.pages) <= 1, (method, c.id, c.pages)
    # chunk page lists must be non-decreasing across the document
    firsts = [min(c.pages) for c in run(method, mk(True), **extra)]
    assert firsts == sorted(firsts)


def test_size_bounds():
    bl = mk()
    fx = chunk_document(bl, "fixed")
    assert all(est_tokens(c.text) <= 500 for c in fx)
    assert est_tokens(fx[0].text) == 500
    rc = chunk_document(bl, "recursive")
    assert all(est_tokens(c.text) <= 400 for c in rc)
    assert sum(est_tokens(c.text) >= 200 for c in rc) >= len(rc) - 2
    sm = chunk_document(bl, "semantic", embed_fn=fake_embed)
    assert all(est_tokens(c.text) <= 400 for c in sm)
    st = chunk_document(bl, "structural")
    assert all(est_tokens(c.text) <= 512 for c in st)


def test_recursive_and_semantic_split_oversize_block():
    long = Block(id="x", document_id="d", page=1, bbox=(0, 0, 1, 1),
                 text=" ".join(f"Sentence number {i} has some words in it." for i in range(300)),
                 region="text", section_path=[], parser="t", order=0)
    for m in ("recursive", "semantic"):
        cs = run(m, [long])
        assert len(cs) > 3 and all(est_tokens(c.text) <= 400 for c in cs)
        assert all(c.text.rstrip().endswith(".") for c in cs)     # cut at sentence ends


def test_semantic_boundary_at_similarity_drop():
    # two topics (letters a / b), 15 sentences each of ~14 tokens; percentile boundary must fall between them
    s = [f"Alpha sentence {i} " + "w " * 9 + "end." for i in range(15)] + \
        [f"Bravo sentence {i} " + "w " * 9 + "end." for i in range(15)]
    b = Block(id="x", document_id="d", page=1, bbox=(0, 0, 1, 1), text=" ".join(s), region="text",
              section_path=[], parser="t", order=0)
    cs = chunk_document([b], "semantic", embed_fn=fake_embed, min_tokens=20)
    assert any(c.text.startswith("Bravo") for c in cs)


def test_sentence_continuation_across_blocks():
    a = Block(id="a", document_id="d", page=1, bbox=(0, 0, 1, 1), text="The player draws a card and then",
              region="text", section_path=[], parser="t", order=0)
    b = Block(id="b", document_id="d", page=1, bbox=(0, 0, 1, 1), text="plays it. Next sentence here.",
              region="text", section_path=[], parser="t", order=1)
    s = block_sentences([a, b])
    assert s[0].text == "The player draws a card and then plays it." and s[0].block_ids == ["a", "b"]


def test_unknown_method():
    with pytest.raises(ValueError):
        chunk_document(mk(), "nope")


def test_boundary_metrics_values():
    bl = mk(pages=2, per=3, sents=3)
    refs = ref_sentences(bl)
    st = chunk_document(bl, "structural")
    m = chunk_boundary_metrics(st, refs)
    assert m["sentence_cut_rate"] == 0 and m["end_mid_rate"] == 0 and m["sentence_lost_rate"] == 0
    fx = chunk_document(bl, "fixed", size=40, overlap=4)
    m2 = chunk_boundary_metrics(fx, refs)
    assert m2["sentence_cut_rate"] > 0 and m2["end_mid_rate"] > 0
    assert m2["tokens_max"] <= 40


def test_section_correctness():
    bl = [Block(id="t", document_id="d", page=1, bbox=(0, 0, 100, 10), text="Turn overview", region="title",
                header_level=1, section_path=[], parser="t", order=0),
          Block(id="p", document_id="d", page=1, bbox=(0, 20, 100, 60), text="Roll the dice now.",
                region="text", section_path=[], parser="t", order=1)]
    ch = chunk_document(bl, "structural")
    gold = {"page": 1, "blocks": [
        {"block_id": "g0", "bbox": [0, 0, 100, 10], "region": "title", "section": "Turn Overview"},
        {"block_id": "g1", "bbox": [0, 20, 100, 60], "region": "text", "section": "Turn Overview"},
        {"block_id": "g2", "bbox": [0, 20, 100, 60], "region": "text", "section": "Other"},
        {"block_id": "g3", "bbox": [0, 20, 100, 60], "region": "text", "section": "X", "ambiguous": True}]}
    rows = section_correctness(gold, bl, ch)
    assert [r["block_strict"] for r in rows] == [True, True, False]
    assert [r["chunk_strict"] for r in rows] == [True, True, False]
    assert not rows[2]["block_fuzzy"]


def test_heading_match_and_block_paths():
    from ragrules.eval.chunk_eval import heading_match
    from ragrules.chunking.structural import block_section_paths
    assert heading_match("bird powers", "bird powers food related")
    assert heading_match("2 trade", "2 trade y")
    assert not heading_match("cities", "ending the game")
    bl = [Block(id="a", document_id="d", page=1, bbox=(0, 0, 1, 1), text="Setup", region="title", header_level=1,
                section_path=[], parser="t", order=0),
          Block(id="b", document_id="d", page=1, bbox=(0, 0, 1, 1), text="Sub step", region="title", header_level=2,
                section_path=[], parser="t", order=1),
          Block(id="c", document_id="d", page=2, bbox=(0, 0, 1, 1), text="Body text.", region="text",
                section_path=[], parser="t", order=0)]
    assert block_section_paths(bl) == {"a": ["Setup"], "b": ["Setup", "Sub step"], "c": ["Setup", "Sub step"]}
