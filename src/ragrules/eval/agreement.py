"""Agreement between two judges: share of equal verdicts, Cohen's kappa, bootstrap CI, confusion matrix."""
from __future__ import annotations

import numpy as np

CLASSES3 = ("correct", "partial", "incorrect")


def confusion(a: list[str], b: list[str], classes=CLASSES3) -> np.ndarray:
    """m[i][j] = items with judge A = classes[i] and judge B = classes[j]."""
    idx = {c: i for i, c in enumerate(classes)}
    m = np.zeros((len(classes), len(classes)), dtype=int)
    for x, y in zip(a, b):
        m[idx[x], idx[y]] += 1
    return m


def agreement(a: list[str], b: list[str]) -> float:
    return float(np.mean([x == y for x, y in zip(a, b)])) if a else float("nan")


def cohen_kappa(a: list[str], b: list[str]) -> float:
    """kappa = (po - pe) / (1 - pe). If pe == 1 (both judges use a single identical class): 1.0 when po == 1,
    otherwise nan."""
    n = len(a)
    if n == 0:
        return float("nan")
    cats = sorted(set(a) | set(b))
    po = agreement(a, b)
    pe = sum((sum(1 for x in a if x == c) / n) * (sum(1 for y in b if y == c) / n) for c in cats)
    if pe >= 1.0 - 1e-12:
        return 1.0 if po == 1.0 else float("nan")
    return float((po - pe) / (1 - pe))


def bootstrap_stat(a: list[str], b: list[str], stat, n_boot: int = 2000, seed: int = 0):
    """(value, lo, hi): 95% percentile bootstrap over items; nan resamples are dropped."""
    n = len(a)
    if n == 0:
        return (float("nan"),) * 3
    rng = np.random.default_rng(seed)
    aa, bb = np.array(a, dtype=object), np.array(b, dtype=object)
    vals = []
    for _ in range(n_boot):
        ix = rng.integers(0, n, n)
        v = stat(list(aa[ix]), list(bb[ix]))
        if v == v:
            vals.append(v)
    if not vals:
        return (stat(a, b), float("nan"), float("nan"))
    return (stat(a, b), float(np.quantile(vals, 0.025)), float(np.quantile(vals, 0.975)))


def binarize(xs: list[str]) -> list[str]:
    return ["correct" if x == "correct" else "not_correct" for x in xs]
