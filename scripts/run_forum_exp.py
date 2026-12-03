"""Forum experiment (research only): does a forum (BGG / Stack Exchange) help when the PDF does not answer?
Rules and criteria are fixed in experiments/forum.yaml BEFORE the run.

  python scripts/run_forum_exp.py --dry-run [--limit N]     # plan + request counts; no network, no LLM, no GPU
  python scripts/run_forum_exp.py --limit 3                 # REAL run (needs .env keys, see README.md)
  python scripts/run_forum_exp.py                           # full run; rerun the same command to resume
  python scripts/run_forum_exp.py --review-only             # rebuild annotations/forum_review.md (+ key) from state

Phase 1 (local, GPU): PDF retrieval as in E2 (dense + bge-reranker-v2-m3, structural, 2500 tok) -> pdf_contexts.jsonl.
Phase 2 (network + router): per question pdf_only answer; if the best reranker score < threshold or the model
refused -> rewrite query to English, BGG (web search -> thread ids -> XML API 2), Stack Exchange API, rerank
fragments, answers for bgg_only / se_only / both (identical contexts share one answer).
State (full texts, NOT for git): <out>/pdf_contexts.jsonl, <out>/forum_state.jsonl. In git: config.yaml,
results.jsonl (short extracts <= 300 chars + ids/links), summary.md. Router: mode=experiment, no fallback.
Questions whose `source_thread_id` is set never see that thread/question in forum results.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from ragrules.forum import review as rv  # noqa: E402
from ragrules.forum.common import ForumHTTPError, HttpClient, MissingConfig  # noqa: E402
from ragrules.forum.pipeline import (CONFIGS, PROMPT_VERSION, Deps, ForumCfg, OwnThreadInContext, preflight, run_question)  # noqa: E402
from ragrules.llm.router import BudgetExceeded, DailyLimitExceeded, RequestTooLarge, Router, _Exhausted  # noqa: E402
from ragrules.schemas import Question  # noqa: E402

SHORT = 300


def read_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def append_jsonl(p: Path, rec: dict) -> None:
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_questions(path: Path, dev_questions=()) -> list[Question]:
    """Evaluation set = file minus `dev_questions` (training questions of experiments/forum.yaml)."""
    qs = [Question(**json.loads(x)) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    qs = [q for q in qs if q.id not in set(dev_questions)]
    ids = [q.id for q in qs]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate question ids")
    return qs


def forum_cfg(cfg: dict) -> ForumCfg:
    k = cfg["forum"]
    return ForumCfg(max_forum_fragments=k["max_forum_fragments"], max_per_thread=k["max_per_thread"],
                    context_budget_tokens=cfg["context_budget_tokens"], bgg_max_threads=k["bgg_max_threads"],
                    bgg_max_articles=k["bgg_max_articles"], se_pagesize=k["se_pagesize"],
                    se_min_answer_score=k["se_min_answer_score"],
                    se_answers_per_question=k["se_answers_per_question"], fragment_words=k["fragment_words"])


# ---------------------------------------------------------------- dry run
def plan(n_questions: int, cfg: dict, env: dict, from_file: bool) -> dict:
    env = {**env, "SEARCH_API_PROVIDER": cfg["search"]["provider"]}
    fc = forum_cfg(cfg)
    n = n_questions
    p = {"questions": n, "from_file": from_file,
         "llm_generation_calls_max": n * 4, "llm_generation_calls_min": n,
         "llm_rewrite_calls_max (non-EN only)": n,
         "search_api_calls_max": n, "bgg_thread_calls_max": n * fc.bgg_max_threads,
         "se_api_calls_max": n * 2,
         "bgg_wait_min_at_interval": round(n * fc.bgg_max_threads * cfg["rate_limit_s"]["boardgamegeek.com"] / 60, 1)}
    print("PLAN (upper bounds; every question assumed triggered; cached responses cost nothing):")
    for k, v in p.items():
        print(f"  {k}: {v}")
    print(f"  search provider: {cfg['search']['provider']} (credit budget {cfg['search']['max_requests']})")
    if n > cfg["search"]["max_requests"]:
        print("  WARNING: planned search calls exceed the budget; later questions get no BGG results")
    try:
        preflight(env, cfg['search']['provider'])
        print("  env: all required variables are set")
    except MissingConfig as e:
        print(f"  env: NOT READY for a real run -> {e}")
    print(f"  env optional STACKEXCHANGE_KEY: {'set' if env.get('STACKEXCHANGE_KEY') else 'not set (300 SE requests/day)'}")
    return p


# ---------------------------------------------------------------- phase 1: PDF retrieval (local)
def pdf_phase(questions, out: Path, cfg: dict, device: str, batch_size: int = 16, extra_stand_questions=None) -> dict:
    """-> {question_id: {"best_score", "ranked":[ctx dicts], "note"}}; resumable via pdf_contexts.jsonl."""
    path = out / "pdf_contexts.jsonl"
    have = {r["question_id"]: r for r in read_jsonl(path)}
    todo = [q for q in questions if q.id not in have]
    if todo:
        import run_p8 as p8
        from ragrules.retrieve.stand import Stand, load_selected
        sel = load_selected(ROOT / cfg["pdf"]["selected"])
        sel["context_budget_tokens"] = cfg["context_budget_tokens"]
        stand = Stand(sel, device, batch_size, None, None, ROOT)     # same documents/index as E2 (no new index)
        for q in todo:
            if q.id not in stand.qmap:
                stand.questions.append(q)
                stand.qmap[q.id] = q
        spec = p8.sp(sel, chunking=cfg["pdf"]["chunking"], ctx="none", reranker=cfg["pdf"]["reranker"],
                     indexing=cfg["pdf"]["indexing"])
        stand.prepare(spec)
        stand.release_embedder()
        for q in todo:
            ret, scores = stand.ranked_chunks(spec, q, cfg["pdf"]["scope"])
            rec = {"question_id": q.id, "best_score": float(scores[0]) if scores else None,
                   "note": None if ret else "no PDF documents in the corpus for this question's scope",
                   "ranked": [{"chunk_id": c.id, "document_id": c.document_id, "page": c.pages[0] if c.pages else 1,
                               "section_path": list(c.section_path), "text": c.text} for c in ret[:15]],
                   "scores": [float(s) for s in scores[:15]]}
            append_jsonl(path, rec)
            have[q.id] = rec
        stand.close()
    return have


# ---------------------------------------------------------------- phase 2
def build_deps(cfg: dict, env: dict, device: str, dry: bool = False) -> Deps:
    from ragrules.forum.bgg import BggClient
    from ragrules.forum.search import SearchClient
    from ragrules.forum.se import SEClient
    preflight(env, cfg['search']['provider'])
    http = HttpClient(ROOT / "cache/forum", min_interval_s={**cfg["rate_limit_s"], "default": 1.0})
    from ragrules.retrieve import rerank as rr_mod
    state: dict = {}
    cache = rr_mod.ScoreCache(cfg["pdf"]["reranker"], ROOT / "cache/forum/rerank")

    def scorer(query: str, texts: list[str]) -> list[float]:
        try:
            return cache.scores(None, query, texts)
        except RuntimeError:
            if "rr" not in state:
                state["rr"] = rr_mod.Reranker(cfg["pdf"]["reranker"], device)
            return cache.scores(state["rr"], query, texts)

    return Deps(router=Router(mode="experiment"), generator=cfg["generator"], rewrite_model=cfg["rewrite_model"],
                scorer=scorer, search=SearchClient(http, cfg['search']['provider'], env, cfg['search']['max_requests']), bgg=BggClient(http), se=SEClient(http),
                max_completion=cfg["max_completion_tokens"])


def short_row(rec: dict, name: str, c: dict, run_id: str, chash: str) -> dict:
    row = {"run_id": run_id, "config_hash": chash, "question_id": rec["question_id"], "config": name,
           "language": rec["language"], "triggered": rec["triggered"], "best_pdf_score": rec["best_pdf_score"],
           "pdf_refused": rec.get("pdf_refused"), "query_en": rec.get("query_en"),
           "retrieval_s": rec.get("retrieval_s"), "total_s": rec.get("total_s"),
           "excluded_thread_id": rec.get("excluded_thread_id"),
           "own_thread_in_context": bool(rec.get("own_thread_in_context", False))}
    if "same_as" in c:
        return {**row, "same_as": c["same_as"], "reason": c["reason"]}
    return {**row, "answer": c["answer"][:SHORT] + (" ..." if len(c["answer"]) > SHORT else ""),
            "refusal": c["refusal"], "tokens": c["tokens"], "latency_s": c["latency_s"], "model": c["model"],
            "finish_reason": c["finish_reason"], "context_tokens": c["context_tokens"],
            "citations": [{**x, "quote": x["quote"][:SHORT]} for x in c["citations"]],
            "forum_fragments": [{k: f[k] for k in ("frag_id", "source", "thread_id", "post_id", "author", "url",
                                                   "rerank_score", "excerpt")} for f in c["forum_fragments"]]}


def write_outputs(records, out: Path, run_id: str, chash: str, n_total: int) -> None:
    with (out / "results.jsonl").open("w", encoding="utf-8") as f:
        for r in records:
            for name in CONFIGS:
                f.write(json.dumps(short_row(r, name, r["configs"][name], run_id, chash), ensure_ascii=False) + "\n")
    trig = [r for r in records if r["triggered"]]
    lines = [f"# Forum experiment run `{run_id}`", "",
             f"Questions processed {len(records)}/{n_total}; PDF insufficient (best score below threshold or refusal): "
             f"{len(trig)}. Ratings are made by Vadym only (annotations/forum_review.md); the analysis is "
             "scripts/forum_exp_analyze.py -> reports/forum_exp.md. Texts of forum posts are not stored in git: "
             "results.jsonl holds <= 300-char excerpts and links.", "",
             "| source | questions with fragments found |", "|---|---|"]
    for src in ("bgg", "se"):
        k = sum(bool((r.get("retrieval") or {}).get(src, {}).get("n_fragments")) for r in trig)
        lines.append(f"| {src} | {k}/{len(trig)} |")
    errs = [(r["question_id"], s, v["error"]) for r in trig for s, v in (r.get("retrieval") or {}).items() if v.get("error")]
    if errs:
        lines += ["", f"Retrieval errors ({len(errs)}):"] + [f"- {q} {s}: {e}" for q, s, e in errs[:20]]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def pdf_checks(path: Path) -> dict:
    """{question_id: (pdf_check, pdf_check_note)} from the raw question file (Question model does not carry them)."""
    out = {}
    for x in path.read_text(encoding="utf-8").splitlines():
        if x.strip():
            d = json.loads(x)
            out[d["id"]] = (d.get("pdf_check"), d.get("pdf_check_note"))
    return out


def make_review(records, questions, ann_dir: Path, seed: int, checks=None) -> None:
    md, key = rv.build_review(records, {q.id: q for q in questions}, seed, checks)
    (ann_dir / "forum_review.md").write_text(md, encoding="utf-8")
    (ann_dir / "forum_review_key.json").write_text(rv.dump_key(key), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="experiments/forum.yaml")
    ap.add_argument("--questions", help="default: questions_file from the yaml")
    ap.add_argument("--out", help="default runs/<today>_forum_exp")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--assume-questions", type=int, default=30, help="dry-run only, if the question file is missing")
    ap.add_argument("--review-only", action="store_true")
    ap.add_argument("--annotations-dir", default=str(ROOT / "annotations"))
    a = ap.parse_args(argv)

    cfg = yaml.safe_load((ROOT / a.config).read_text(encoding="utf-8"))
    qpath = Path(a.questions) if a.questions else ROOT / cfg["questions_file"]
    out = Path(a.out) if a.out else ROOT / "runs" / f"{date.today().isoformat()}_forum_exp"
    if not out.is_absolute():
        out = ROOT / out
    if qpath.exists():
        qs = load_questions(qpath, cfg.get("dev_questions", []))
        if a.limit:
            qs = qs[:a.limit]
    elif a.dry_run:
        qs = []
    else:
        print(f"Question file {qpath} not found (it is made by the annotator).")
        return 2
    if a.dry_run:
        plan(len(qs) if qs else a.assume_questions, cfg, dict(os.environ), bool(qs))
        print(f"  would write to: {out}")
        return 0

    out.mkdir(parents=True, exist_ok=True)
    state_path = out / "forum_state.jsonl"
    if a.review_only:
        make_review(read_jsonl(state_path), qs, Path(a.annotations_dir), cfg["review_seed"], pdf_checks(qpath))
        print(f"review sheet written to {a.annotations_dir}")
        return 0
    try:
        preflight(dict(os.environ), cfg['search']['provider'])
    except MissingConfig as e:
        print(f"Cannot start: {e}\nSee README.md (forum experiment keys).")
        return 2

    run_id = out.name
    c_all = {"stage": "forum_exp", "prompt_version": PROMPT_VERSION, "config_file": a.config, "yaml": cfg,
             "questions_file": str(qpath), "n_questions": len(qs),
             "questions_sha256": hashlib.sha256(qpath.read_bytes()).hexdigest(), "router_mode": "experiment",
             "fallback": False}
    chash = hashlib.sha256(json.dumps(c_all, sort_keys=True, default=str).encode()).hexdigest()[:12]
    from ragrules.runmeta import write_config
    write_config(out, {"run_id": run_id, **c_all, "config_hash": chash}, keep_meta=True)

    pdf = pdf_phase(qs, out, cfg, a.device)
    deps = build_deps(cfg, dict(os.environ), a.device)
    done = {r["question_id"] for r in read_jsonl(state_path)}
    todo = [q for q in qs if q.id not in done]
    fc = forum_cfg(cfg)
    stop = None
    for i, q in enumerate(todo, 1):
        try:
            rec = run_question(deps, q, pdf[q.id], fc, cfg["trigger"]["threshold"])
        except (BudgetExceeded, DailyLimitExceeded, _Exhausted) as e:
            stop = f"{type(e).__name__}: {e}"
            break
        except OwnThreadInContext as e:                       # safety net: stop this question with an error
            print(f"[ERROR] {e}")
            append_jsonl(out / "errors.jsonl", {"question_id": q.id, "error": str(e)})
            continue
        except (RequestTooLarge, ForumHTTPError) as e:
            print(f"[skip] {q.id}: {e}")
            continue
        append_jsonl(state_path, rec)
        print(f"[{i}/{len(todo)}] {q.id} triggered={rec['triggered']} total {rec['total_s']}s")
    records = [r for r in read_jsonl(state_path) if r["question_id"] in {q.id for q in qs}]
    write_outputs(records, out, run_id, chash, len(qs))
    make_review(records, qs, Path(a.annotations_dir), cfg["review_seed"], pdf_checks(qpath))
    if stop:
        print(f"Stopped: {stop}. Progress saved; rerun the same command to continue.")
        return 3
    print(f"done: {len(records)}/{len(qs)}; review sheet: annotations/forum_review.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
