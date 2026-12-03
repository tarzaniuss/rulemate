"""E3 decision rule (experiments/e3.yaml), pure functions. v2 wins iff mean(v2 - base) >= 0 in every cell
(budget x group incl. `all`) and > 0 in at least one cell; otherwise the baseline."""
from __future__ import annotations

import numpy as np

SIMPLE = ("fact",)
COMPLEX = ("rule_exception", "cross_ref", "expansion")


def group_ids(qs, groups=("en", "uk", "simple", "complex")) -> dict[str, list[str]]:
    """qs: objects with .id .language .qtype. Empty groups are dropped."""
    g = {"all": [q.id for q in qs]}
    pred = {"en": lambda q: q.language == "en", "uk": lambda q: q.language == "uk",
            "simple": lambda q: q.qtype in SIMPLE, "complex": lambda q: q.qtype in COMPLEX}
    for name in groups:
        ids = [q.id for q in qs if pred[name](q)]
        if ids:
            g[name] = ids
    return g


def decide(diffs: dict[tuple[str, str], float], v2: str = "structural_v2", base: str = "structural", eps: float = 1e-12) -> dict:
    """diffs: (budget, group) -> mean(v2 - base). Returns choice, worse cells, better cells."""
    worse = sorted(k for k, d in diffs.items() if d < -eps)
    better = sorted(k for k, d in diffs.items() if d > eps)
    if not diffs:
        return {"choice": base, "worse": [], "better": [], "reason": "no cells"}
    if worse:
        return {"choice": base, "worse": worse, "better": better, "reason": "v2 worse in some cell"}
    if not better:
        return {"choice": base, "worse": [], "better": [], "reason": "tie everywhere, simpler kept"}
    return {"choice": v2, "worse": [], "better": better, "reason": "v2 >= base in all cells, > in some"}


def chunk_stats(token_counts: list[int]) -> dict:
    a = np.asarray(token_counts, dtype=float)
    if not a.size:
        return {"n": 0}
    return {"n": int(a.size), "total_tokens": int(a.sum()), "mean": float(a.mean()), "median": float(np.median(a)),
            "p95": float(np.percentile(a, 95)), "share_lt40": float((a < 40).mean())}
