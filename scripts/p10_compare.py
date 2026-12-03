"""P10: compare two generators on the same questions + blind sample for manual grading.

  python scripts/p10_compare.py --a runs/<gptoss_run> --b runs/<gemini_run> [--out runs/<cmp>/compare.md]
         [--human-template annotations/human_grades_template.csv --n-human 20 --seed 0]

LIMITATION (written into the output): the two generators are graded by DIFFERENT judges (other family each),
so the paired difference mixes model quality with judge strictness; treat it as weak evidence.
The human template has NO judge verdicts and no model names; the item_id -> model key goes to a separate
file next to --out (not in annotations/).
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.eval.retrieval import paired_diff_ci  # noqa: E402

SCORE = {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}


def read_jsonl(p) -> list[dict]:
    p = Path(p)
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def paired_scores(ra: list[dict], rb: list[dict]):
    """Questions judged in both runs -> (ids, strict_a, strict_b, soft_a, soft_b)."""
    ja = {r["question_id"]: (r.get("judge") or {}).get("verdict") for r in ra}
    jb = {r["question_id"]: (r.get("judge") or {}).get("verdict") for r in rb}
    ids = [q for q in ja if ja[q] and jb.get(q)]
    return (ids, [float(ja[q] == "correct") for q in ids], [float(jb[q] == "correct") for q in ids],
            [SCORE[ja[q]] for q in ids], [SCORE[jb[q]] for q in ids])


def sample_for_human(questions: dict, answers_a: dict, answers_b: dict, n: int, seed: int):
    """n questions answered by both, spread over qtypes (round robin), shuffled; each question yields 2 rows
    (one per model). Returns (rows, key) where key maps item_id -> model. No judge info."""
    rng = random.Random(seed)
    common = [q for q in questions if q in answers_a and q in answers_b]
    by_type: dict[str, list[str]] = {}
    for q in sorted(common):
        by_type.setdefault(questions[q]["qtype"], []).append(q)
    for v in by_type.values():
        rng.shuffle(v)
    chosen: list[str] = []
    while len(chosen) < min(n, len(common)):
        for t in sorted(by_type):
            if by_type[t] and len(chosen) < n:
                chosen.append(by_type[t].pop())
    rows, key = [], {}
    for q in chosen:
        for model, ans in ((answers_a[q]["model"], answers_a[q]), (answers_b[q]["model"], answers_b[q])):
            rows.append({"question_id": q, "question": questions[q]["text"],
                         "reference_answer": questions[q]["reference_answer"], "answer": ans["answer"],
                         "_model": model})
    rng.shuffle(rows)
    out = []
    for i, r in enumerate(rows, 1):
        item = f"H{i:02d}"
        key[item] = {"question_id": r["question_id"], "model": r.pop("_model")}
        out.append({"item_id": item, **r, "human_verdict": "", "human_refusal_correct": "",
                    "human_faithfulness": "", "notes": ""})
    return out, key


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--out")
    ap.add_argument("--human-template", default=str(ROOT / "annotations/human_grades_template.csv"))
    ap.add_argument("--n-human", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    A, B = Path(a.a), Path(a.b)
    ra, rb = read_jsonl(A / "results.jsonl"), read_jsonl(B / "results.jsonl")
    ids, sa, sb, ta, tb = paired_scores(ra, rb)
    ma, mb = (ra[0]["model"] if ra else "?"), (rb[0]["model"] if rb else "?")
    lines = [f"# P10 comparison: {ma} (A) vs {mb} (B)", "",
             f"Runs: `{A.name}`, `{B.name}`. Common judged questions: {len(ids)}.", "",
             "**Limitation:** A and B were judged by different models (a different family each), so the "
             "difference mixes model quality with judge strictness. Direct model comparison is weakened.", ""]
    if ids:
        for name, x, y in (("strict (correct=1)", sa, sb), ("soft (correct=1, partial=0.5)", ta, tb)):
            d, lo, hi = paired_diff_ci(x, y, 2000, a.seed)
            lines.append(f"- {name}: A {sum(x)/len(x):.3f}, B {sum(y)/len(y):.3f}, paired diff A-B "
                         f"{d:+.3f} [95% bootstrap CI {lo:+.3f}, {hi:+.3f}], n={len(ids)}")
    out = Path(a.out) if a.out else A.parent / f"{A.name}__vs__{B.name}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))

    from run_p10 import DEFAULT_QUESTION_FILES, load_questions
    qs = {q.id: q.model_dump() for q in load_questions([str(ROOT / f) for f in DEFAULT_QUESTION_FILES])}
    fa = {r["question_id"]: r for r in read_jsonl(A / "answers_full.jsonl")}
    fb = {r["question_id"]: r for r in read_jsonl(B / "answers_full.jsonl")}
    rows, key = sample_for_human(qs, fa, fb, a.n_human, a.seed)
    if rows:
        tp = Path(a.human_template)
        tp.parent.mkdir(parents=True, exist_ok=True)
        with tp.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        (out.parent / f"{out.stem}_human_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
        print(f"human template: {tp} ({len(rows)} rows; key in {out.stem}_human_key.json)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
