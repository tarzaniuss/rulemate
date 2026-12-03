"""P9 error analysis helpers (pure, no models): a TRACE of the graph_expand selection (what happened to each candidate)
and the cause classification of one missing evidence item. The trace re-implements retrieve.graph_expand.expand_with_graph
step by step and must give the same selection (checked in tests/test_p9_errors.py)."""
from __future__ import annotations

from typing import Callable

from ragrules.chunking.structural import est_tokens
from ragrules.retrieve.graph_expand import (ALL_EDGE_TYPES, DEFAULT_DECAY, EDGE_WEIGHT, RankedChunk, _adjacency,
                                            _normalise)
from ragrules.schemas import Chunk, Edge

# priority of the blocking cause of a QUESTION (the least fixable missing item decides)
CAUSE_ORDER = ["parsing_chunking", "retrieval_miss", "edge_missing_semantic_only", "edge_missing_rule_possible",
               "edge_exists_not_added"]
CAUSES = CAUSE_ORDER + ["graph_helped", "other"]


def trace_expand(seed: list, edges: list[Edge], chunk_by_id: dict[str, Chunk], budget_tokens: int, *,
                 edge_types: set[str] = ALL_EDGE_TYPES, max_hops: int = 1, per_seed_limit: int = 3,
                 score_decay: float = DEFAULT_DECAY, tokens_fn: Callable[[str], int] = est_tokens,
                 preserve_top_n: int = 3) -> dict:
    """Same algorithm as expand_with_graph. Returns {'selected': [ids in final order], 'seed_ids', 'seed_packed',
    'seed_score': {id: normalised score}, 'seed_rank': {id: 1-based}, 'found': {id: best RankedChunk before the per-seed
    limit}, 'fate': {candidate id: dict(outcome, score, cost, free, ...)}}."""
    w = EDGE_WEIGHT

    def cost(cid: str) -> int:
        return tokens_fn(chunk_by_id[cid].text)

    seeds = [s for s in _normalise(seed) if s.chunk_id in chunk_by_id]
    selected: list[RankedChunk] = []
    total = 0
    packed = []
    for s in seeds:
        c = cost(s.chunk_id)
        if total + c <= budget_tokens:
            selected.append(s)
            packed.append(s.chunk_id)
            total += c
    seed_ids = {s.chunk_id for s in seeds}
    adj = _adjacency(edges, set(edge_types))
    cands: dict[str, RankedChunk] = {}
    found_all: dict[str, RankedChunk] = {}
    for s in seeds:
        found: dict[str, RankedChunk] = {}
        frontier = [(s.chunk_id, s.score, None)]
        visited = {s.chunk_id}
        for hop in range(1, max_hops + 1):
            nxt = []
            for node, sc, first in frontier:
                for nb, t in adj.get(node, []):
                    if nb in visited or nb not in chunk_by_id:
                        continue
                    ns = sc * score_decay * w.get(t, 0.0)
                    ft = first or t
                    if nb not in seed_ids and (nb not in found or ns > found[nb].score):
                        found[nb] = RankedChunk(nb, ns, "graph", ft, s.chunk_id, hop)
                    nxt.append((nb, ns, ft))
            visited.update(n for n, _, _ in nxt)
            frontier = nxt
        for r in found.values():
            if r.chunk_id not in found_all or r.score > found_all[r.chunk_id].score:
                found_all[r.chunk_id] = r
        for r in sorted(found.values(), key=lambda r: (-r.score, r.chunk_id))[:per_seed_limit]:
            if r.chunk_id not in cands or r.score > cands[r.chunk_id].score:
                cands[r.chunk_id] = r
    fate: dict[str, dict] = {}
    for cid, r in found_all.items():
        if cid not in cands:
            fate[cid] = {"outcome": "per_seed_limit_trimmed", "score": r.score, "cost": cost(cid)}
    for cand in sorted(cands.values(), key=lambda r: (-r.score, r.chunk_id)):
        c = cost(cand.chunk_id)
        f = {"score": cand.score, "cost": c, "free": budget_tokens - total, "via": cand.via_edge_type}
        fate[cand.chunk_id] = f
        if cand.score <= 0:
            f["outcome"] = "score_not_positive"
            continue
        if c > budget_tokens:
            f["outcome"] = "larger_than_budget"
            continue
        if total + c <= budget_tokens:
            f["outcome"] = "added"
            selected.append(cand)
            total += c
            continue
        seed_sel = [x for x in selected if x.origin == "seed"]
        protected = [x for i, x in enumerate(seed_sel) if i < preserve_top_n]
        beyond = [x for i, x in enumerate(seed_sel) if i >= preserve_top_n]
        evictable = [x for x in beyond if x.score < cand.score]
        f["n_seed_beyond_protected"] = len(beyond)
        f["n_evictable_lower_score"] = len(evictable)
        f["max_seed_score_beyond"] = max((x.score for x in beyond), default=None)
        if not beyond:
            f["outcome"] = "blocked_all_seeds_protected"
            continue
        if not evictable:
            f["outcome"] = "blocked_no_seed_with_lower_score"
            continue
        freed, victims = 0, []
        for v in reversed(evictable):
            victims.append(v)
            freed += cost(v.chunk_id)
            if total - freed + c <= budget_tokens:
                break
        if victims and total - freed + c <= budget_tokens:
            vid = {v.chunk_id for v in victims}
            selected = [x for x in selected if x.chunk_id not in vid]
            total += c - freed
            selected.append(cand)
            f["outcome"] = "added_by_eviction"
            f["evicted"] = sorted(vid)
        else:
            f["outcome"] = "blocked_eviction_insufficient"
    selected.sort(key=lambda r: (-r.score, r.origin != "seed"))
    return {"selected": [x.chunk_id for x in selected], "origins": {x.chunk_id: x.origin for x in selected},
            "via": {x.chunk_id: x.via_edge_type for x in selected}, "tokens": total, "seed_ids": seed_ids,
            "seed_packed": packed, "seed_score": {s.chunk_id: s.score for s in seeds},
            "seed_rank": {s.chunk_id: i + 1 for i, s in enumerate(seeds)}, "found": found_all, "fate": fate}


def classify_item(*, n_pool_hits: int, in_ctx: bool, in_top30: bool, edge_from_seed: bool, target_nonseed_fate: str | None,
                  rule_possible: bool) -> str:
    """Cause of ONE evidence item that is not in the A0 context. Order matters:
    no chunk of the pool hits the quote -> parsing_chunking; an edge from a top-30 seed to a hit chunk exists ->
    edge_exists_not_added (the graph had its chance); a hit chunk not in the top-30 and no edge -> retrieval_miss
    (first stage); otherwise (hit chunk is a seed beyond the budget, no edge) -> missing edge, rule or semantic."""
    if in_ctx:
        return "found"
    if n_pool_hits == 0:
        return "parsing_chunking"
    if edge_from_seed:
        return "edge_exists_not_added"
    if not in_top30:
        return "retrieval_miss"
    return "edge_missing_rule_possible" if rule_possible else "edge_missing_semantic_only"


def question_cause(item_causes: list[str], a0_all: float, a1_all: float, graph_added: bool) -> str | None:
    """Blocking cause of a question that A0 did NOT complete: the most severe item cause by CAUSE_ORDER.
    None when A0 already found all evidence (nothing to explain). If A1 completed it: 'graph_helped' when graph chunks
    were added, else 'other' (the win comes from the seed packing, not from the graph)."""
    if a0_all >= 1:
        return None
    if a1_all > a0_all:
        return "graph_helped" if graph_added else "other"
    miss = [c for c in item_causes if c != "found"]
    return min(miss, key=CAUSE_ORDER.index) if miss else "other"


def promote_neighbours(ranked_ids: list[str], ctx_ids: list[str], edges: list[Edge], cost: Callable[[str], int],
                       budget: int, preserve_top_n: int = 3) -> list[str]:
    """ILLUSTRATIVE counterfactual (not a P9 arm, nothing tuned): seeds of the top-30 that did not fit the budget but are
    joined by ANY edge to a chunk of the A0 context are promoted (best rank first); to make room the lowest-ranked
    context chunks beyond the first `preserve_top_n` are evicted (never a chunk that has a promoted neighbour edge).
    Returns the new context ids. Total cost never exceeds `budget`."""
    ctx = list(ctx_ids)
    nb: dict[str, set[str]] = {}
    for e in edges:
        nb.setdefault(e.src_chunk_id, set()).add(e.dst_chunk_id)
        nb.setdefault(e.dst_chunk_id, set()).add(e.src_chunk_id)
    total = sum(cost(i) for i in ctx)
    promoted: list[str] = []
    for cid in ranked_ids:
        if cid in ctx or not (nb.get(cid, set()) & set(ctx_ids)):
            continue
        c = cost(cid)
        if c > budget:
            continue
        tmp, t = list(ctx), total
        while t + c > budget:
            victims = [i for i in tmp[preserve_top_n:] if i not in promoted and i not in nb.get(cid, set())]
            if not victims:
                break
            v = victims[-1]
            tmp.remove(v)
            t -= cost(v)
        if t + c <= budget:
            ctx, total = tmp + [cid], t + c
            promoted.append(cid)
    return ctx
