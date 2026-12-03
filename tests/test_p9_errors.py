import random

from ragrules.chunking.structural import est_tokens
from ragrules.eval.p9_errors import classify_item, promote_neighbours, question_cause, trace_expand
from ragrules.retrieve.graph_expand import RankedChunk, expand_with_graph
from ragrules.schemas import Chunk, Edge


def ch(i, words):
    return Chunk(id=i, document_id="g", method="m", block_ids=[], pages=[1], section_path=["S"], text=" ".join(["w"] * words),
                 context=None)


def test_trace_matches_expand_with_graph_on_random_worlds():
    types = ["parent", "explicit_ref", "term_def", "exception_of", "expansion_modifies"]
    for seed in range(40):
        rnd = random.Random(seed)
        cbi = {f"c{i}": ch(f"c{i}", rnd.randint(20, 300)) for i in range(40)}
        ids = list(cbi)
        edges = [Edge(src_chunk_id=rnd.choice(ids), dst_chunk_id=rnd.choice(ids), type=rnd.choice(types), source="rule",
                      evidence="x") for _ in range(60)]
        top = rnd.sample(ids, 30)
        seeds = [RankedChunk(i, s) for i, s in zip(top, sorted((rnd.uniform(-8, 5) for _ in top), reverse=True))]
        for b in (1500, 2500):
            r = expand_with_graph(seeds, edges, cbi, b)
            t = trace_expand(seeds, edges, cbi, b)
            assert t["selected"] == [x.chunk_id for x in r.selected]
            assert t["tokens"] == r.tokens <= b
            # a seed can never be a candidate: targets that are seeds have no fate entry
            assert not (set(t["fate"]) & t["seed_ids"])


def test_classify_and_question_cause_priority():
    base = dict(n_pool_hits=1, in_ctx=False, in_top30=True, edge_from_seed=False, target_nonseed_fate=None,
                rule_possible=False)
    assert classify_item(**{**base, "n_pool_hits": 0}) == "parsing_chunking"
    assert classify_item(**{**base, "in_top30": False}) == "retrieval_miss"
    assert classify_item(**{**base, "edge_from_seed": True, "in_top30": False}) == "edge_exists_not_added"
    assert classify_item(**base) == "edge_missing_semantic_only"
    assert classify_item(**{**base, "rule_possible": True}) == "edge_missing_rule_possible"
    assert classify_item(**{**base, "in_ctx": True}) == "found"
    # the least fixable item decides; complete questions have no cause; a win without graph chunks is not graph_helped
    assert question_cause(["found", "edge_exists_not_added", "retrieval_miss"], 0, 0, False) == "retrieval_miss"
    assert question_cause(["found"], 1, 1, True) is None
    assert question_cause(["found", "edge_exists_not_added"], 0, 1, False) == "other"
    assert question_cause(["found", "edge_exists_not_added"], 0, 1, True) == "graph_helped"


def test_promote_neighbours_budget_and_protection():
    cbi = {f"c{i}": ch(f"c{i}", 150) for i in range(8)}          # ~200 tokens each
    cost = lambda i: est_tokens(cbi[i].text)
    ctx = ["c0", "c1", "c2", "c3"]
    edges = [Edge(src_chunk_id="c0", dst_chunk_id="c6", type="parent", source="rule", evidence="x")]
    out = promote_neighbours(list(cbi), ctx, edges, cost, 800)
    assert out[:3] == ["c0", "c1", "c2"] and "c6" in out and "c3" not in out
    assert sum(cost(i) for i in out) <= 800
