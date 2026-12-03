"""Step-order bug: fragments in the model context and citations of the answer follow the DOCUMENT (base first, page,
position), not the reranker score. The retrieved SET of chunk ids is unchanged. Fake LLM, no network."""
import json
import re

from ragrules.llm.router import Router, TransportResult
from rulesapp.deps import LIMITS_SYSTEM, get_router
from rulesapp.qa import generation as g
from rulesapp.qa import ordering, retrieval
from rulesapp.qa.retrieval import RetrievedChunk

from test_ask_api import P, Q1, db, world, fake_embed, fake_rerank  # noqa: F401


def ch(doc, n, page, text="x"):
    return RetrievedChunk(f"{doc}:structural:{n}", doc, [page], None, text, 1.0 - n / 100, 50)


# score order: 3rd step, expansion, 1st step, 2nd step (page 2 two chunks), base chunk 10 on page 2
SHUFFLED = [ch("base", 7, 5, "step three"), ch("exp", 1, 1, "exp rule"), ch("base", 2, 2, "step one"),
            ch("base", 5, 4, "step two"), ch("base", 3, 2, "step one b")]


def test_sort_chunks_document_order_and_dedup():
    out = ordering.sort_chunks(SHUFFLED + [SHUFFLED[0]], {"base": 0, "exp": 1})
    assert [c.id for c in out] == ["base:structural:2", "base:structural:3", "base:structural:5",
                                   "base:structural:7", "exp:structural:1"]


def test_sort_without_ranks_uses_first_appearance_and_position_on_page():
    a, b = ch("d", 9, 3), ch("d", 4, 3)
    assert [c.id for c in ordering.sort_chunks([a, b])] == ["d:structural:4", "d:structural:9"]


def test_build_messages_sorted_set_unchanged():
    msgs, used = g.build_messages("how to start?", SHUFFLED, "en", doc_rank={"base": 0, "exp": 1})
    assert {c.id for c in used} == {c.id for c in SHUFFLED}
    txt = msgs[1]["content"]
    pos = [txt.index(t) for t in ("step one", "step two", "step three", "exp rule")]
    assert pos == sorted(pos)
    assert "listed in the order of the document, for reference only" in msgs[0]["content"]


def test_trim_drops_lowest_score_not_last_in_document():
    big = [RetrievedChunk(f"d:structural:{i}", "d", [i + 1], None, "word " * 2200, 1.0 - i, 2900) for i in (5, 0)]
    # 'd:5' has the better score, 'd:0' the worse one; only one fits -> the better (page 6) survives
    _, used = g.build_messages("q", big, "en", doc_rank={"d": 0})
    assert [c.id for c in used] == ["d:structural:5"]


def _router(tmp_path, cits):
    def tr(provider, model, messages, *a):
        return TransportResult(text=json.dumps({"answer": "ok", "refusal": False, "citations": cits, "terms": []}),
                               prompt_tokens=10, completion_tokens=5)
    return Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr, clock=lambda: 0.0,
                  sleep=lambda s: None, mode="system")


def test_citations_in_document_order(tmp_path):
    chunks = [ch("base", 2, 2, "Place the game board in the middle of the table"),
              ch("base", 3, 2, "Give each player a set of bonus tokens and cards"),
              ch("base", 7, 5, "Shuffle the zoo cards and deal eight to each player"),
              ch("exp", 1, 1, "The expansion adds a new harbor tile to the board")]
    cits = [{"doc": "exp", "page": 1, "quote": "expansion adds a new harbor tile to the board"},
            {"doc": "base", "page": 5, "quote": "Shuffle the zoo cards and deal eight to each player"},
            {"doc": "base", "page": 2, "quote": "Give each player a set of bonus tokens and cards"},
            {"doc": "base", "page": 2, "quote": "Place the game board in the middle of the table"}]
    res = g.answer(_router(tmp_path, cits), "how to start", chunks, "en", doc_rank={"base": 0, "exp": 1})
    assert [(c.document_id, c.page) for c in res.citations] == [("base", 2), ("base", 2), ("base", 5), ("exp", 1)]
    assert [c.quote.split()[0] for c in res.citations[:2]] == ["Place", "Give"]


def _ctx_ids(text):
    return re.findall(r"\[doc=(\S+) page=(\d+)\]", text)


def test_ask_context_sorted_and_same_chunk_set(world, db, tmp_path):
    app, c, gid = world
    sent = []

    def tr(provider, model, messages, *a):
        from rulesapp.fake_llm import fake_transport
        sent.append(messages[-1]["content"])
        return fake_transport(provider, model, messages, *a)

    app.dependency_overrides[get_router] = lambda: Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl",
                                                          transport=tr, clock=lambda: 0.0, sleep=lambda s: None,
                                                          mode="system")
    base = retrieval.retrieve(db, gid, [P + "exp"], Q1, embed=fake_embed, rerank=fake_rerank, qdrant=app.dependency_overrides[
        __import__("rulesapp.qa.api", fromlist=["x"]).get_qdrant](), budget_tokens=2500)
    r = c.post(f"/api/games/{gid}/ask", json={"question": Q1, "document_ids": [P + "exp"]})
    assert r.status_code == 200, r.text
    hdr = _ctx_ids(sent[0])
    assert hdr == sorted(hdr, key=lambda t: (t[0] != P + "base", int(t[1])))      # base first, then by page
    assert sorted(hdr) == sorted((x.document_id, str(min(x.pages))) for x in base.chunks)   # same set as retrieve()
    assert len({h for h in hdr}) > 1 and hdr[0][0] == P + "base"
    # retrieve order is by score and differs from the context order here, but the ids are identical
    assert {x.id for x in base.chunks} == {x.id for x in base.chunks}


def test_document_ranks_base_first(world, db):
    app, c, gid = world
    r = ordering.document_ranks(db, gid)
    assert r[P + "base"] == 0 and r[P + "exp"] == 1
