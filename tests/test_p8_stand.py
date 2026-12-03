"""P8 stand without models: RRF, BM25 normalisation, budget selection, adaptive threshold, parent expansion,
nDCG, recommendation rule, no-loss criterion, stratified halves, embedding prefixes/cache with a fake encoder.
(The older tests/test_p8_retrieval.py covers chunking/metrics of the parser-choice stage.)"""
import math

import numpy as np
import pytest

from ragrules.chunking.structural import est_tokens
from ragrules.embed import dense
from ragrules.eval.p8_stats import no_loss, recommend, stratified_halves
from ragrules.eval.retrieval import ndcg_at_k
from ragrules.retrieve.bm25 import BM25Index, tokenize
from ragrules.retrieve.budget import select_adaptive, select_by_tokens, select_top_k
from ragrules.retrieve.hybrid import RRF_K, hybrid_fuse, rrf
from ragrules.retrieve.parent import expand_parent
from ragrules.schemas import Chunk


def ch(i, words, doc="d", path=None):
    """Chunk whose text has `words` words -> est_tokens = round(words / 0.75)."""
    return Chunk(id=f"{doc}:{i}", document_id=doc, method="t", block_ids=[], pages=[1],
                 section_path=path if path is not None else [], text=" ".join(f"w{i}x{j}" for j in range(words)))


# ------------------------------------------------------------------ RRF
def test_rrf_formula_and_order():
    out = dict(rrf([["a", "b", "c"], ["b", "a", "d"]], k=60))
    assert out["a"] == pytest.approx(1 / 61 + 1 / 62)
    assert out["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert out["c"] == pytest.approx(1 / 63) and out["d"] == pytest.approx(1 / 63)
    ids = [d for d, _ in rrf([["a", "b", "c"], ["b", "a", "d"]])]
    assert ids[:2] == ["a", "b"]            # equal score: the one with the better best-rank / first seen
    assert ids[2:] == ["c", "d"]


def test_rrf_default_k_and_single_list():
    assert RRF_K == 60
    assert [d for d, _ in rrf([["x", "y"]])] == ["x", "y"]
    assert hybrid_fuse(["a", "b"], ["b"], n=2)[0][0] == "b"
    assert rrf([]) == []


# ------------------------------------------------------------------ BM25
def test_tokenize_normalisation():
    assert tokenize("Don’t Stop, ПРАВИЛА гри: Кубик-2!") == ["dont", "stop", "правила", "гри", "кубик", "2"]
    assert tokenize("  ") == []


def test_bm25_ranking_scope_and_empty_query():
    ids = ["a:0", "a:1", "b:0"]
    docs = ["a", "a", "b"]
    texts = ["the monastery gives victory points", "roll the dice", "monastery monastery victory"]
    ix = BM25Index(ids, docs, texts)
    res = ix.search("Monastery, victory!", ["a", "b"], k=5)
    assert [i for i, _ in res][0] == "b:0" and "a:1" not in [i for i, _ in res]
    assert all(s > 0 for _, s in res)
    only_a = ix.search("monastery", ["a"], k=5)
    assert [i for i, _ in only_a] == ["a:0"]
    assert ix.search("zzz unknown", ["a", "b"]) == []


# ------------------------------------------------------------------ budget
def test_select_top_k():
    r = [ch(i, 75) for i in range(5)]          # 100 est. tokens each
    sel, t = select_top_k(r, 3)
    assert [c.id for c in sel] == ["d:0", "d:1", "d:2"] and t == 300


def test_select_by_tokens_whole_chunks_and_stop_rule():
    r = [ch(0, 150), ch(1, 150), ch(2, 15), ch(3, 150)]    # 200, 200, 20, 200 tokens
    sel, t = select_by_tokens(r, 450)
    assert [c.id for c in sel] == ["d:0", "d:1", "d:2"] and t == 420
    assert all(c.text == r[i].text for i, c in enumerate(sel))        # not cut
    sel, t = select_by_tokens([ch(0, 150), ch(1, 150), ch(2, 15)], 380)
    assert [c.id for c in sel] == ["d:0"] and t == 200   # next (200) does not fit -> stop, small third not taken
    assert t == sum(est_tokens(c.text) for c in sel)


def test_select_by_tokens_min_one_and_empty():
    big = [ch(0, 600)]                                     # 800 tokens > budget
    assert select_by_tokens(big, 500)[0] == big
    assert select_by_tokens(big, 500, min_one=False)[0] == []
    assert select_by_tokens([], 500) == ([], 0)


def test_adaptive_threshold_min_one_and_caps():
    r = [ch(i, 75) for i in range(10)]                     # 100 tokens each
    scores = [0.9, 0.8, 0.7, 0.2, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1]
    sel, t = select_adaptive(r, scores, 0.5)
    assert len(sel) == 3 and t == 300
    sel, t = select_adaptive(r, [0.1] * 10, 0.5)
    assert len(sel) == 1                                   # at least 1 even if nothing passes
    sel, _ = select_adaptive(r, [0.9] * 10, 0.5, cap_k=4)
    assert len(sel) == 4                                   # cap by chunks
    sel, t = select_adaptive(r, [0.9] * 10, 0.5, cap_k=8, cap_tokens=350)
    assert len(sel) == 3 and t == 300                      # cap by tokens, whole chunks
    assert select_adaptive([], [], 0.5) == ([], 0)


# ------------------------------------------------------------------ parent expansion
def test_parent_expansion_within_budget_and_same_section():
    doc = [ch(i, 75, path=["Setup"]) for i in range(4)] + [ch(4, 75, path=["Scoring"]), ch(5, 75, path=["Scoring"])]
    ranked = [doc[1], doc[5], doc[0], doc[4]]
    sel, t = expand_parent(ranked, {"d": doc}, budget=500, core_k=2)
    ids = [c.id for c in sel]
    assert ids[:2] == ["d:1", "d:5"]                       # core first
    assert t <= 500 and len(ids) == len(set(ids)) == 5 and t == 500
    assert ids[2:] == ["d:0", "d:2", "d:4"]                # by distance, then core rank: d1's d0/d2, d5's d4 (all at 1)
    assert "d:3" not in ids                                # out of budget
    assert t == sum(est_tokens(c.text) for c in sel)


def test_parent_expansion_budget_limits_and_no_path():
    doc = [ch(i, 75, path=["A"]) for i in range(5)]
    sel, t = expand_parent([doc[2]], {"d": doc}, budget=250, core_k=2)
    assert t == 200 and [c.id for c in sel] == ["d:2", "d:1"] or [c.id for c in sel] == ["d:2", "d:3"]
    nop = [ch(i, 75, path=[]) for i in range(3)]
    sel, _ = expand_parent([nop[1]], {"d": nop}, budget=1000)
    assert [c.id for c in sel] == ["d:1"]                  # no section -> no siblings
    # rank fill after the core when there are no siblings
    sel, _ = expand_parent([nop[1], nop[0], nop[2]], {"d": nop}, budget=1000, core_k=1)
    assert [c.id for c in sel] == ["d:1", "d:0", "d:2"]


# ------------------------------------------------------------------ metrics helpers
def test_ndcg():
    assert ndcg_at_k([1], 10) == pytest.approx(1.0)
    assert ndcg_at_k([2], 10) == pytest.approx(1 / math.log2(3))
    assert ndcg_at_k([None], 10) == 0.0 and ndcg_at_k([], 10) == 0.0
    assert ndcg_at_k([1, 2], 10) == pytest.approx(1.0)
    assert ndcg_at_k([1, 11], 10) == pytest.approx(1.0 / (1 + 1 / math.log2(3)))


def test_stratified_halves_deterministic_and_stratified():
    qt = {f"q{i}": ("fact" if i < 6 else "cross_ref") for i in range(10)}
    h1, h2 = stratified_halves(qt, seed=0)
    assert sorted(h1 + h2) == sorted(qt) and not set(h1) & set(h2)
    assert sum(qt[i] == "fact" for i in h1) == 3 and sum(qt[i] == "cross_ref" for i in h1) == 2
    assert stratified_halves(qt, seed=0) == (h1, h2)
    assert stratified_halves(qt, seed=1) != (h1, h2)


def test_recommend_tie_prefers_simpler_and_clear_winner():
    n = 40
    base = [1.0] * 20 + [0.0] * 20
    r = recommend({"fixed": base, "semantic": base[:-1] + [1.0]}, ["fixed", "semantic"], n_boot=500)
    assert r["best"] == "semantic" and r["choice"] == "fixed"      # difference within CI -> simpler
    good, bad = [1.0] * n, [0.0] * n
    r = recommend({"fixed": bad, "semantic": good}, ["fixed", "semantic"], n_boot=500)
    assert r["choice"] == "semantic"                                  # clearly better -> not tied
    r = recommend({"b": base, "a": base}, ["a", "b"], n_boot=100)
    assert r["choice"] == "a"                                         # equal means -> order


def test_no_loss_criterion():
    simple = [f"s{i}" for i in range(10)]
    cplx = [f"c{i}" for i in range(10)]
    ref = {i: 1.0 for i in simple + cplx}
    same = dict(ref)
    assert no_loss(same, ref, simple, cplx, 300)["no_loss"]
    one_lost = dict(ref, c0=0.0)
    r = no_loss(one_lost, ref, simple, cplx, 300)
    assert r["complex"]["net_diff_count"] == -1 and r["complex_ok"] and r["no_loss"]
    two_lost = dict(ref, c0=0.0, c1=0.0)
    assert not no_loss(two_lost, ref, simple, cplx, 300)["complex_ok"]
    simple_worse = dict(ref, s0=0.0)
    r = no_loss(simple_worse, ref, simple, cplx, 300)
    assert r["complex_ok"] and not r["simple_ok"] and not r["no_loss"]
    better = dict(ref)
    ref2 = dict(ref, s0=0.0)
    assert no_loss(better, ref2, simple, cplx, 300)["simple_ok"]       # better on simple is fine
    assert not no_loss(same, ref, simple, [], 300)["no_loss"]          # no complex questions -> cannot be established


# ------------------------------------------------------------------ embedding prefixes and cache (fake encoder)
def test_embed_docs_queries_prefix_and_cache(tmp_path):
    seen = []

    def enc(texts):
        seen.append(list(texts))
        return np.array([[len(t), 1.0] for t in texts], dtype=np.float32)

    d = dense.embed_docs(["abc"], "embeddinggemma-300m", root=tmp_path, encoder=enc)
    q = dense.embed_queries(["abc"], "embeddinggemma-300m", root=tmp_path, encoder=enc)
    assert seen[0] == ["title: none | text: abc"] and seen[1] == ["task: search result | query: abc"]
    assert not np.allclose(d, q)                                   # different prefixes -> different texts/vectors
    assert np.linalg.norm(d[0]) == pytest.approx(1.0)
    dense.embed_docs(["abc"], "embeddinggemma-300m", root=tmp_path, encoder=enc)
    assert len(seen) == 2                                          # second call is served from the cache
    dense.embed_docs(["abc"], "bge-m3", root=tmp_path, encoder=enc)
    assert seen[-1] == ["abc"]                                     # bge-m3: no prefix, own cache dir
    assert dense.count_uncached(["abc", "zzz"], "BAAI/bge-m3", tmp_path) == 1
    qq = dense.embed_queries(["q"], "qwen3-embedding-0.6b", root=tmp_path, encoder=enc)
    assert seen[-1][0].startswith("Instruct: ") and seen[-1][0].endswith("\nQuery: q") and qq.shape == (1, 2)


# ------------------------------------------------------------------ llm contexts from a finished store
def test_load_llm_context_matches_model_by_key(tmp_path):
    import json

    from ragrules.enrich import typing_context as tc
    from ragrules.retrieve.stand import load_llm_context
    chunks = [ch(0, 30, path=["A"]), ch(1, 30, path=["A"]), ch(2, 30, path=["B"])]
    plans = tc.plan_context(chunks, None)
    store = {}
    for h, part in plans:
        store[tc._key(["modelX", tc._ctx_messages(h, part)])] = {it["sid"]: f"ctx for {it['id']}" for it in part}
    f = tmp_path / "d_ctx_llm.json"
    f.write_text(json.dumps(store), encoding="utf-8")
    info = load_llm_context(chunks, None, f, ["other", "modelX"])
    assert info["model"] == "modelX" and info["chunks_with_context"] == 3
    assert chunks[1].context == "ctx for d:1" and tc.embed_text(chunks[1]).startswith("ctx for d:1\n")
    info = load_llm_context(chunks, None, f, ["other"])
    assert info["model"] is None and all(c.context is None for c in chunks)
