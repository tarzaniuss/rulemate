"""P9: graph expansion of a retrieved set under an EQUAL context budget.

Pure functions over data (no index, no LLM). Algorithm (fixed in advance, nothing tuned on questions):

1. Scores. Seed scores are min-max normalised to (0.1, 1.0] (all equal -> 1.0), because reranker scores can be
   negative. All scores in ExpandResult are on this normalised scale; seeds keep the original in `raw_score`.
2. Seeds are sorted by score (desc, ties by input order), duplicates removed, and taken greedily while they fit
   into budget_tokens (a seed that does not fit is skipped and goes to `dropped`).
3. Candidates. Edges are used in BOTH directions, only types in `edge_types`. A candidate reached from seed s over
   a path of h <= max_hops edges gets score = score(s) * decay^h * prod(EDGE_WEIGHT[type] along the path).
   Per seed at most `per_seed_limit` best candidates are kept (non-seed chunks only); a candidate reachable from
   several seeds takes the best score. Edges may cross documents (expansion_modifies). Chunks absent from
   `chunk_by_id` are ignored.
4. Selection. Candidates in descending score (ties: chunk id): added WHOLE if they fit. If not, they may EVICT
   already selected seeds: only seeds of rank >= preserve_top_n (the first N seeds are never evicted), lowest rank
   first, and only seeds whose score is strictly lower than the candidate's. Eviction happens only if it makes
   the candidate fit. So total tokens <= budget_tokens always, and the budget stays equal to the no-graph one.
Constants (EDGE_WEIGHT, DEFAULT_DECAY) are set a priori and are not to be fitted on the test questions.
Token cost of a chunk = tokens_fn(chunk.text).

POOL MODE (`pool=[...]`, off by default; with it off everything above is unchanged). In the basic mode the seed list is the
whole top-N and a candidate can never be a chunk that is already in that list, so the graph cannot lift a reranker-list chunk
that did not fit into the context. In pool mode: seed + pool (the rest of the top-N with their scores) are normalised together
and packed greedily exactly as above -> the packed ones are the ACTIVE seeds (identical to the no-graph skip-packing control).
Only active seeds are graph sources. Candidates are all chunks except the active seeds, INCLUDING pool chunks that did not
fit; a candidate's score = score(best active seed leading to it) * decay^h * edge weights (its own pool score is NOT used, so
any effect comes from the edge). Selection/eviction as above; the budget stays strict.
"""
from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ragrules.chunking.structural import est_tokens
from ragrules.schemas import Chunk, Edge

EDGE_WEIGHT: dict[str, float] = {
    "explicit_ref": 1.0,
    "exception_of": 1.0,
    "expansion_modifies": 1.0,
    "term_def": 0.7,
    "parent": 0.6,
}
DEFAULT_DECAY = 0.5
ALL_EDGE_TYPES = frozenset(EDGE_WEIGHT)
MIN_NORM = 0.1


@dataclass
class RankedChunk:
    chunk_id: str
    score: float
    origin: str = "seed"              # 'seed' | 'graph'
    via_edge_type: str | None = None  # type of the first edge of the best path (graph only)
    via_seed_id: str | None = None
    hop: int = 0
    raw_score: float | None = None    # original score of a seed


@dataclass
class ExpandResult:
    selected: list[RankedChunk] = field(default_factory=list)
    tokens: int = 0
    dropped: list[RankedChunk] = field(default_factory=list)


def _normalise(seed: list) -> list[RankedChunk]:
    seen, items = set(), []
    for x in seed:
        if x.chunk_id in seen:
            continue
        seen.add(x.chunk_id)
        items.append(x)
    items = sorted(items, key=lambda x: -x.score)  # stable
    if not items:
        return []
    hi, lo = items[0].score, items[-1].score
    out = []
    for x in items:
        s = 1.0 if hi == lo else MIN_NORM + (1 - MIN_NORM) * (x.score - lo) / (hi - lo)
        out.append(RankedChunk(x.chunk_id, s, "seed", None, None, 0, x.score))
    return out


def _adjacency(edges: list[Edge], edge_types: set[str]) -> dict[str, list[tuple[str, str]]]:
    adj: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for e in edges:
        if e.type in edge_types and e.src_chunk_id != e.dst_chunk_id:
            adj[e.src_chunk_id].add((e.dst_chunk_id, e.type))
            adj[e.dst_chunk_id].add((e.src_chunk_id, e.type))
    return {k: sorted(v) for k, v in adj.items()}


def expand_with_graph(seed: list, edges: list[Edge], chunk_by_id: dict[str, Chunk], budget_tokens: int, *,
                      edge_types: set[str] = ALL_EDGE_TYPES, max_hops: int = 1, per_seed_limit: int = 3,
                      score_decay: float = DEFAULT_DECAY, tokens_fn: Callable[[str], int] = est_tokens,
                      preserve_top_n: int = 3, edge_weight: dict[str, float] | None = None,
                      pool: list | None = None) -> ExpandResult:
    """`seed`: any objects with .chunk_id and .score (e.g. RankedChunk). See module docstring."""
    w = edge_weight or EDGE_WEIGHT

    def cost(cid: str) -> int:
        return tokens_fn(chunk_by_id[cid].text)

    res = ExpandResult()
    seeds = [s for s in _normalise(list(seed) + list(pool or [])) if s.chunk_id in chunk_by_id]
    selected: list[RankedChunk] = []
    total = 0
    for s in seeds:
        c = cost(s.chunk_id)
        if total + c <= budget_tokens:
            selected.append(s)
            total += c
        else:
            res.dropped.append(s)
    if pool is None:
        sources, seed_ids = seeds, {s.chunk_id for s in seeds}
    else:                      # pool mode: only packed seeds are sources; pool/dropped chunks may become candidates
        sources, seed_ids = list(selected), {s.chunk_id for s in selected}
    adj = _adjacency(edges, set(edge_types))

    cands: dict[str, RankedChunk] = {}
    for s in sources:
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
        for r in sorted(found.values(), key=lambda r: (-r.score, r.chunk_id))[:per_seed_limit]:
            if r.chunk_id not in cands or r.score > cands[r.chunk_id].score:
                cands[r.chunk_id] = r

    for cand in sorted(cands.values(), key=lambda r: (-r.score, r.chunk_id)):
        if cand.score <= 0:
            continue
        c = cost(cand.chunk_id)
        if c > budget_tokens:
            continue
        if total + c <= budget_tokens:
            selected.append(cand)
            total += c
            continue
        seed_sel = [x for x in selected if x.origin == "seed"]
        evictable = [x for i, x in enumerate(seed_sel) if i >= preserve_top_n and x.score < cand.score]
        freed, victims = 0, []
        for v in reversed(evictable):
            victims.append(v)
            freed += cost(v.chunk_id)
            if total - freed + c <= budget_tokens:
                break
        if victims and total - freed + c <= budget_tokens:
            vid = {v.chunk_id for v in victims}
            selected = [x for x in selected if x.chunk_id not in vid]
            res.dropped.extend(victims)
            total += c - freed
            selected.append(cand)
    if pool is not None:
        keep = {x.chunk_id for x in selected}
        res.dropped = [d for d in res.dropped if d.chunk_id not in keep]
    selected.sort(key=lambda r: (-r.score, r.origin != "seed"))
    res.selected, res.tokens = selected, total
    assert total <= budget_tokens
    return res


def load_edges(run_dir, docs) -> list[Edge]:
    """Read <run_dir>/edges/<doc>.jsonl for every document id in `docs` (missing files are skipped)."""
    out: list[Edge] = []
    for d in docs:
        p = Path(run_dir) / "edges" / f"{d}.jsonl"
        if p.exists():
            out += [Edge(**json.loads(ln)) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return out


def expand_reserved(seed_ranked: list, edges: list[Edge], chunk_by_id: dict[str, Chunk], budget_tokens: int, *,
                    edge_types: set[str], reserve: int = 2, cand_score_fn: Callable[[list[str]], dict[str, float]],
                    tokens_fn: Callable[[str], int] = est_tokens, pool: list | None = None) -> ExpandResult:
    """EXPLORATORY (experiments/p9_explore.yaml, mode reserved_slots). Pure function; the functions above are untouched.

    seed_ranked: objects with .chunk_id and .score (RAW reranker score, higher = better) = the reranked list (best first).
    pool: optional extra objects with known OWN reranker scores that are not seeds (their score is not re-computed).
    1. K = number of chunks that the no-graph control packs (greedy skip packing of the list: a chunk that does not fit is skipped).
    2. Seeds = the first max(K - reserve, 0) chunks of that same greedy skip packing (the ACTIVE seeds).
    3. Candidates = chunks reachable by ONE edge (either direction, only `edge_types`, cross-document allowed) from the active
       seeds, not active, present in chunk_by_id. Ranked by their OWN reranker score (known from seed_ranked/pool, others via
       cand_score_fn(list of chunk ids) -> {id: score}, called once per question); ties by chunk id.
    4. The `reserve` best candidates that fit into the remaining budget take the reserved places (a candidate that does not
       fit is skipped, the next one is tried).
    5. Free reserved places (fewer candidates exist/fit) are taken by the next chunks of the list (greedy skip), so the
       context is never emptier than the control's. With no candidates the result equals the control's packing.
    Total tokens <= budget_tokens (asserted). The result is sorted by raw score (descending); `score` is the raw reranker
    score for seeds and graph chunks alike; graph chunks have origin 'graph', via_edge_type and via_seed_id (the best-scored
    active seed that has an edge to them).
    """
    def cost(cid: str) -> int:
        return tokens_fn(chunk_by_id[cid].text)

    seen, items = set(), []
    for x in seed_ranked:
        if x.chunk_id in seen or x.chunk_id not in chunk_by_id:
            continue
        seen.add(x.chunk_id)
        items.append(x)
    items = sorted(items, key=lambda x: -x.score)        # stable
    known = {x.chunk_id: float(x.score) for x in items}
    for x in pool or []:
        known.setdefault(x.chunk_id, float(x.score))

    packed, tot = [], 0                                    # the control packing
    for x in items:
        c = cost(x.chunk_id)
        if tot + c <= budget_tokens:
            packed.append(x)
            tot += c
    n_seeds = max(len(packed) - reserve, 0)
    seeds = packed[:n_seeds]
    selected = [RankedChunk(x.chunk_id, float(x.score), "seed", None, None, 0, float(x.score)) for x in seeds]
    total = sum(cost(x.chunk_id) for x in seeds)
    active = {x.chunk_id for x in seeds}

    adj = _adjacency(edges, set(edge_types))
    found: dict[str, tuple[float, str, str]] = {}          # cand id -> (seed score, edge type, seed id) of the best seed
    for s in seeds:
        for nb, t in adj.get(s.chunk_id, []):
            if nb in active or nb not in chunk_by_id:
                continue
            if nb not in found or s.score > found[nb][0]:
                found[nb] = (float(s.score), t, s.chunk_id)
    missing = sorted(i for i in found if i not in known)
    if missing:
        sc = cand_score_fn(missing)
        known.update({i: float(sc[i]) for i in missing})
    n_graph = 0
    for cid in sorted(found, key=lambda i: (-known[i], i)):
        if n_graph >= reserve:
            break
        c = cost(cid)
        if total + c <= budget_tokens:
            _, t, sid = found[cid]
            selected.append(RankedChunk(cid, known[cid], "graph", t, sid, 1, known[cid]))
            total += c
            n_graph += 1
            active.add(cid)
    need = reserve - n_graph
    if need > 0:
        for x in items[n_seeds:]:
            if need == 0:
                break
            if x.chunk_id in active:
                continue
            c = cost(x.chunk_id)
            if total + c <= budget_tokens:
                selected.append(RankedChunk(x.chunk_id, float(x.score), "seed", None, None, 0, float(x.score)))
                total += c
                active.add(x.chunk_id)
                need -= 1
    selected.sort(key=lambda r: (-r.score, r.origin != "seed"))
    assert total <= budget_tokens and total == sum(cost(r.chunk_id) for r in selected)
    return ExpandResult(selected, total, [])
