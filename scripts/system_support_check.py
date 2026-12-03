"""Distribution of the meaning-support score (cite_align.support_scores) on existing real answers (no LLM, real bge-m3).
Sources: runs/*/results.jsonl rows that have `answer` and verified `citations`, plus annotations are not needed (the
answers + verified citations are the data). Sentences = sentences that carry a marker after cite_align.align_full.
Writes reports/system/support_score_check.md: percentiles, threshold sweep, the 10 lowest sentences with their citation.
Usage: python scripts/system_support_check.py [--runs a,b,...] [--threshold 0.5]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app" / "backend"), str(ROOT / "src")]

import numpy as np  # noqa: E402

from rulesapp.qa import cite_align as ca  # noqa: E402

DEFAULT_RUNS = ["2026-10-18_two_stage_ab", "2026-10-20_demo_final_v10", "2026-10-19_demo_v10_35", "2026-10-19_demo_v10_31",
                "2026-10-19_demo_after_cap16k", "2026-10-19_demo_cov_on2"]


def load(runs: list[str]) -> list[dict]:
    pool, seen = [], set()
    for run in runs:
        p = ROOT / "runs" / run / "results.jsonl"
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            cits = [c for c in (r.get("citations") or []) if c.get("verified")]
            ans = r.get("answer") or ""
            if cits and ans and not r.get("refusal") and ans not in seen:
                seen.add(ans)
                pool.append({"src": f"{run}:{r.get('id')}:{r.get('variant', '')}", "text": ans, "cits": cits})
    return pool


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=",".join(DEFAULT_RUNS))
    ap.add_argument("--threshold", type=float, default=ca.SUPPORT_THRESHOLD)
    ap.add_argument("--out", default=str(ROOT / "reports" / "system" / "support_score_check.md"))
    a = ap.parse_args()
    from rulesapp.ingest import indexer
    enc = indexer.get_encoder()
    pool = load(a.runs.split(","))
    rows = []
    for r in pool:
        al = ca.align_full(r["text"], r["cits"], None, enc)
        sup = ca.support_scores(r["text"], al, r["cits"], enc, a.threshold)
        for j, v in sup["scores"].items():
            cis = [ci for ci, js in enumerate(al.citation_sentences) if j in js]
            c = r["cits"][cis[0]] if cis else {}
            s0, e0 = al.sentences[j]
            rows.append({"src": r["src"], "sent": r["text"][s0:e0], "score": v, "cit": c, "n_cit": len(cis)})
    if not rows:
        sys.exit("no data")
    # negative baseline: the same sentences against a citation of a DIFFERENT answer (same set of games, so a hard negative)
    rng = np.random.default_rng(0)
    allc = [(r["src"], (c.get("quote_translation") or c.get("quote") or "")) for r in pool for c in r["cits"]]
    neg_s = [x["sent"] for x in rows]
    neg_c = []
    for x in rows:
        while True:
            src, t = allc[int(rng.integers(len(allc)))]
            if src != x["src"] and t.strip():
                neg_c.append(t)
                break
    ev = ca._unit(enc(neg_s + neg_c))
    neg = np.sum(ev[:len(neg_s)] * ev[len(neg_s):], axis=1)
    v = np.array([x["score"] for x in rows])
    pct = {p: float(np.percentile(v, p)) for p in (1, 5, 10, 25, 50, 75, 90)}
    L = [f"# Support score check (meaning-based, no LLM)\n",
         f"Script: `scripts/system_support_check.py`. Data: {len(pool)} answers with verified citations from runs "
         f"{', '.join('`' + x + '`' for x in a.runs.split(','))}; {len(rows)} sentences that carry a marker. "
         "Score = max cosine (bge-m3) between the answer sentence and the `quote_translation` (else the verbatim quote, "
         "cross-lingual) of the citations attached to it.\n",
         "## Limits (read first)\n",
         "- This is an APPROXIMATE meaning check: embedding similarity measures topical closeness, not logical entailment. "
         "A sentence with a wrong number, a negation flipped or an invented consequence about the same topic still scores high; "
         "a correct but heavily reworded explanation of a long quote can score low.\n"
         "- The existing answers are v10/v11 (close to the rulebook wording), so the distribution is the baseline for "
         "near-copy sentences. Paraphrased v12 answers will score lower, so the threshold is deliberately low "
         "(an alarm for sentences that are off-topic w.r.t. their citation), not a proof of faithfulness.\n"
         "- Attachment of citation to sentence is itself approximate (cite_align); a wrong attachment lowers the score.\n"
         "- Result is diagnostic: stored in `answer_json.support` only; not in the API response, no UI.\n",
         "## Percentiles of support\n", "| pct | score |", "|---|---|"]
    L += [f"| {p} | {x:.3f} |" for p, x in pct.items()]
    npct = {p: float(np.percentile(neg, p)) for p in (50, 90, 95, 99)}
    L += ["", "## Negative baseline (sentence vs a random citation from ANOTHER answer, same games)\n", "| pct | score |", "|---|---|"]
    L += [f"| {p} | {x:.3f} |" for p, x in npct.items()]
    L += ["", "## Share below a threshold\n", "| threshold | sentences flagged | share |", "|---|---|---|"]
    for t in (0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70):
        n = int((v < t).sum())
        L.append(f"| {t:.2f} | {n} | {n / len(v):.1%} |")
    L += [f"\nThreshold used (`SUPPORT_THRESHOLD`): **{a.threshold}**. Rationale: 0.60 is the 90th percentile of the negative baseline (unrelated citation) and just under the 1st percentile of the real sentences, i.e. it flags about 90% of unrelated pairs and <1% of existing near-copy sentences. "
          "Paraphrased v12 sentences will sit lower, so expect more flags there; judge by eye.\n", "## 10 lowest sentences\n"]
    for k, x in enumerate(sorted(rows, key=lambda x: x["score"])[:10], 1):
        c = x["cit"]
        L += [f"### {k}. score {x['score']:.3f} - `{x['src']}`", f"- sentence: {x['sent']}",
              f"- citation (p.{c.get('page')}): {(c.get('quote') or '')[:400]}",
              f"- translation: {(c.get('quote_translation') or '-')[:400]}", ""]
    Path(a.out).write_text("\n".join(L), encoding="utf-8")
    print({"n_answers": len(pool), "n_sent": len(rows), **{f"p{p}": round(x, 3) for p, x in pct.items()}})


if __name__ == "__main__":
    main()
