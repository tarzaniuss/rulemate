"""P11 helpers (pure): UA<->EN question pairs, translation prompt, per-variant metrics, paired comparisons,
P10 answer lookup. No models here."""
from __future__ import annotations

import json
from pathlib import Path

from ragrules.eval.retrieval import all_recall_at_k, paired_diff_ci, recall_at_k, reciprocal_rank
from ragrules.schemas import Question

VARIANTS = ("EN", "UA-direct", "UA-translated")
COMPARISONS = (("UA-direct", "EN"), ("UA-translated", "EN"), ("UA-translated", "UA-direct"))
CRITERION_PP = 10.0
TRANSLATE_MAX_TOKENS = 400
TRANSLATE_SYSTEM = ("Translate this board-game rules question from Ukrainian to English. "
                    "Output only the translation, nothing else.")


def find_pairs(questions: list[Question]) -> list[tuple[Question, Question]]:
    """(ukrainian question, english twin) for every question with language 'uk' and paired_with set, in file order."""
    by = {q.id: q for q in questions}
    out = []
    for q in questions:
        if q.language == "uk" and q.paired_with and q.paired_with in by:
            out.append((q, by[q.paired_with]))
    return out


def translate_messages(text: str) -> list[dict]:
    return [{"role": "system", "content": TRANSLATE_SYSTEM}, {"role": "user", "content": text}]


def clean_translation(text: str) -> str:
    """Strip whitespace and one pair of wrapping quotes; the model is told to output only the translation."""
    t = text.strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'«“":
        t = t[1:-1].strip()
    elif len(t) >= 2 and t[0] == "«" and t[-1] == "»":
        t = t[1:-1].strip()
    return t


def variant_metrics(ranks: list[int | None], ctx_ranks: list[int | None], k: int = 5) -> dict:
    """ranks: evidence ranks in the reranked list; ctx_ranks: evidence ranks inside the packed 2500-token context."""
    return {"recall5": recall_at_k(ranks, k), "mrr": reciprocal_rank(ranks),
            "allrec_ctx": all_recall_at_k(ctx_ranks, 10**6)}


def compare(per: dict[str, dict[str, dict]], ids: list[str], n_boot: int = 2000, seed: int = 0) -> list[dict]:
    """per[variant][pair_id][metric]. Paired bootstrap CI of x - y for every comparison and metric."""
    rows = []
    for x, y in COMPARISONS:
        row = {"comparison": f"{x} - {y}", "n": len(ids)}
        for m in ("recall5", "allrec_ctx", "mrr"):
            d, lo, hi = paired_diff_ci([per[x][i][m] for i in ids], [per[y][i][m] for i in ids], n_boot, seed)
            row.update({f"{m}_diff": d, f"{m}_lo": lo, f"{m}_hi": hi})
        rows.append(row)
    return rows


def criterion(per: dict[str, dict[str, dict]], ids: list[str]) -> dict:
    """Gap in Recall@5 (percentage points) EN minus variant; better variant = the UA variant with the higher Recall@5."""
    mean = {v: sum(per[v][i]["recall5"] for i in ids) / len(ids) for v in VARIANTS}
    best = max(("UA-direct", "UA-translated"), key=lambda v: (mean[v], v == "UA-direct"))
    gap = (mean["EN"] - mean[best]) * 100
    return {"recall5": mean, "best_ua_variant": best, "gap_pp": gap, "met": gap <= CRITERION_PP}


def load_p10_verdicts(path: Path) -> dict[str, str | None]:
    """question_id -> judge verdict (correct/partial/incorrect/...) from a P10 results.jsonl; missing file -> {}."""
    path = Path(path)
    out: dict[str, str | None] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if "question_id" in r and "judge" in r:
            j = r.get("judge")
            out[r["question_id"]] = (j or {}).get("verdict") if isinstance(j, dict) else None
    return out
