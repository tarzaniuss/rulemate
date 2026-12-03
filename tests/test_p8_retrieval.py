import numpy as np

from ragrules.chunking.structural import HARD_CAP, TARGET, chunk_blocks, est_tokens
from ragrules.embed.dense import embed_texts
from ragrules.eval.retrieval import (all_recall_at_k, bootstrap_ci, evidence_ranks, paired_diff_ci,
                                     recall_at_k, reciprocal_rank)
from ragrules.retrieve.dense import scope_docs
from ragrules.schemas import Block, Chunk, Evidence, Question


def blk(i, text, region="text", level=None, page=1, doc="d"):
    return Block(id=f"{doc}:{i}", document_id=doc, page=page, bbox=(0, 0, 1, 1), text=text, region=region,
                 header_level=level, parser="t", order=i)


def sent(n, tag="w"):
    return " ".join(f"{tag}{i} word." if i % 5 == 4 else f"{tag}{i}" for i in range(n))


def test_section_path_and_skip():
    bs = [blk(0, "Setup", "title", 1), blk(1, sent(100)), blk(2, "Page 3", "header_footer"),
          blk(3, "Dealing", "title", 2), blk(4, sent(100, "x")), blk(5, "Scoring", "title", 1), blk(6, sent(100, "y"))]
    ch = chunk_blocks(bs)
    assert [c.section_path for c in ch] == [["Setup"], ["Setup", "Dealing"], ["Scoring"]]
    assert all("Page 3" not in c.text for c in ch)
    assert [c.id for c in ch] == ["d:structural:0", "d:structural:1", "d:structural:2"]


def test_tiny_section_merged_and_order():
    bs = [blk(0, "A", "title", 1), blk(1, "short text."), blk(2, "B", "title", 1), blk(3, "more text.", page=2)]
    ch = chunk_blocks(bs)
    assert len(ch) == 1 and ch[0].pages == [1, 2] and ch[0].block_ids == ["d:0", "d:1", "d:2", "d:3"]
    assert ch[0].text.index("short") < ch[0].text.index("more")


def test_size_cap_and_sentences():
    big = " ".join(f"Sentence number {i} is here." for i in range(300))
    ch = chunk_blocks([blk(0, big)])
    assert len(ch) > 1
    assert all(est_tokens(c.text) <= TARGET + 10 for c in ch)
    assert all(c.text.rstrip().endswith(".") for c in ch)
    nosent = " ".join(f"w{i}" for i in range(2000))
    ch = chunk_blocks([blk(0, nosent)])
    assert all(est_tokens(c.text) <= HARD_CAP for c in ch)
    assert sum(len(c.text.split()) for c in ch) == 2000


def test_packing_respects_target():
    bs = [blk(i, sent(120, f"b{i}")) for i in range(10)]
    ch = chunk_blocks(bs)
    assert all(est_tokens(c.text) <= TARGET for c in ch)
    assert sum(len(c.block_ids) for c in ch) == 10


def mk(cid, doc, pages, text):
    return Chunk(id=cid, document_id=doc, method="structural", block_ids=[], pages=pages, text=text)


EV1 = Evidence(document_id="d", page=2, quote="keep up to five bird cards and discard the others")
EV2 = Evidence(document_id="d", page=3, quote="the player with the most food tokens wins the game")


def test_ranks_and_metrics():
    ret = [mk("a", "d", [1], "nothing here"),
           mk("b", "d", [2], "You keep up to five bird cards and discard the others."),
           mk("c", "other", [2], "keep up to five bird cards and discard the others"),   # wrong document
           mk("d", "d", [3], "the player with the most food tokens wins the game")]
    r = evidence_ranks(ret, [EV1, EV2])
    assert r == [2, 4]
    assert recall_at_k(r, 1) == 0 and recall_at_k(r, 2) == 1
    assert all_recall_at_k(r, 3) == 0 and all_recall_at_k(r, 4) == 1
    assert reciprocal_rank(r) == 0.5
    assert reciprocal_rank([None]) == 0 and all_recall_at_k([], 5) == 0
    assert evidence_ranks(ret[2:3], [EV1]) == [None]  # wrong doc never hits


def test_one_chunk_hits_both():
    c = mk("x", "d", [2, 3], "keep up to five bird cards and discard the others. the player with the most food tokens wins the game")
    assert evidence_ranks([c], [EV1, EV2]) == [1, 1]


def test_bootstrap_deterministic():
    v = [1, 0, 1, 1, 0, 1, 0, 0, 1, 1]
    assert bootstrap_ci(v, 500, 1) == bootstrap_ci(v, 500, 1)
    m, lo, hi = bootstrap_ci(v, 500, 1)
    assert m == 0.6 and lo <= m <= hi
    assert bootstrap_ci([1, 1, 1], 100, 0) == (1.0, 1.0, 1.0)
    m, lo, hi = paired_diff_ci([1, 1, 0, 1], [0, 1, 0, 0], 300, 0)
    assert m == 0.5 and lo <= 0.5 <= hi


def test_scope_filter_semantics():
    gd = {"G": ["g", "g-exp", "g-app"], "H": ["h"]}
    dg = {"g": "G", "g-exp": "G", "g-app": "G", "h": "H"}
    q = Question(id="q", game="G", text="t", language="en", qtype="fact", reference_answer="r", author="human",
                 evidence=[Evidence(document_id="g-exp", page=1, quote="x y")], scope=["g", "g-exp"])
    assert scope_docs(q, "A", gd, dg) == ["g", "g-exp"]
    assert scope_docs(q, "B", gd, dg) == ["g", "g-exp", "g-app"]
    q2 = q.model_copy(update={"scope": None})
    assert scope_docs(q2, "A", gd, dg) == ["g-exp"]
    assert "h" not in scope_docs(q2, "B", gd, dg)


def test_embedding_cache(tmp_path):
    calls = []

    def enc(ts):
        calls.append(len(ts))
        return np.array([[len(t), 1.0] for t in ts])
    a = embed_texts(["aa", "bbbb"], root=tmp_path, encoder=enc)
    b = embed_texts(["aa", "bbbb", "c"], root=tmp_path, encoder=enc)
    assert calls == [2, 1] and np.allclose(np.linalg.norm(b, axis=1), 1) and np.allclose(a, b[:2])


def test_qdrant_filter(tmp_path):
    from ragrules.index.qdrant_index import build_index
    from ragrules.retrieve.dense import search
    ch = [mk("a", "d1", [1], "x"), mk("b", "d2", [1], "y"), mk("c", "d1", [1], "z")]
    v = np.array([[1, 0], [1, 0.01], [0, 1]], dtype=np.float32)
    cl = build_index(tmp_path / "q", ch, v)
    assert search(cl, [1, 0], ["d1"], 10) == ["a", "c"]
    assert search(cl, [1, 0], ["d1", "d2"], 2) == ["a", "b"]
    cl.close()
