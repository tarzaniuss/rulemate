"""E2 helpers (experiments/e2.yaml), pure functions: weighted RRF, language switch, decision rule."""
from __future__ import annotations

import numpy as np


def weighted_rrf(rank_lists: list[list[str]], weights: list[float], k: int = 60, n: int = 30) -> list[str]:
    """score(d) = sum_i w_i / (k + rank_i(d)), rank 1-based. Ties: better best-rank, then first seen."""
    score, best, first = {}, {}, {}
    for lst, w in zip(rank_lists, weights):
        for r, d in enumerate(lst, 1):
            score[d] = score.get(d, 0.0) + w / (k + r)
            best[d] = min(best.get(d, r), r)
            first.setdefault(d, len(first))
    return [d for d, _ in sorted(score.items(), key=lambda kv: (-kv[1], best[kv[0]], first[kv[0]]))][:n]


def majority_language(doc_langs: list[str]) -> str | None:
    """Language of the majority of documents (strictly more than any other); None on a tie or empty list."""
    if not doc_langs:
        return None
    vals = sorted({(l or "unknown") for l in doc_langs}, key=lambda l: -doc_langs.count(l))
    top = doc_langs.count(vals[0])
    if len(vals) > 1 and doc_langs.count(vals[1]) == top:
        return None
    return vals[0]


def switch_indexing(question_lang: str, doc_langs: list[str]) -> str:
    """hybrid if the question language equals the majority document language, otherwise dense."""
    return "hybrid" if majority_language(doc_langs) == question_lang else "dense"


def min_score(en: list[float], uk: list[float]) -> float:
    return min(float(np.mean(en)), float(np.mean(uk)))


def decide(scores_en: dict[str, list[float]], scores_uk: dict[str, list[float]], tie_order: list[str],
           n_boot: int = 2000, seed: int = 0, alpha: float = 0.05) -> dict:
    """scores_*: variant -> per-question metric (same question order for every variant).
    Returns choice, best, tied (CI of score difference to best contains 0), per-variant score and CI."""
    names = list(tie_order)
    en = {v: np.asarray(scores_en[v], float) for v in names}
    uk = {v: np.asarray(scores_uk[v], float) for v in names}
    score = {v: min_score(en[v], uk[v]) for v in names}
    best = max(names, key=lambda v: (score[v], -names.index(v)))
    rng = np.random.default_rng(seed)
    n_en, n_uk = len(en[best]), len(uk[best])
    ie = rng.integers(0, n_en, (n_boot, n_en))
    iu = rng.integers(0, n_uk, (n_boot, n_uk))
    boot = {v: np.minimum(en[v][ie].mean(1), uk[v][iu].mean(1)) for v in names}
    ci, tied = {}, []
    for v in names:
        d = boot[best] - boot[v]            # best minus v
        lo, hi = np.percentile(d, [100 * alpha / 2, 100 * (1 - alpha / 2)])
        ci[v] = (float(score[v] - score[best]), float(-hi), float(-lo))   # v - best with CI
        if v == best or lo <= 0.0 <= hi:
            tied.append(v)
    choice = min(tied, key=names.index)
    return {"choice": choice, "best": best, "tied": tied, "score": score, "diff_to_best": ci}
