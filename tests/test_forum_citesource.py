"""Citation source = the confirming fragment only (not the model's `doc`, which is a prompt number)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragrules.forum import pipeline as pl, review as rv  # noqa: E402
from ragrules.forum.citesource import attribute  # noqa: E402

PDF = {"chunk_id": "g:1", "document_id": "g", "page": 4, "section_path": [],
       "text": "each player draws three cards at the start of every round"}
BGG = pl.forum_ctx({"source": "bgg", "ref": "bgg-9", "frag_id": "bgg-9-1-0", "thread_id": "9", "post_id": "1",
                    "author": "bob", "date": "2020", "title": "T", "url": "u",
                    "text": "the dealer must shuffle the discard pile before reshuffling the deck"})
SE = pl.forum_ctx({"source": "se", "ref": "se-5", "frag_id": "se-5-6-0", "thread_id": "5", "post_id": "6",
                   "author": "amy", "title": "Q", "url": "https://x/a/6", "accepted": True, "score": 3,
                   "text": "Question: Q\nAnswer: tokens are returned to the bank when a player passes the turn"})
CTX = [PDF, BGG, SE]


def ans(*quotes_with_doc):
    return "Answer. " + " ".join(f"“{q}” [{d}, p. 1]" for q, d in quotes_with_doc)


def test_kinds_by_confirming_fragment_not_by_doc_number():
    a = ans(("the dealer must shuffle the discard pile before reshuffling", "2"),      # bgg quote, cited as number
            ("each player draws three cards at the start of every round", "g"),
            ("tokens are returned to the bank when a player passes the turn", "3"),
            ("the dragon eats all tokens on the board every single turn", "g"))
    cits = pl.analyse_citations(a, CTX)
    assert [c["source_kind"] for c in cits] == ["bgg", "pdf", "se", "unverified"]
    assert cits[0]["source_ref"].startswith("Форум BGG: тема 9")
    assert cits[1]["source_ref"] == "PDF правил: g, с. 4"
    assert "CC BY-SA" in cits[2]["source_ref"] and "amy" in cits[2]["source_ref"]
    assert cits[3]["source_ref"] == "не підтверджено" and not cits[3]["verified"]


def test_pdf_doc_cited_for_forum_quote_is_still_forum():
    c = attribute("the dealer must shuffle the discard pile before reshuffling the deck", CTX)
    assert c["source_kind"] == "bgg"


def test_tie_goes_to_first_and_missing_data_label():
    twin = dict(PDF, chunk_id="g:2", page=9)
    assert attribute("each player draws three cards at the start", [PDF, twin])["source_ref"].endswith("с. 4")
    assert attribute("nothing like this", CTX, missing=True)["source_ref"] == "не підтверджено (немає даних)"


def test_review_line_uses_source_ref_and_migration():
    line = rv._source_line({"quote": "q", "verified": True, "source_kind": "bgg", "source_ref": "Форум BGG: x"})
    assert "Форум BGG: x" in line and "PDF правил" not in line
    old = "## 1. G (EN) — `q1`\n\n**Оцінка A:** корисно\n\n**Оцінка B:** \n\n## 2. H — `q2`\n\n**Оцінка A:** \n"
    new = "## 1. G (EN) — `q1`\n\n**Оцінка A:** \n\n**Оцінка B:** \n\n## 2. H — `q2`\n\n**Оцінка A:** \n"
    md, n = rv.migrate_ratings(old, new)
    assert n == 1 and "**Оцінка A:** корисно" in md and rv.parse_review(md)["q1"]["A"] == "useful"


def test_recompute_no_llm_no_network(monkeypatch, tmp_path):
    import socket
    from types import SimpleNamespace
    from ragrules.forum import recompute as rc

    def boom(*a, **k):
        raise AssertionError("network/LLM touched")
    monkeypatch.setattr(socket, "socket", boom)
    q = SimpleNamespace(text="q?", language="en")
    rec = {"question_id": "q1", "configs": {"both": {
        "answer": ans(("the dealer must shuffle the discard pile before reshuffling", "2")),
        "context_ids": ["g:1", "bgg-9-1-0"], "citations": [{"quote": "the dealer must shuffle the discard pile "
                                                            "before reshuffling", "source": "pdf"}]},
        "bgg_only": {"same_as": "both", "reason": "x"}}}
    # forum fragment text from the (fake) index, as rebuilt from cache
    idx = {"bgg-9-1-0": {"source": "bgg", "ref": "bgg-9", "frag_id": "bgg-9-1-0", "thread_id": "9", "post_id": "1",
                         "author": "bob", "title": "T", "url": "u",
                         "text": "the dealer must shuffle the discard pile before reshuffling the deck"}}
    st = rc.recompute_state([rec], {"q1": {"g:1": PDF}}, idx, {"q1": q}, 1600)
    assert st["pdf_to_forum"] == 1 and st["kinds"]["bgg"] == 1 and not st["ctx_mismatch"]
    assert rec["configs"]["both"]["citations"][0]["source_kind"] == "bgg"
    rec["configs"]["both"]["context_ids"].append("bgg-0-0-0")          # unavailable fragment
    rec["configs"]["both"]["answer"] = ans(("completely invented quotation of many words here", "g"))
    rec["configs"]["both"]["citations"] = [{"quote": "completely invented quotation of many words here", "source": "pdf"}]
    st = rc.recompute_state([rec], {"q1": {"g:1": PDF}}, idx, {"q1": q}, 1600)
    assert st["no_data"] and st["unverified"] == 1


def test_analysis_counts_by_source_kind():
    from ragrules.forum import analysis as an
    recs = [{"triggered": True, "configs": {"both": {"answer": "a", "citations": [
        {"source_kind": "bgg"}, {"source_kind": "pdf"}, {"source_kind": "unverified"}]},
        "bgg_only": {"same_as": "both"}}}]
    d = an.citation_sources(recs)["both"]
    assert d["bgg"] == 1 and d["pdf"] == 1 and d["unverified"] == 1 and d["with_forum_citation"] == 1
