"""Pure helpers of the P8 stand (no models): stratified halves, recommendation rule, 'no loss of quality' criterion."""
from __future__ import annotations

import random
from collections import defaultdict

import numpy as np

from ragrules.eval.retrieval import paired_diff_ci

SIMPLE_QTYPES = ("fact",)
COMPLEX_QTYPES = ("rule_exception", "cross_ref", "expansion")


def p95(values) -> float:
    return float(np.percentile(np.asarray(values, dtype=float), 95)) if len(values) else float("nan")


def stratified_halves(qtypes: dict[str, str], seed: int = 0) -> tuple[list[str], list[str]]:
    """Split question ids in two halves, stratified by qtype: inside each qtype the sorted ids are shuffled with
    random.Random(seed) and the first floor(n/2) go to half 1 (threshold choice), the rest to half 2 (report)."""
    by: dict[str, list[str]] = defaultdict(list)
    for qid, t in qtypes.items():
        by[t].append(qid)
    rng = random.Random(seed)
    h1: list[str] = []
    h2: list[str] = []
    for t in sorted(by):
        ids = sorted(by[t])
        rng.shuffle(ids)
        h = len(ids) // 2
        h1 += ids[:h]
        h2 += ids[h:]
    return sorted(h1), sorted(h2)


def recommend(values: dict[str, list[float]], order: list[str], n_boot: int = 2000, seed: int = 0) -> dict:
    """Rule fixed in advance: the variant with the best mean (all-evidence Recall@5 on group `all`); if other variants
    are tied with it (paired bootstrap CI of the difference to the best contains 0, or equal mean), the simplest/fastest
    one according to `order` (earlier = simpler) is recommended. values: variant -> per-question values (same order)."""
    means = {v: float(np.mean(x)) for v, x in values.items()}
    best = max(means, key=lambda v: (means[v], -order.index(v) if v in order else 0))
    tied = [best]
    for v, x in values.items():
        if v == best:
            continue
        m, lo, hi = paired_diff_ci(x, values[best], n_boot, seed)
        if lo <= 0.0 <= hi or means[v] == means[best]:
            tied.append(v)
    rank = lambda v: order.index(v) if v in order else len(order)   # noqa: E731
    choice = min(tied, key=rank)
    return {"best": best, "tied": tied, "choice": choice, "means": means}


def no_loss(var: dict[str, float], ref: dict[str, float], simple_ids: list[str], complex_ids: list[str],
            n_boot: int = 2000, seed: int = 0) -> dict:
    """The criterion of PILOT P8 (fixed in advance): the variant loses at most 1 question of all-evidence recall on
    complex questions relative to the reference (largest budget) AND the paired CI of the difference contains 0,
    AND on simple questions it is not worse (net count of all-evidence hits >= reference).
    var/ref: question id -> 0/1 all-evidence recall."""
    out: dict = {}
    for name, ids in (("complex", complex_ids), ("simple", simple_ids)):
        a = [var[i] for i in ids]
        b = [ref[i] for i in ids]
        d = float(sum(a) - sum(b))
        if ids:
            m, lo, hi = paired_diff_ci(a, b, n_boot, seed)
        else:
            lo = hi = float("nan")
        out[name] = {"n": len(ids), "net_diff_count": d, "ci_lo": lo, "ci_hi": hi}
    c, s = out["complex"], out["simple"]
    c_ok = c["n"] > 0 and c["net_diff_count"] >= -1 and c["ci_lo"] <= 0.0 <= c["ci_hi"]
    s_ok = s["n"] > 0 and s["net_diff_count"] >= 0
    out["complex_ok"], out["simple_ok"], out["no_loss"] = bool(c_ok), bool(s_ok), bool(c_ok and s_ok)
    return out
