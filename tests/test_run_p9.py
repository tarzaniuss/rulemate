import json
import random

from ragrules.chunking.structural import est_tokens
from ragrules.eval.p9 import ARM_EDGES, contexts_line, p9_verdict, select_arm, win_loss
from ragrules.generate import load_contexts, validate_contexts
from ragrules.schemas import Chunk, Edge


def ch(i, words, doc="g", page=2):
    return Chunk(id=i, document_id=doc, method="m", block_ids=[], pages=[page], section_path=["S", i],
                 text=" ".join(["w"] * words), context=None)


def E(a, b, t="explicit_ref"):
    return Edge(src_chunk_id=a, dst_chunk_id=b, type=t, source="rule", evidence="x")


def world(seed):
    rnd = random.Random(seed)
    cbi = {f"c{i}": ch(f"c{i}", rnd.randint(20, 300)) for i in range(40)}
    ids = list(cbi)
    edges = [E(rnd.choice(ids), rnd.choice(ids), rnd.choice(["parent", "explicit_ref", "term_def", "exception_of",
                                                             "expansion_modifies"])) for _ in range(50)]
    top = rnd.sample(ids, 30)
    scores = sorted((rnd.uniform(-8, 5) for _ in top), reverse=True)
    return cbi, edges, [cbi[i] for i in top], scores


def test_budget_equal_for_every_arm_and_random_world():
    for seed in range(30):
        cbi, edges, ret, sc = world(seed)
        for budget in (1500, 2500):
            for arm in ARM_EDGES:
                sel, tok = select_arm(arm, ret, sc, edges, cbi, budget)
                assert tok == sum(est_tokens(s.chunk.text) for s in sel)
                assert tok <= budget, (arm, seed, tok)
                assert len({s.chunk.id for s in sel}) == len(sel)


def test_a0_is_prefix_of_rerank_and_graph_arm_keeps_top3():
    cbi, edges, ret, sc = world(1)
    a0, _ = select_arm("A0", ret, sc, edges, cbi, 2500)
    assert [s.chunk.id for s in a0] == [c.id for c in ret[:len(a0)]] and all(s.origin == "seed" for s in a0)
    a1, _ = select_arm("A1", ret, sc, edges, cbi, 2500)
    assert {c.id for c in ret[:3]} <= {s.chunk.id for s in a1}      # preserve_top_n=3 (if the first 3 fit)
    k8, _ = select_arm("A0", ret, sc, edges, cbi, None, k=8)
    assert len(k8) == 8


def test_graph_adds_neighbour_and_ablation_filters_edge_types():
    cbi = {"a": ch("a", 300), "b": ch("b", 300), "x": ch("x", 100)}
    ret, sc = [cbi["a"], cbi["b"]], [2.0, 1.0]
    edges = [E("a", "x", "exception_of")]
    sel, _ = select_arm("A1", ret, sc, edges, cbi, 1500)
    x = [s for s in sel if s.chunk.id == "x"]
    assert x and x[0].origin == "graph" and x[0].via_edge_type == "exception_of"
    sel, _ = select_arm("abl_parent", ret, sc, edges, cbi, 1500)
    assert all(s.origin == "seed" for s in sel)
    sel, _ = select_arm("abl_exception", ret, sc, edges, cbi, 1500)
    assert any(s.origin == "graph" for s in sel)
    sel, _ = select_arm("A0skip", ret, sc, edges, cbi, 1500)
    assert all(s.origin == "seed" for s in sel)


def test_win_loss_and_verdict():
    a = {"q1": 1, "q2": 1, "q3": 0, "q4": 0, "q5": 1}
    b = {"q1": 0, "q2": 1, "q3": 1, "q4": 0, "q5": 0}
    w, l = win_loss(a, b, list(a))
    assert w == ["q1", "q5"] and l == ["q3"]
    assert p9_verdict(3, 0) == "виконано"
    assert p9_verdict(5, -1).startswith("не виконано")
    assert p9_verdict(2, 0) == "проміжно" and p9_verdict(1, 0) == "проміжно"
    assert p9_verdict(0, 0) == "не виконано" and p9_verdict(-2, 1) == "не виконано"


def test_contexts_format_validates(tmp_path):
    cbi = {"a": ch("a", 50, page=3), "x": ch("x", 30, page=5)}
    sel, tok = select_arm("A1", [cbi["a"]], [1.0], [E("a", "x")], cbi, 500)
    p = tmp_path / "contexts_A1.jsonl"
    lines = [contexts_line("q1", sel, tok), contexts_line("q_unans", [], 0)]
    p.write_text("\n".join(json.dumps(l) for l in lines), encoding="utf-8")
    c = load_contexts(p)
    assert validate_contexts({k: v for k, v in c.items() if v}, ["q1"]) == []
    assert c["q1"][0]["chunk_id"] == "a" and c["q1"][0]["page"] == 3 and lines[0]["context_tokens"] == tok
    assert set(c["q1"][0]) >= {"chunk_id", "document_id", "page", "section_path", "text"}


def test_select_arm_pool_mode_lifts_top30_chunk_and_keeps_budget():
    cbi = {"a": ch("a", 450), "b": ch("b", 450), "c": ch("c", 450), "d": ch("d", 450), "e": ch("e", 400)}
    ret = [cbi[k] for k in "abcde"]
    sc = [5.0, 0.0, -0.5, -0.8, -1.0]
    arms = {"A0skip": frozenset(), "A1p": frozenset({"explicit_ref"})}
    edges = [E("a", "e")]
    for budget in (2500, 1500):      # est tokens: 600 per a-d, 533 for e
        base, tb = select_arm("A0skip", ret, sc, edges, cbi, budget, arm_edges=arms, pool=True)
        old, to = select_arm("A1p", ret, sc, edges, cbi, budget, arm_edges=arms, pool=False)
        new, tn = select_arm("A1p", ret, sc, edges, cbi, budget, arm_edges=arms, pool=True)
        assert tb <= budget and to <= budget and tn <= budget
        assert "e" not in {s.chunk.id for s in old}                      # old mode cannot lift a top-30 chunk
        if budget == 2500:
            assert "e" in {s.chunk.id for s in new} and {s.origin for s in new if s.chunk.id == "e"} == {"graph"}
            assert "d" not in {s.chunk.id for s in new}                  # lowest-ranked seed evicted
        assert tn == sum(est_tokens(s.chunk.text) for s in new)
