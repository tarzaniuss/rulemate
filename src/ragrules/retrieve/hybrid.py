"""Hybrid retrieval = Reciprocal Rank Fusion of ranked lists. Parameters fixed in advance (not tuned on questions):
k=60 (Cormack et al.), equal weights, 30 candidates from every list."""
from __future__ import annotations

RRF_K = 60
N_CAND = 30


def rrf(rank_lists: list[list[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """score(d) = sum over lists of 1/(k + rank), rank 1-based. Ties: better best-rank first, then first seen."""
    score: dict[str, float] = {}
    best: dict[str, int] = {}
    first: dict[str, int] = {}
    for lst in rank_lists:
        for r, d in enumerate(lst, 1):
            score[d] = score.get(d, 0.0) + 1.0 / (k + r)
            best[d] = min(best.get(d, r), r)
            first.setdefault(d, len(first))
    return sorted(score.items(), key=lambda kv: (-kv[1], best[kv[0]], first[kv[0]]))


def hybrid_fuse(dense_ids: list[str], bm25_ids: list[str], k: int = RRF_K, n: int = N_CAND) -> list[tuple[str, float]]:
    return rrf([dense_ids[:n], bm25_ids[:n]], k)[:n]
