"""P9 helpers (pure, no models): arm selection under an EQUAL token budget, paired win/loss lists, the P9 verdict
and the contexts.jsonl line. The graph algorithm and its constants live in retrieve.graph_expand (not tuned here)."""
from __future__ import annotations

from dataclasses import dataclass

from ragrules.retrieve.budget import select_by_tokens, select_top_k
from ragrules.retrieve.graph_expand import ALL_EDGE_TYPES, RankedChunk, expand_with_graph
from ragrules.schemas import Chunk, Edge

# arm -> edge types used by the graph expansion. None = no graph at all; "skip" arms use expand_with_graph(edges=[]).
ARM_EDGES: dict[str, frozenset | None] = {
    "A0": None,
    "A0skip": frozenset(),            # control: same seed packing as the graph arms (skips a seed that does not fit)
    "A1": ALL_EDGE_TYPES,
    "abl_parent": frozenset({"parent"}),
    "abl_ref_exp": frozenset({"explicit_ref", "expansion_modifies"}),
    "abl_exception": frozenset({"exception_of"}),
    "abl_termdef": frozenset({"term_def"}),
}
GRAPH_ARMS = [a for a, t in ARM_EDGES.items() if t]          # arms that really use edges


@dataclass
class Sel:
    chunk: Chunk
    origin: str = "seed"             # 'seed' | 'graph'
    via_edge_type: str | None = None


def select_arm(arm: str, ret: list[Chunk], scores: list[float], edges: list[Edge], chunk_by_id: dict[str, Chunk],
               budget: int | None, k: int | None = None, arm_edges: dict | None = None,
               pool: bool = False) -> tuple[list[Sel], int]:
    """ret/scores: reranked list (best first). budget in est. tokens (whole chunks); k = fixed count (arm A0 only).
    chunk_by_id: chunks the graph may use (scope documents). arm_edges: override of ARM_EDGES (P9 repeat); pool: pool mode. Returns (selection best-first, total tokens)."""
    if k is not None:
        s, t = select_top_k(ret, k)
        return [Sel(c) for c in s], t
    types = (arm_edges if arm_edges is not None else ARM_EDGES)[arm]
    if types is None:
        s, t = select_by_tokens(ret, budget)
        return [Sel(c) for c in s], t
    seeds = [RankedChunk(c.id, float(sc)) for c, sc in zip(ret, scores)]
    kw = {}
    if pool:   # P9 repeat: seed = whole top-N; expand_with_graph packs it and lets the graph lift the rest (pool mode)
        kw["pool"] = []
    r = expand_with_graph(seeds, edges if types else [], chunk_by_id, budget, edge_types=set(types) or set(ALL_EDGE_TYPES), **kw)
    return [Sel(chunk_by_id[x.chunk_id], x.origin, x.via_edge_type) for x in r.selected], r.tokens


def win_loss(a: dict[str, float], b: dict[str, float], ids: list[str]) -> tuple[list[str], list[str]]:
    """Questions where a=1 and b=0 (wins of a) / a=0 and b=1 (losses of a). a, b: id -> 0/1."""
    return ([i for i in ids if a[i] > b[i]], [i for i in ids if a[i] < b[i]])


def p9_verdict(net_complex: int, net_simple: int) -> str:
    """PILOT P9, fixed in advance: net >= 3 questions on complex and fact not worse -> met; 1..2 -> intermediate;
    <= 0 (no gain or worse) -> not met; >= 3 but fact worse -> not met (fact condition fails)."""
    if net_complex >= 3:
        return "виконано" if net_simple >= 0 else "не виконано (fact гірше)"
    if net_complex >= 1:
        return "проміжно"
    return "не виконано"


def contexts_line(qid: str, sel: list[Sel], tokens: int) -> dict:
    """One line of contexts_<arm>.jsonl (format of ragrules.generate.load_contexts), best first."""
    return {"question_id": qid, "context_tokens": tokens,
            "contexts": [{"chunk_id": s.chunk.id, "document_id": s.chunk.document_id,
                          "page": int(min(s.chunk.pages)) if s.chunk.pages else 1,
                          "section_path": list(s.chunk.section_path), "text": s.chunk.text} for s in sel]}
