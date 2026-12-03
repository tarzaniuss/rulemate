from ragrules.retrieve.graph_expand import RankedChunk as RC, expand_with_graph, load_edges
from ragrules.schemas import Chunk, Edge


def ch(i, n, doc="g"):
    return Chunk(id=i, document_id=doc, method="m", block_ids=[], pages=[1], section_path=[],
                 text=" ".join(["w"] * n), context=None)


def E(a, b, t="explicit_ref"):
    return Edge(src_chunk_id=a, dst_chunk_id=b, type=t, source="rule", evidence="x")


def tok(t):
    return len(t.split())


def setup(sizes):
    return {k: ch(k, v) for k, v in sizes.items()}


def run(seed, edges, cbi, budget, **kw):
    return expand_with_graph([RC(a, s) for a, s in seed], edges, cbi, budget, tokens_fn=tok, **kw)


def ids(r):
    return [x.chunk_id for x in r.selected]


def test_adds_graph_neighbor_within_budget():
    cbi = setup({"a": 10, "b": 10, "x": 10})
    r = run([("a", 5), ("b", 4)], [E("a", "x")], cbi, 30)
    assert set(ids(r)) == {"a", "b", "x"} and r.tokens == 30
    x = [s for s in r.selected if s.chunk_id == "x"][0]
    assert x.origin == "graph" and x.via_seed_id == "a" and x.via_edge_type == "explicit_ref"


def test_budget_never_exceeded_and_reverse_direction():
    cbi = setup({"a": 10, "b": 10, "c": 10, "x": 10, "y": 10})
    r = run([("a", 5), ("b", 4), ("c", 3)], [E("x", "a"), E("y", "b")], cbi, 35, preserve_top_n=1)
    assert r.tokens <= 35 and sum(tok(cbi[i].text) for i in ids(r)) == r.tokens
    assert "x" in ids(r) or "y" in ids(r)


def test_eviction_replaces_low_seed_and_preserves_top_n():
    cbi = setup({"a": 10, "b": 10, "c": 10, "d": 10, "x": 10})
    seeds = [("a", 10), ("b", 9), ("c", 8), ("d", 1)]
    r = run(seeds, [E("a", "x")], cbi, 40, preserve_top_n=3)
    assert set(ids(r)) == {"a", "b", "c", "x"} and [d.chunk_id for d in r.dropped] == ["d"]
    r2 = run(seeds, [E("a", "x")], cbi, 40, preserve_top_n=4)
    assert set(ids(r2)) == {"a", "b", "c", "d"}


def test_no_eviction_when_candidate_scores_lower_than_seed():
    cbi = setup({"a": 10, "b": 10, "x": 10})
    r = run([("a", 10), ("b", 9)], [E("a", "x")], cbi, 20, preserve_top_n=1)
    assert set(ids(r)) == {"a", "x"}  # b normalised 0.1 < candidate 0.5: evicted
    r = run([("a", 10), ("b", 9)], [E("b", "x")], cbi, 20, preserve_top_n=1)
    assert set(ids(r)) == {"a", "b"}  # candidate 0.05 < 0.1: nothing evicted


def test_edge_type_weights_order():
    cbi = setup({"a": 10, "p": 10, "r": 10})
    r = run([("a", 1)], [E("a", "p", "parent"), E("a", "r", "explicit_ref")], cbi, 20)
    assert ids(r) == ["a", "r"]


def test_no_duplicates_and_seed_not_readded():
    cbi = setup({"a": 5, "b": 5, "x": 5})
    r = run([("a", 2), ("a", 1), ("b", 1)], [E("a", "b"), E("a", "x"), E("b", "x")], cbi, 100)
    assert sorted(ids(r)) == ["a", "b", "x"]


def test_multi_hop_limit():
    cbi = setup({"a": 5, "b": 5, "c": 5})
    edges = [E("a", "b"), E("b", "c")]
    assert set(ids(run([("a", 1)], edges, cbi, 100, max_hops=1))) == {"a", "b"}
    r = run([("a", 1)], edges, cbi, 100, max_hops=2)
    assert set(ids(r)) == {"a", "b", "c"}
    assert [x.hop for x in r.selected if x.chunk_id == "c"] == [2]


def test_cross_document_edge():
    cbi = {"a": ch("a", 5, "base"), "m": ch("m", 5, "exp")}
    r = run([("a", 1)], [E("m", "a", "expansion_modifies")], cbi, 100)
    assert set(ids(r)) == {"a", "m"}


def test_ablation_edge_types():
    cbi = setup({"a": 5, "p": 5, "r": 5, "e": 5})
    edges = [E("a", "p", "parent"), E("a", "r", "explicit_ref"), E("a", "e", "exception_of")]
    assert set(ids(run([("a", 1)], edges, cbi, 100, edge_types={"parent"}))) == {"a", "p"}
    assert set(ids(run([("a", 1)], edges, cbi, 100, edge_types={"exception_of"}))) == {"a", "e"}
    assert set(ids(run([("a", 1)], edges, cbi, 100, edge_types=set()))) == {"a"}


def test_per_seed_limit_and_negative_scores():
    cbi = setup({"a": 1, "x1": 1, "x2": 1, "x3": 1, "x4": 1})
    edges = [E("a", f"x{i}") for i in range(1, 5)]
    assert len(ids(run([("a", -2.0)], edges, cbi, 100, per_seed_limit=3))) == 4
    r = run([("a", -2.0), ("x4", -5.0)], [], cbi, 100)
    assert r.selected[0].chunk_id == "a" and r.selected[0].raw_score == -2.0


def test_oversized_and_empty():
    cbi = setup({"a": 10, "big": 50})
    r = run([("a", 1)], [E("a", "big")], cbi, 20)
    assert ids(r) == ["a"]
    assert run([], [], cbi, 20).tokens == 0


def test_load_edges(tmp_path):
    (tmp_path / "edges").mkdir()
    (tmp_path / "edges" / "g.jsonl").write_text(E("a", "b").model_dump_json() + "\n", encoding="utf-8")
    assert len(load_edges(tmp_path, ["g", "missing"])) == 1


# ---- pool mode (P9 repeat)
def test_pool_lifts_pool_chunk_reached_by_edge():
    # budget fits a,b only; c is in the pool (low score); edge a-c. Old mode cannot take c (it is a seed); pool mode can.
    cbi = setup({"a": 10, "b": 10, "c": 10})
    seeds = [("a", 10), ("b", 2), ("c", 1)]
    old = run(seeds, [E("a", "c")], cbi, 20, preserve_top_n=1)
    assert set(ids(old)) == {"a", "b"}
    r = run(seeds[:2], [E("a", "c")], cbi, 20, preserve_top_n=1, pool=[RC("c", 1)])
    assert set(ids(r)) == {"a", "c"} and r.tokens == 20
    c = [x for x in r.selected if x.chunk_id == "c"][0]
    assert c.origin == "graph" and c.via_seed_id == "a" and c.via_edge_type == "explicit_ref"
    assert abs(c.score - 0.5) < 1e-9          # 1.0 * 0.5 * 1.0, its own pool score (0.1) is not used
    assert [d.chunk_id for d in r.dropped] == ["b"]


def test_pool_budget_strict_and_no_edges_equals_skip_control():
    cbi = setup({f"s{i}": 7 + i for i in range(10)})
    seeds = [RC(f"s{i}", 10 - i) for i in range(10)]
    for budget in (10, 20, 33, 50, 80):
        edges = [E("s0", "s9"), E("s1", "s8", "term_def"), E("s2", "s7", "exception_of")]
        r = expand_with_graph(seeds[:4], edges, cbi, budget, tokens_fn=tok, pool=seeds[4:])
        assert r.tokens <= budget and sum(tok(cbi[i].text) for i in ids(r)) == r.tokens
        assert len(set(ids(r))) == len(ids(r))
        base = expand_with_graph(seeds, [], cbi, budget, tokens_fn=tok)                    # skip-packing control
        nop = expand_with_graph(seeds[:4], [], cbi, budget, tokens_fn=tok, pool=seeds[4:])
        assert ids(nop) == ids(base) and nop.tokens == base.tokens


def test_pool_off_is_old_behaviour():
    cbi = setup({"a": 10, "b": 10, "c": 10, "x": 10})
    seeds = [("a", 10), ("b", 9), ("c", 1)]
    edges = [E("a", "c"), E("b", "x")]
    r1 = run(seeds, edges, cbi, 30)
    r2 = expand_with_graph([RC(a, s) for a, s in seeds], edges, cbi, 30, tokens_fn=tok, pool=None)
    assert ids(r1) == ids(r2) and r1.tokens == r2.tokens


def test_pool_only_selected_seeds_are_sources():
    # d is packed out (does not fit), so its edge to x must not pull x in
    cbi = setup({"a": 10, "d": 30, "x": 5})
    r = run([("a", 10)], [E("d", "x")], cbi, 20, pool=[RC("d", 5)])
    assert ids(r) == ["a"]
