import json

from ragrules.enrich import edges as E
from ragrules.schemas import Block, Chunk, Document


def ch(i, text, path, pages=(1,), blocks=None):
    return Chunk(id=f"d:s:{i}", document_id="d", method="s", block_ids=blocks or [f"d:b{i}"], pages=list(pages),
                 section_path=path, text=text)


def blk(i, text):
    return Block(id=f"d:b{i}", document_id="d", page=1, bbox=(0, 0, 1, 1), text=text, region="text", parser="t", order=i)


def by_type(edges, t):
    return [e for e in edges if e.type == t]


def test_parent_hierarchy():
    cs = [ch(0, "Setup", ["Setup"]), ch(1, "Players", ["Setup", "Players"]), ch(2, "more", ["Setup", "Players"]),
          ch(3, "deep", ["Setup", "Players", "Teams"], ),
          ch(4, "x", ["Orphan", "Child"])]           # 'Orphan' has no head chunk
    p = {(e.src_chunk_id, e.dst_chunk_id) for e in E.parent_edges(cs)}
    assert p == {("d:s:1", "d:s:0"), ("d:s:2", "d:s:1"), ("d:s:3", "d:s:1")}


def test_explicit_ref_page_appendix_name_almanac_and_unresolved():
    cs = [ch(0, "Intro. See page 3 for details. (p. 9) Also see Appendix B and see ‘Trading’. "
                "See the Almanac. Refer to page 40.", ["Intro"], pages=[1]),
          ch(1, "Trading text", ["Game", "Trading"], pages=[2]),
          ch(2, "Pg3", ["Game", "Other"], pages=[3]),
          ch(3, "B stuff", ["Appendix B"], pages=[9]),
          ch(4, "Almanac text", ["Almanac"], pages=[10])]
    edges, st = E.explicit_ref_edges(cs)
    dst = {e.dst_chunk_id for e in edges}
    assert dst == {"d:s:2", "d:s:3", "d:s:1", "d:s:4"}       # p.3, p.9 (-> chunk 3), Appendix B, Trading, Almanac
    assert st["refs_found"] == 6 and st["refs_unresolved"] == 1       # page 40 does not exist
    assert all(len(e.evidence) <= 200 and e.source == "rule" for e in edges)


def test_explicit_ref_no_self_link():
    cs = [ch(0, "See page 1 now.", ["A"], pages=[1])]
    assert E.explicit_ref_edges(cs)[0] == []


def glossary_chunks():
    return [ch(0, "Glossary\nMeeple: a wooden follower.\nRoad - a path between cities.\nAnd: bad one.", ["Glossary"], pages=[8]),
            ch(1, "Place a meeple on the board, then a Meeple again. A road is built.", ["Play"]),
            ch(2, "Nothing here", ["Play2"])]


def test_term_def_and_short_term_skipped():
    cs = glossary_chunks()
    assert set(E.glossary_terms(cs)) == {"Meeple", "Road"}      # 'And' < 4 chars
    ed = E.term_def_edges(cs)
    assert [(e.src_chunk_id, e.dst_chunk_id) for e in ed] == [("d:s:1", "d:s:0")]   # one edge per (src, dst)
    assert ed[0].type == "term_def" and ed[0].source == "rule"


def test_term_def_fanout_limit():
    cs = [ch(0, "Glossary", ["Glossary"])]
    cs += [ch(i + 1, f"Glossary\nTerm{n}: definition here.", ["Glossary", n]) for i, n in enumerate("abcde")]
    src = ch(9, "Terma Termb Termc Termd Terme all here", ["Play"])
    assert len(E.term_def_edges(cs + [src], fanout=3)) == 3
    assert len(E.term_def_edges(cs + [src], fanout=10)) == 5


def test_expansion_edges():
    base = [ch(0, "a", ["Setup"]), ch(1, "b", ["Scoring the Game"]), ch(2, "c", ["Roads"])]
    exp = [ch(0, "x", ["Setup"]), ch(1, "y", ["Scoring"]), ch(2, "z", ["New Dragons"]), ch(3, "w", ["Scoring the Game"])]
    ed = E.expansion_edges(exp, base)
    assert {(e.src_chunk_id, e.dst_chunk_id) for e in ed} == {("d:s:0", "d:s:0"), ("d:s:3", "d:s:1")}
    # 'Scoring' vs 'Scoring the Game': content words {scoring} vs {scoring, game} = 0.5 < 0.6 -> no edge


def exc_setup():
    blocks = [blk(0, "A player draws two cards at the start of each turn."),
              blk(1, "However, a player with no cards in hand draws three cards instead of two."),
              blk(2, "Dice are rolled to produce resources."), blk(3, "Unrelated words entirely here.")]
    chunks = [ch(i, b.text, ["Turn"], blocks=[b.id]) for i, b in enumerate(blocks)]
    types = {"d:b0": ("rule", "llm", None), "d:b1": ("exception", "llm", None), "d:b2": ("rule", "rule", None),
             "d:b3": ("rule", "rule", None)}
    return blocks, chunks, types


def test_exception_plan_and_limits():
    blocks, chunks, types = exc_setup()
    reqs = E.plan_exception_requests(chunks, blocks, types)
    assert len(reqs) == 1 and reqs[0]["src"].id == "d:s:1"
    assert reqs[0]["cands"][0].id == "d:s:0"                    # lexically nearest first
    assert len(reqs[0]["cands"]) <= 5
    from ragrules.enrich import typing_context as tc
    assert tc._est(reqs[0]["messages"]) + E.EXC_MCT <= 6000


def test_exception_request_fits_6k_with_huge_chunks():
    from ragrules.enrich import typing_context as tc
    big = "card draw turn " * 2000
    blocks = [blk(0, big), blk(1, "However, " + big)] + [blk(i, big + str(i)) for i in range(2, 9)]
    chunks = [ch(i, b.text, ["T"], blocks=[b.id]) for i, b in enumerate(blocks)]
    types = {b.id: ("rule", "rule", None) for b in blocks}
    types["d:b1"] = ("exception", "llm", None)
    reqs = E.plan_exception_requests(chunks, blocks, types)
    assert reqs and all(tc._est(r["messages"]) + E.EXC_MCT <= 6000 for r in reqs)


def test_exception_answer_evidence_check():
    blocks, chunks, types = exc_setup()
    req = E.plan_exception_requests(chunks, blocks, types)[0]
    good = json.dumps({"exception_of": "c1", "evidence": "a player with no cards in hand draws three cards instead of two"})
    e = E.parse_exception_answer(req, good)
    assert e and (e.src_chunk_id, e.dst_chunk_id, e.type, e.source) == ("d:s:1", req["cands"][0].id, "exception_of", "llm")
    bad = json.dumps({"exception_of": "c1", "evidence": "the moon is made of green cheese and nobody knows"})
    assert E.parse_exception_answer(req, bad) is None
    assert E.parse_exception_answer(req, json.dumps({"exception_of": None, "evidence": "x"})) is None
    assert E.parse_exception_answer(req, json.dumps({"exception_of": "c9", "evidence": "a player draws"})) is None
    assert E.parse_exception_answer(req, "not json") is None


class FakeRouter:
    def __init__(self, text):
        self.text, self.calls = text, []

    def model_for(self, role):
        return "fake-model"

    def complete(self, model, messages, mct, operation, **kw):
        self.calls.append((mct, operation, kw))
        return type("R", (), {"text": self.text})()


def test_build_edges_with_fake_router_no_duplicates_and_deterministic():
    blocks, chunks, types = exc_setup()
    ans = json.dumps({"exception_of": "c1", "evidence": "draws three cards instead of two"})
    r1, r2 = FakeRouter(ans), FakeRouter(ans)
    st1, st2 = {}, {}
    e1 = E.build_edges(chunks, blocks, types, None, r1, complete_kwargs={"allow_fallback": False}, stats=st1)
    e2 = E.build_edges(list(chunks), blocks, types, None, r2, stats=st2)
    assert [x.model_dump() for x in e1] == [x.model_dump() for x in e2]
    keys = [(x.type, x.src_chunk_id, x.dst_chunk_id) for x in e1]
    assert len(keys) == len(set(keys))
    assert st1["by_type"].get("exception_of") == 1 and st1["by_source"]["llm"] == 1
    assert r1.calls[0][0] == E.EXC_MCT and r1.calls[0][2]["allow_fallback"] is False
    assert st1["exception_max_request_tokens"] <= 6000


def test_build_edges_without_router_only_plans():
    blocks, chunks, types = exc_setup()
    st = {}
    ed = E.build_edges(chunks, blocks, types, Document(id="d", game="g", title="t", kind="standalone", language="en",
                                                       source_url="u", sha256="s", pages=1), None, stats=st)
    assert st["exception_requests"] == 1 and not by_type(ed, "exception_of")


def test_build_edges_expansion_only_for_addons():
    base = [ch(0, "a", ["Setup"])]
    exp = [ch(0, "x", ["Setup"])]
    mk = lambda k: Document(id="d", game="g", title="t", kind=k, language="en", source_url="u", sha256="s", pages=1)
    assert by_type(E.build_edges(exp, [], {}, mk("expansion"), base_chunks=base), "expansion_modifies")
    assert not by_type(E.build_edges(exp, [], {}, mk("standalone"), base_chunks=base), "expansion_modifies")


# ----------------------------------------------------------------------------- T6.2c cross-document / glossary
def dch(doc, i, text, path, pages=(1,)):
    return Chunk(id=f"{doc}:s:{i}", document_id=doc, method="s", block_ids=[f"{doc}:b{i}"], pages=list(pages),
                 section_path=path, text=text)


def meta(i, kind, title=None, base=None, game="Wingspan"):
    return {"id": i, "title": title or i, "kind": kind, "game": game, "base_document_id": base}


def test_cross_doc_appendix_and_game_named_appendix():
    main = [dch("ws", 0, "Setup. For bird powers see Appendix. Also the Wingspan Appendix lists cards.", ["Setup"]),
            dch("ws", 1, "See the Almanac for details.", ["Play"])]
    appx = [dch("ws-appendix", 0, "Intro", ["Wingspan Appendix"]), dch("ws-appendix", 1, "Brown power", ["Brown"])]
    sib = [(meta("ws-appendix", "appendix", "Wingspan Appendix Rulebook", "ws"), appx)]
    edges, st = E.explicit_ref_edges(main, sib, meta("ws", "standalone"))
    assert {(e.src_chunk_id, e.dst_chunk_id) for e in edges} == {("ws:s:0", "ws-appendix:s:0")}
    assert all("[-> ws-appendix]" in e.evidence and "ambiguous" not in e.evidence for e in edges)
    assert st["refs_cross_doc"] == 2 and st["refs_unresolved"] == 1       # 'Almanac' has no almanac sibling
    assert st["refs_found"] == 3


def test_cross_doc_appendix_letter_picks_heading():
    main = [dch("g", 0, "See Appendix B for icons.", ["Rules"])]
    appx = [dch("g-appx", 0, "A text", ["Appendix A"]), dch("g-appx", 1, "B text", ["Appendix B Icons"])]
    sib = [(meta("g-appx", "appendix", game="G"), appx)]
    edges, _ = E.explicit_ref_edges(main, sib, meta("g", "standalone", game="G"))
    assert [e.dst_chunk_id for e in edges] == ["g-appx:s:1"]


def test_cross_doc_ambiguous_marks_all_candidates():
    main = [dch("g", 0, "Please see the Appendix.", ["Rules"])]
    sib = [(meta("g-a1", "appendix", game="G"), [dch("g-a1", 0, "x", ["X"])]),
           (meta("g-a2", "appendix", game="G"), [dch("g-a2", 0, "y", ["Y"])]),
           (meta("g-exp", "expansion", game="G"), [dch("g-exp", 0, "z", ["Z"])])]
    edges, st = E.explicit_ref_edges(main, sib, meta("g", "standalone", game="G"))
    assert sorted(e.dst_chunk_id for e in edges) == ["g-a1:s:0", "g-a2:s:0"]
    assert all("; ambiguous]" in e.evidence for e in edges) and st["refs_cross_ambiguous"] == 2


def test_internal_target_wins_over_sibling():
    main = [dch("g", 0, "See Appendix.", ["Rules"]), dch("g", 1, "own", ["Appendix"])]
    sib = [(meta("g-appendix", "appendix", game="G"), [dch("g-appendix", 0, "x", ["X"])])]
    edges, st = E.explicit_ref_edges(main, sib, meta("g", "standalone", game="G"))
    assert [e.dst_chunk_id for e in edges] == ["g:s:1"] and st["refs_cross_doc"] == 0


def test_base_game_reference_only_from_addon():
    txt = [dch("x", 0, "Use the rules of the base game here. Then see the rulebook.", ["A"])]
    base = [dch("b", 0, "base", ["Intro"])]
    sib = [(meta("b", "standalone", game="G"), base)]
    edges, st = E.explicit_ref_edges(txt, sib, meta("x", "expansion", base="b", game="G"))
    assert {e.dst_chunk_id for e in edges} == {"b:s:0"} and st["refs_cross_doc"] == 2
    edges2, st2 = E.explicit_ref_edges(txt, [], meta("b", "standalone", game="G"))      # base doc: ignored, not counted
    assert edges2 == [] and st2["refs_found"] == 0


def test_cross_doc_no_sibling_stays_unresolved_and_build_edges_wires_siblings():
    main = [dch("ws", 0, "See Appendix.", ["Setup"])]
    edges, st = E.explicit_ref_edges(main, [], meta("ws", "standalone"))
    assert edges == [] and st["refs_unresolved"] == 1
    sib = [(meta("ws-appendix", "appendix"), [dch("ws-appendix", 0, "a", ["A"])])]
    d = Document(id="ws", game="Wingspan", title="t", kind="standalone", language="en", source_url="u", sha256="s", pages=1)
    out = E.build_edges(main, [], {}, d, siblings=sib)
    assert any(e.type == "explicit_ref" and e.dst_chunk_id == "ws-appendix:s:0" for e in out)


def test_glossary_entry_headings_almanac_style():
    cs = [dch("c", 0, "Almanac intro", ["Almanac"]), dch("c", 1, "B", ["Almanac", "B"]),
          dch("c", 2, "You may build on your turn.\nHint: nothing.", ["Almanac", "build (buildinG)"]),
          dch("c", 3, "The coast is a frame piece.", ["Almanac", "CoasT"]),
          dch("c", 4, "Place a Coast tile, then build.", ["Play"])]
    terms = E.glossary_terms(cs)
    assert set(terms) == {"build", "buildinG", "CoasT"}               # 'B' and the 'Hint' label are not terms
    assert terms["build"].id == "c:s:2" and terms["CoasT"].id == "c:s:3"
    ed = E.term_def_edges(cs)
    assert {(e.src_chunk_id, e.dst_chunk_id) for e in ed} == {("c:s:4", "c:s:3"), ("c:s:4", "c:s:2")}


def test_glossary_none_when_no_glossary_heading():
    cs = [dch("d", 0, "Meeple: a follower.\nRoad - a path.", ["Setup"])]
    assert E.glossary_terms(cs) == {}


def test_glossary_entries_under_one_letter_heading():
    cs = [dch("c", 0, "x", ["D"]), dch("c", 1, "Domestic trade is trade between players.", ["D", "domesTiC Trade"]),
          dch("c", 2, "Plain text about domestic trade here.", ["Play"])]
    assert set(E.glossary_terms(cs)) == {"domesTiC Trade"}
    assert [(e.src_chunk_id, e.dst_chunk_id) for e in E.term_def_edges(cs)] == [("c:s:2", "c:s:1")]
