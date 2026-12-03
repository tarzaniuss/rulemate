"""Retrieval metrics (pure functions). Hit = evidence_check.chunk_hits (page + >=80% quote words)
and the chunk must belong to ev.document_id."""
from __future__ import annotations

import numpy as np

from ragrules.eval.evidence_check import chunk_hits
from ragrules.schemas import Chunk, Evidence


def evidence_ranks(retrieved: list[Chunk], evidence: list[Evidence]) -> list[int | None]:
    """For each evidence item: 1-based rank of the first retrieved chunk that hits it (None = not in list)."""
    out: list[int | None] = []
    for ev in evidence:
        r = None
        for i, c in enumerate(retrieved, 1):
            if c.document_id == ev.document_id and chunk_hits(c, ev):
                r = i
                break
        out.append(r)
    return out


def recall_at_k(ranks: list[int | None], k: int) -> float:
    """1.0 if at least one evidence item is hit within top-k."""
    return float(any(r is not None and r <= k for r in ranks))


def all_recall_at_k(ranks: list[int | None], k: int) -> float:
    """1.0 if every evidence item is hit within top-k."""
    return float(bool(ranks) and all(r is not None and r <= k for r in ranks))


def reciprocal_rank(ranks: list[int | None]) -> float:
    rs = [r for r in ranks if r is not None]
    return 1.0 / min(rs) if rs else 0.0


def bootstrap_ci(values, n_boot: int = 2000, seed: int = 0, alpha: float = 0.05) -> tuple[float, float, float]:
    """(mean, lo, hi) percentile bootstrap over items."""
    v = np.asarray(values, dtype=float)
    if len(v) == 0:
        return (float("nan"),) * 3
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(v), size=(n_boot, len(v)))
    means = v[idx].mean(axis=1)
    return float(v.mean()), float(np.quantile(means, alpha / 2)), float(np.quantile(means, 1 - alpha / 2))


def paired_diff_ci(a, b, n_boot: int = 2000, seed: int = 0, alpha: float = 0.05) -> tuple[float, float, float]:
    """Paired bootstrap of mean(a - b) over questions."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if a.shape != b.shape:
        raise ValueError("paired arrays must have the same length")
    return bootstrap_ci(a - b, n_boot, seed, alpha)


def ndcg_at_k(ranks: list[int | None], k: int = 10) -> float:
    """Binary-gain nDCG@k. Each evidence item is one relevant 'document' at the rank of the first chunk that hits it;
    several evidence items hit by the same chunk count once in the DCG, the ideal list has len(ranks) hits
    (so such a question cannot reach 1.0; documented simplification)."""
    import math
    if not ranks:
        return 0.0
    hit = sorted({r for r in ranks if r is not None and r <= k})
    dcg = sum(1.0 / math.log2(r + 1) for r in hit)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(min(len(ranks), k)))
    return dcg / idcg
