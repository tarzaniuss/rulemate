import random

from ragrules.retrieve.graph_expand import RankedChunk as RC, expand_reserved, expand_with_graph
from ragrules.schemas import Chunk, Edge


def ch(i, n):
    return Chunk(id=i, document_id="g", method="m", block_ids=[], pages=[1], section_path=[],
                 text=" ".join(["w"] * n), context=None)


def E(a, b, t="explicit_ref"):
    return Edge(src_chunk_id=a, dst_chunk_id=b, type=t, source="rule", evidence="x")


def tok(t):
    return len(t.split())


TYPES = {"explicit_ref", "exception_of", "term_def", "expansion_modifies"}


def run(sizes, seeds, edges, budget, cand_scores=None, **kw):
    cbi = {k: ch(k, v) for k, v in sizes.items()}
    calls = []

    def fn(ids):
        calls.append(list(ids))
        return {i: (cand_scores or {}).get(i, -9.0) for i in ids}
    r = expand_reserved([RC(a, s) for a, s in seeds], edges, cbi, budget, edge_types=TYPES, cand_score_fn=fn,
                        tokens_fn=tok, **kw)
    return r, calls


def ids(r):
    return [x.chunk_id for x in r.selected]


def control(sizes, seeds, budget):
    tot, out = 0, []
    for a, _ in seeds:
        if tot + sizes[a] <= budget:
            out.append(a)
            tot += sizes[a]
    return out


S = {c: 100 for c in "abcdefgh"}
S.update({"x": 100, "y": 100, "z": 100})
SEEDS = [(c, 8 - i) for i, c in enumerate("abcdefgh")]


def test_k_minus_2_seeds_and_best_candidates_fill_reserve():
    # budget 500 -> K=5 -> seeds a,b,c ; candidates x,y,z reachable from a/b/c
    edges = [E("a", "x"), E("b", "y", "term_def"), E("c", "z", "exception_of")]
    r, calls = run(S, SEEDS, edges, 500, {"x": 1.0, "y": 3.0, "z": 2.0})
    assert set(ids(r)) == {"a", "b", "c", "y", "z"}
    assert {x.chunk_id: x.via_edge_type for x in r.selected if x.origin == "graph"} == {"y": "term_def", "z": "exception_of"}
    assert sum(1 for x in r.selected if x.origin == "seed") == 3          # K-2 seeds
    assert r.tokens == 500 and calls == [["x", "y", "z"]]


def test_fallback_to_next_seeds_when_no_candidates_and_equal_to_control():
    r, calls = run(S, SEEDS, [], 500)
    assert sorted(ids(r)) == sorted(control(S, SEEDS, 500)) and calls == []
    r2, _ = run(S, SEEDS, [E("a", "b"), E("b", "c")], 500)       # edges only between seeds -> no candidates
    assert sorted(ids(r2)) == sorted(control(S, SEEDS, 500))


def test_edge_types_filtered_both_directions_and_list_chunk_can_be_lifted():
    edges = [E("x", "a"), E("y", "b", "parent"), E("d", "c")]
    r, _ = run(S, SEEDS, edges, 500, {"x": 1.0, "d": 5.0})
    assert "x" in ids(r) and "y" not in ids(r)
    assert sorted(x.chunk_id for x in r.selected if x.origin == "graph") == ["d", "x"]


def test_candidate_that_does_not_fit_is_skipped_and_partial_fill():
    sizes = dict(S, big=350)
    edges = [E("a", "big"), E("a", "x")]
    r, _ = run(sizes, SEEDS, edges, 500, {"big": 9.0, "x": 1.0})
    assert "big" not in ids(r) and "x" in ids(r)
    assert r.tokens <= 500
    assert len(ids(r)) == 5                                              # the free place went to the next seed


def test_known_score_from_list_is_not_rescored():
    r, calls = run(S, SEEDS, [E("a", "d")], 500)
    assert calls == [] and "d" in ids(r)


def test_budget_never_exceeded_random_and_no_edges_identity():
    for seed in range(60):
        rnd = random.Random(seed)
        sizes = {f"c{i}": rnd.randint(20, 300) for i in range(40)}
        names = list(sizes)
        top = rnd.sample(names, 30)
        seeds = [(c, 5.0 - i * 0.3) for i, c in enumerate(top)]
        edges = [E(rnd.choice(names), rnd.choice(names), rnd.choice(sorted(TYPES) + ["parent"])) for _ in range(50)]
        for b in (1500, 2500):
            sc = {n: rnd.uniform(-8, 5) for n in names}
            r, _ = run(sizes, seeds, edges, b, sc)
            assert r.tokens <= b and len({x.chunk_id for x in r.selected}) == len(r.selected)
            r0, _ = run(sizes, seeds, [], b)
            assert sorted(ids(r0)) == sorted(control(sizes, seeds, b))
            ctl = expand_with_graph([RC(a, s) for a, s in seeds], [], {k: ch(k, v) for k, v in sizes.items()}, b,
                                    tokens_fn=tok, pool=[])
            assert set(ids(r0)) == {x.chunk_id for x in ctl.selected}
