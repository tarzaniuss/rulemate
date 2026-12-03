"""E2 answers (S2.2c): is correctness of Gemini answers lower for Ukrainian questions than for their English originals,
with the retrieval variant chosen by E2 (dense + bge-reranker-v2-m3, structural chunks, budget 2500 tok, scope A)?

  python scripts/run_e2_answers.py --out runs/<date>_e2_answers --dry-run     # contexts + token/call estimate, fake router
  python scripts/run_e2_answers.py --out runs/<date>_e2_answers               # full run (REAL calls); rerun to resume

Generation: gemini-3.5-flash-lite (experiment mode, no fallback, same prompt/limits as P10; scripts/run_p10.py is reused).
Judge: qwen-3.8-27b on Cerebras, reasoning_effort=none, 900 completion tokens (= `judgments_common` of P10).
Resumable: contexts.jsonl (reused if present), answers_full.jsonl, judgments.jsonl; the router cache also answers repeats.
Pairs = Ukrainian questions with evidence (not unanswerable) + their `paired_with` English original with evidence.
Output: config.yaml, results.jsonl (short answers), summary.md; reports/tables/e2_answers.csv (not in --dry-run).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_p10 as p10  # noqa: E402
import yaml  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from ragrules.eval.judge import build_judge_prompt, check_families, resolve_judge_name  # noqa: E402
from ragrules.eval.retrieval import bootstrap_ci, paired_diff_ci  # noqa: E402
from ragrules.generate import DEFAULT_MAX_COMPLETION, PROMPT_VERSION, build_answer_prompt, count_tokens  # noqa: E402
from ragrules.llm.router import Router  # noqa: E402

GEN = "gemini-3.5-flash-lite"
JUDGE = "qwen-3.8-27b"
JUDGE_MCT = 900
JUDGE_EFFORT = "none"
USD_IN, USD_OUT = 0.60, 1.20          # per 1M tokens, Cerebras qwen price ASSUMPTION from limits.yaml
SCORE = {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}


def select_pairs(questions, e2_cfg=None) -> list[tuple]:
    """(uk, en): uk question with evidence, not unanswerable, whose `paired_with` twin has evidence too."""
    by = {q.id: q for q in questions}
    pairs = []
    for q in questions:
        if q.language != "uk" or not q.paired_with or q.paired_with not in by:
            continue
        e = by[q.paired_with]
        if q.evidence and e.evidence and q.qtype != "unanswerable" and e.qtype != "unanswerable":
            pairs.append((q, e))
    return pairs


def build_contexts(stand, spec, qs, budget: int, mode: str = "A") -> dict[str, list[dict]]:
    from ragrules.retrieve.budget import select_by_tokens
    out = {}
    for q in qs:
        ret, _ = stand.ranked_chunks(spec, q, mode)
        sel, _ = select_by_tokens(ret, budget)
        out[q.id] = [{"chunk_id": c.id, "document_id": c.document_id, "page": c.pages[0] if c.pages else 1,
                      "section_path": list(c.section_path), "text": c.text} for c in sel]
    return out


def paired_summary(rows: list[dict], pairs, n_boot: int = 2000, seed: int = 0) -> dict:
    """rows: results records (question_id, judge). Only pairs where both sides have a verdict count."""
    v = {r["question_id"]: (r.get("judge") or {}).get("verdict") for r in rows}
    both = [(u.id, e.id) for u, e in pairs if v.get(u.id) in SCORE and v.get(e.id) in SCORE]
    ua = [1.0 if v[a] == "correct" else 0.0 for a, _ in both]
    en = [1.0 if v[b] == "correct" else 0.0 for _, b in both]
    ua_s = [SCORE[v[a]] for a, _ in both]
    en_s = [SCORE[v[b]] for _, b in both]
    nan = (float("nan"),) * 3
    return {"n_pairs": len(both),
            "ua_correct": bootstrap_ci(ua, n_boot, seed) if both else nan,
            "en_correct": bootstrap_ci(en, n_boot, seed) if both else nan,
            "diff_correct": paired_diff_ci(ua, en, n_boot, seed) if both else nan,
            "diff_score": paired_diff_ci(ua_s, en_s, n_boot, seed) if both else nan,
            "ua_only": sum(a == 1 and b == 0 for a, b in zip(ua, en)),
            "en_only": sum(a == 0 and b == 1 for a, b in zip(ua, en)),
            "both_correct": sum(a == 1 and b == 1 for a, b in zip(ua, en)),
            "both_not": sum(a == 0 and b == 0 for a, b in zip(ua, en))}


def _ci(t):
    return "n/a" if t[0] != t[0] else f"{100 * t[0]:.1f}% [{100 * t[1]:.1f}, {100 * t[2]:.1f}]"


def _d(t):
    return "n/a" if t[0] != t[0] else f"{100 * t[0]:+.1f} pp [{100 * t[1]:+.1f}, {100 * t[2]:+.1f}]"


def estimate(qs, ctxs, max_completion: int = DEFAULT_MAX_COMPLETION) -> dict:
    """Token/cost estimate of the full run (no calls). Judge input = real judge prompt with a 200-word placeholder answer."""
    gen_in = judge_in = worst = 0
    for q in qs:
        p = build_answer_prompt(q, ctxs[q.id], q.language, max_completion)
        gen_in += p.est_prompt_tokens
        worst = max(worst, p.est_prompt_tokens + max_completion)
        msgs = build_judge_prompt(q.text, q.reference_answer, "x " * 100, [e.quote for e in q.evidence],
                                  unanswerable=False, contexts_text="\n\n".join(c["text"] for c in ctxs[q.id]),
                                  max_completion_tokens=JUDGE_MCT)
        judge_in += sum(count_tokens(m["content"]) for m in msgs)
    n = len(qs)
    return {"n": n, "gen_prompt_tokens": gen_in, "gen_max_request": worst, "judge_prompt_tokens": judge_in,
            "judge_output_tokens_assumed": 200 * n,
            "cerebras_usd": (judge_in * USD_IN + 200 * n * USD_OUT) / 1e6,
            "cerebras_usd_worst": (judge_in * USD_IN + JUDGE_MCT * n * USD_OUT) / 1e6}


def run_answers(router, qs, ctxs, out: Path, limit=None, retry_failed=False) -> str | None:
    stop = p10.run_generation(router, qs, ctxs, out, GEN, None, DEFAULT_MAX_COMPLETION, limit)
    if stop is None:
        stop = p10.run_judging(router, qs, ctxs, out, JUDGE, JUDGE_EFFORT, JUDGE_MCT, retry_failed, limit,
                               jfile="judgments.jsonl", role="common")
    return stop


def write_summary(rows, pairs, out: Path, run_id: str, est: dict | None, n_boot=2000, seed=0) -> dict:
    s = paired_summary(rows, pairs, n_boot, seed)
    lines = [f"# E2 answers: Ukrainian vs English originals ({GEN}, judge {JUDGE} on Cerebras)", "",
             f"Run `{run_id}`. Retrieval = E2 choice (dense + bge-reranker-v2-m3, structural, 2500 tok, scope A). "
             f"Pairs: {len(pairs)}; both sides judged: {s['n_pairs']}. Bootstrap 95% CI ({n_boot}, seed {seed}) "
             "over pairs (`paired_with`). Correct = share of verdict `correct`; score = correct 1, partial 0.5, incorrect 0.", "",
             "| | value (95% CI) |", "|---|---|",
             f"| UA correct | {_ci(s['ua_correct'])} |", f"| EN correct | {_ci(s['en_correct'])} |",
             f"| paired diff UA - EN, correct | {_d(s['diff_correct'])} |",
             f"| paired diff UA - EN, score | {_d(s['diff_score'])} |", "",
             f"Pairs: both correct {s['both_correct']}, only UA {s['ua_only']}, only EN {s['en_only']}, "
             f"neither {s['both_not']}.", ""]
    if est:
        lines.append(f"Planned load: {est['n']} generations + {est['n']} judgments; estimated Cerebras cost "
                     f"${est['cerebras_usd']:.3f}.")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return s


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--config", default="experiments/e2.yaml")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--limit", type=int, help="process at most N items per stage (testing)")
    ap.add_argument("--retry-failed-judge", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="real local retrieval, fake router, no LLM calls")
    a = ap.parse_args(argv)
    import run_p8 as p8
    from ragrules.generate import load_contexts
    from ragrules.retrieve.stand import Stand, load_selected
    cfg = yaml.safe_load((ROOT / a.config).read_text(encoding="utf-8"))
    sel = load_selected(ROOT / cfg["pipeline"]["selected"])
    B = cfg["pipeline"]["token_budget"]
    sel["questions"] = list(dict.fromkeys(p for ps in cfg["question_sets"].values() for p in ps))
    sel["context_budget_tokens"] = B
    out = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    run_id = out.name
    stand = Stand(sel, a.device, a.batch_size, None, None, ROOT)
    pairs = [(u, e) for u, e in select_pairs(stand.questions) if u.id in stand.qmap and e.id in stand.qmap]
    qs = [q for u, e in pairs for q in (u, e)]
    ctx_path = out / "contexts.jsonl"
    if ctx_path.exists():
        ctxs = load_contexts(ctx_path)
    else:
        spec = p8.sp(sel, chunking=cfg["pipeline"]["chunking"], ctx="none", reranker=cfg["pipeline"]["reranker"],
                     indexing="dense")
        stand.prepare(spec)
        stand.release_embedder()
        ctxs = build_contexts(stand, spec, qs, B, cfg["pipeline"]["scope"])
        with ctx_path.open("w", encoding="utf-8") as f:
            for q in qs:
                f.write(json.dumps({"question_id": q.id, "contexts": ctxs[q.id]}, ensure_ascii=False) + "\n")
    stand.close()
    est = estimate(qs, ctxs)
    check_families(GEN, resolve_judge_name(JUDGE))
    print(f"pairs {len(pairs)}, questions {len(qs)}; Gemini calls {len(qs)} (RPD 500), Cerebras judge calls {len(qs)}")
    print(f"est. Gemini prompt tokens {est['gen_prompt_tokens']} (max request {est['gen_max_request']}); "
          f"judge prompt tokens {est['judge_prompt_tokens']}; Cerebras ~${est['cerebras_usd']:.3f} "
          f"(worst ${est['cerebras_usd_worst']:.3f})")
    cfg_out = {"stage": "E2 answers", "generator": GEN, "judge": JUDGE, "judge_reasoning_effort": JUDGE_EFFORT,
               "judge_max_completion_tokens": JUDGE_MCT, "max_completion_tokens": DEFAULT_MAX_COMPLETION,
               "prompt_version": PROMPT_VERSION, "router_mode": "experiment", "fallback": False,
               "e2_config": a.config, "variant": "dense", "token_budget": B, "n_pairs": len(pairs),
               "pairs": [[u.id, e.id] for u, e in pairs],
               "contexts_sha256": hashlib.sha256(ctx_path.read_bytes()).hexdigest(), "estimate": est,
               "dry_run": a.dry_run}
    cfg_out["config_hash"] = hashlib.sha256(json.dumps(cfg_out, sort_keys=True).encode()).hexdigest()[:12]
    from ragrules.runmeta import write_config
    write_config(out, {"run_id": run_id, **cfg_out}, keep_meta=True)
    router = (Router(cache_dir=out / "_dry_cache", ledger_path=out / "_dry_cache/ledger.jsonl",
                     transport=p10.fake_transport, sleep=lambda s: None, mode="experiment")
              if a.dry_run else Router(mode="experiment"))
    stop = run_answers(router, qs, ctxs, out, a.limit, a.retry_failed_judge)
    rows = p10.build_results(qs, out, run_id, cfg_out["config_hash"])
    s = write_summary(rows, pairs, out, run_id, est)
    if not a.dry_run:
        import csv
        with (ROOT / "reports/tables/e2_answers.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["metric", "mean", "lo", "hi", "n_pairs"])
            for k in ("ua_correct", "en_correct", "diff_correct", "diff_score"):
                w.writerow([k, *s[k], s["n_pairs"]])
    if stop:
        print(p10.STOP_MSG.format(why=stop))
        return 3
    print(f"done: {len(rows)}/{len(qs)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
