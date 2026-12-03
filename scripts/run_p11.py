"""P11 (Ukrainian part): EN twin vs UA-direct vs UA-translated retrieval on the selected pipeline (A0skip, scope A, 2500 tok).

python scripts/run_p11.py --out runs/2026-10-09_p11_ukrainian --device cuda
Translation: router (experiment mode, no fallback), role `service`, one request per question, cached.
Answer correctness is only READ from existing P10 results (no new generation).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from ragrules.eval.p11 import (TRANSLATE_MAX_TOKENS, VARIANTS, clean_translation, compare, criterion,  # noqa: E402
                               find_pairs, load_p10_verdicts, translate_messages, variant_metrics)
from ragrules.eval.p9 import ARM_EDGES, select_arm  # noqa: E402
from ragrules.eval.retrieval import bootstrap_ci, evidence_ranks  # noqa: E402
from ragrules.llm.router import Router  # noqa: E402
from ragrules.retrieve.stand import Spec, Stand, load_questions, load_selected  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402

P10 = {"gemini-3.5-flash-lite": "runs/2026-10-09_p10_gemini/results.jsonl",
       "gpt-oss-120b": "runs/2026-10-09_p10_gptoss120b/results.jsonl"}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--selected", default="experiments/p8_selected.yaml")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--batch-size", type=int, default=16)
    a = ap.parse_args(argv)
    t0 = time.time()
    sel = load_selected(ROOT / a.selected)
    budget = int(sel["context_budget_tokens"])
    n_boot, seed = 2000, 0
    out = ROOT / a.out

    all_q = load_questions([ROOT / p for p in sel["questions"]])
    pairs = find_pairs(all_q)
    stand = Stand(sel, a.device, a.batch_size, None, None, ROOT)
    have = set(stand.qmap)
    skipped = [(u.id, e.id) for u, e in pairs if u.id not in have or e.id not in have or not u.evidence or not e.evidence]
    pairs = [(u, e) for u, e in pairs if (u.id, e.id) not in skipped]
    print(f"pairs {len(pairs)}, skipped {skipped}", flush=True)

    # ---- translation through the router (experiment mode: no fallback)
    router = Router(mode="experiment")
    model = router.model_for("service")
    trans: dict[str, dict] = {}
    for u, _ in pairs:
        r = router.complete(model, translate_messages(u.text), TRANSLATE_MAX_TOKENS, "p11_translate",
                            temperature=0, allow_fallback=False)
        trans[u.id] = {"text": clean_translation(r.text), "model": r.model, "provider": r.provider,
                       "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens,
                       "cached": r.cached, "finish_reason": r.finish_reason}
        assert r.model == model, (r.model, model)
    tq = {}
    for u, _ in pairs:
        tq[u.id] = u.model_copy(update={"id": u.id + "#tr", "text": trans[u.id]["text"]})
        stand.questions.append(tq[u.id])
        stand.qmap[tq[u.id].id] = tq[u.id]

    write_config(out, {"stage": "P11 Ukrainian part", "selected": sel, "device": a.device, "context_budget_tokens": budget,
                       "arm": "A0skip (greedy packing by reranker order, no graph)", "scope": "A",
                       "translation": {"role": "service", "model": model, "router_mode": "experiment", "fallback": False,
                                       "max_completion_tokens": TRANSLATE_MAX_TOKENS, "temperature": 0,
                                       "system_prompt": translate_messages("x")[0]["content"]},
                       "pairs": [[u.id, e.id] for u, e in pairs], "skipped_pairs": skipped,
                       "bootstrap": {"n": n_boot, "seed": seed}, "p10_runs": P10,
                       "metrics": "Recall@5 and MRR over the reranked list (top-30 after hybrid+bge-reranker); all-evidence "
                                  "recall over the whole packed context; hit rule >=80% quote words (evidence_check.chunk_hits)",
                       "evidence_used": "UA-direct and UA-translated use the UA question's evidence; EN uses the EN twin's evidence"},
                 seed=seed, extra_packages=["qdrant-client", "sentence-transformers", "torch", "numpy", "bm25s"])

    spec = Spec(chunking=sel["chunking"], embedding=sel["embedding"], indexing=sel["indexing"],
                ctx="none", reranker=sel["reranker"])
    cor = stand.corpus(spec.chunking, spec.ctx, spec.docs_key)
    stand.prepare(spec)
    stand.release_embedder()

    per: dict[str, dict[str, dict]] = {v: {} for v in VARIANTS}
    rows = []
    date = dt.date.today().isoformat()
    for u, e in pairs:
        for variant, q, ev_q in (("EN", e, e), ("UA-direct", u, u), ("UA-translated", tq[u.id], u)):
            docs = stand.scope(q, "A", spec.docs_key)
            ret, sc = stand.ranked_chunks(spec, q, "A")
            cbi = {c.id: c for d in docs for c in cor.doc_chunks.get(d, [])}
            s, tok = select_arm("A0skip", ret, [float(x) for x in sc], [], cbi, budget, arm_edges=ARM_EDGES)
            ranks = evidence_ranks(ret, ev_q.evidence)
            cranks = evidence_ranks([x.chunk for x in s], ev_q.evidence)
            m = variant_metrics(ranks, cranks)
            per[variant][u.id] = m
            rows.append({"record": "retrieval", "pair_id": u.id, "variant": variant, "question_id": q.id,
                         "twin_id": e.id, "game": u.game, "query_chars": len(q.text), "n_evidence": len(ev_q.evidence),
                         "evidence_ranks_reranked": ranks, "evidence_ranks_context": cranks,
                         "retrieved_chunk_ids": [c.id for c in ret[:10]], "context_chunk_ids": [x.chunk.id for x in s],
                         "context_tokens": tok, **m, "model": f"{sel['embedding']}+{sel['reranker']}", "provider": "local",
                         "date": date,
                         **({"translation": trans[u.id]["text"], "translation_model": trans[u.id]["model"],
                             "translation_provider": trans[u.id]["provider"]} if variant == "UA-translated" else {})})
    stand.close()

    ids = [u.id for u, _ in pairs]
    comps = compare(per, ids, n_boot, seed)
    crit = criterion(per, ids)
    means = {}
    for v in VARIANTS:
        means[v] = {}
        for m in ("recall5", "allrec_ctx", "mrr"):
            means[v][m] = bootstrap_ci([per[v][i][m] for i in ids], n_boot, seed)

    # ---- P10 answers (existing only)
    p10 = {name: load_p10_verdicts(ROOT / p) for name, p in P10.items()}
    ans_rows = []
    for u, e in pairs:
        r = {"pair_id": u.id, "twin_id": e.id}
        for name, d in p10.items():
            r[f"{name}:UA"] = d.get(u.id, "no P10 answer")
            r[f"{name}:EN"] = d.get(e.id, "no P10 answer")
        ans_rows.append(r)
    ans_summary = {}
    for name, d in p10.items():
        both = [(u.id, e.id) for u, e in pairs if u.id in d and e.id in d]
        sc_ = {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}
        ans_summary[name] = {
            "n_pairs_with_both": len(both),
            "UA_correct": sum(d[a_] == "correct" for a_, _ in both), "EN_correct": sum(d[b_] == "correct" for _, b_ in both),
            "UA_score": statistics.fmean(sc_.get(d[a_], 0.0) for a_, _ in both) if both else None,
            "EN_score": statistics.fmean(sc_.get(d[b_], 0.0) for _, b_ in both) if both else None}

    # ---- write
    out.mkdir(parents=True, exist_ok=True)
    with (out / "results.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        for r in comps:
            f.write(json.dumps({"record": "paired", **r}, ensure_ascii=False) + "\n")
        f.write(json.dumps({"record": "criterion", **crit}, ensure_ascii=False) + "\n")
        for r in ans_rows:
            f.write(json.dumps({"record": "p10_answers", **r}, ensure_ascii=False) + "\n")
        f.write(json.dumps({"record": "p10_summary", **ans_summary}, ensure_ascii=False) + "\n")

    tdir = ROOT / "reports" / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    with (tdir / "p11_ukrainian.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["kind", "name", "n", "metric", "mean_or_diff", "ci_lo", "ci_hi"])
        for v in VARIANTS:
            for m, (mu, lo, hi) in means[v].items():
                w.writerow(["variant", v, len(ids), m, f"{mu:.4f}", f"{lo:.4f}", f"{hi:.4f}"])
        for c in comps:
            for m in ("recall5", "allrec_ctx", "mrr"):
                w.writerow(["paired_diff", c["comparison"], c["n"], m, f"{c[m + '_diff']:.4f}", f"{c[m + '_lo']:.4f}",
                            f"{c[m + '_hi']:.4f}"])

    def rk(x):
        return "-" if x is None else str(x)

    md = ["# P11 (Ukrainian part): EN twin vs UA-direct vs UA-translated", "",
          f"**PILOT SAMPLE: n={len(ids)} question pairs.** CIs are very wide; no significance claims. Pipeline: structural chunks, "
          f"bge-m3, hybrid RRF (30+30), bge-reranker-v2-m3 top-30, scope A, A0skip packing at {budget} est. tokens. "
          f"Translation: `{model}` via router (experiment mode, no fallback), 1 request per question, max_completion_tokens "
          f"{TRANSLATE_MAX_TOKENS}. Recall@5 and MRR are over the reranked list; all-evidence recall over the whole packed "
          f"context. UA variants are scored against the UA question's evidence, EN against the EN twin's evidence. "
          f"CI = bootstrap 95% ({n_boot}, seed {seed}).", "",
          "## Per variant", "", "| variant | Recall@5 [CI] | all-evidence @2500 [CI] | MRR [CI] |", "|---|---|---|---|"]
    for v in VARIANTS:
        md.append(f"| {v} | " + " | ".join(f"{means[v][m][0]:.3f} [{means[v][m][1]:.3f}, {means[v][m][2]:.3f}]"
                                           for m in ("recall5", "allrec_ctx", "mrr")) + " |")
    md += ["", "## Paired differences (first minus second)", "",
           "| comparison | Recall@5 diff [CI] | all-evidence diff [CI] | MRR diff [CI] |", "|---|---|---|---|"]
    for c in comps:
        md.append(f"| {c['comparison']} | " + " | ".join(
            f"{c[m + '_diff']:+.3f} [{c[m + '_lo']:+.3f}, {c[m + '_hi']:+.3f}]" for m in ("recall5", "allrec_ctx", "mrr")) + " |")
    md += ["", "## PILOT criterion (gap <= 10 pp Recall@5 for the better UA variant)", "",
           f"Recall@5: EN {crit['recall5']['EN']:.3f}, UA-direct {crit['recall5']['UA-direct']:.3f}, UA-translated "
           f"{crit['recall5']['UA-translated']:.3f}. Better UA variant: {crit['best_ua_variant']}; gap EN minus it = "
           f"{crit['gap_pp']:.1f} pp. **Criterion {'MET' if crit['met'] else 'NOT MET'}.**", "",
           "## Per question (evidence ranks: reranked list / packed context; '-' = not found)", "",
           "| pair | variant | evid. | ranks reranked | ranks context | Recall@5 | MRR | all-evid |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['pair_id']} | {r['variant']} | {r['n_evidence']} | {', '.join(rk(x) for x in r['evidence_ranks_reranked'])} | "
                  f"{', '.join(rk(x) for x in r['evidence_ranks_context'])} | {r['recall5']:.0f} | {r['mrr']:.3f} | {r['allrec_ctx']:.0f} |")
    md += ["", "## Translations", "", "| pair | UA | translation |", "|---|---|---|"]
    for u, _ in pairs:
        md.append(f"| {u.id} | {u.text.replace('|', '/')} | {trans[u.id]['text'].replace('|', '/')} |")
    md += ["", "## Answer correctness from existing P10 runs (no new generation)", "",
           "Judge verdicts as recorded in P10 (generator runs: " + ", ".join(f"`{p}`" for p in P10.values()) + "). "
           "'no P10 answer' = that question is not in the P10 run.", ""]
    names = list(p10)
    md += ["| pair | " + " | ".join(f"{n} UA | {n} EN" for n in names) + " |", "|---|" + "---|---|" * len(names)]
    for r in ans_rows:
        md.append(f"| {r['pair_id']} | " + " | ".join(f"{r[f'{n}:UA']} | {r[f'{n}:EN']}" for n in names) + " |")
    md.append("")
    for n, s in ans_summary.items():
        md.append(f"- {n}: pairs where both UA and EN have a P10 answer: {s['n_pairs_with_both']}; UA correct "
                  f"{s['UA_correct']}, EN correct {s['EN_correct']}; mean score (correct=1, partial=0.5) UA "
                  f"{s['UA_score'] if s['UA_score'] is None else round(s['UA_score'], 3)}, EN "
                  f"{s['EN_score'] if s['EN_score'] is None else round(s['EN_score'], 3)}.")
    md += ["", f"Runtime {time.time() - t0:.0f} s, device {a.device}. Table: reports/tables/p11_ukrainian.csv."]
    (out / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"done {time.time() - t0:.0f}s; criterion met={crit['met']} gap={crit['gap_pp']:.1f}pp")
    return 0


if __name__ == "__main__":
    sys.exit(main())
