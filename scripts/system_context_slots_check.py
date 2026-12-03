"""Context slots of deliberately selected documents (NO real LLM calls): per question, which documents the system
selected (user-selected, auto-selected by name in the question or by the planner) and how many chunks each of them
contributes to the context, before (retrieval.GUARANTEE_SELECTED = False) and after (True) the minimum-slot rule.

  python scripts/system_context_slots_check.py [--scenario plan|noplan|scope] [--cap 16000|6000] [--out runs/<d>_context_slots]
Scenarios (all use the REAL retrieval: bge-m3, reranker, Qdrant, Postgres; the LLM planner is only read from the router
disk cache, a cache miss = no plan = the old path; the transport raises, so no network call is possible):
  plan   no document selected by the user (like the demo), cached planner plans (what ask() does)
  noplan same, no planner (select_context without a plan = the stored demo `context_chunk_ids` path)
  scope  the dataset `scope` documents are selected by the user, cached planner plans
Out: results_<scenario>_<off|on>.jsonl, summary.md (tables per question, gold-fact presence, score statistics)."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.argv, _argv = [sys.argv[0]], sys.argv[1:]          # the coverage script reads sys.argv at import (--planner)
import system_retrieval_coverage as cov  # noqa: E402  (sets RULESAPP_LLM=fake, sys.path, .env)
sys.argv = [sys.argv[0]] + _argv


def cache_only_router():
    """Real router in system mode whose transport always raises: only the disk cache can answer."""
    import tempfile
    from ragrules.llm.router import Router
    from rulesapp.deps import LIMITS_SYSTEM

    def boom(*a, **k):
        raise RuntimeError("no network in this script")
    return Router(LIMITS_SYSTEM, "cache", Path(tempfile.gettempdir()) / "ctx_slots_ledger.jsonl", transport=boom,
                  mode="system")


def per_doc(r: dict, key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for i in r[key]:
        d = r["chunk_docs"].get(i, i.rsplit(":", 2)[0])
        out[d] = out.get(d, 0) + 1
    return out


def short(d: str) -> str:
    return d.replace("carcassonne-expansion-3--the-princess--the-dragon", "carc-exp3")[:22]


def gold_chunk_scores(rows: list[dict]) -> list[dict]:
    """For every gold fact whose quote sits in one chunk: score of that chunk, best score of the question, rank."""
    out = []
    for r in rows:
        sc = r["cand_scores"]
        if not sc:
            continue
        top = max(sc.values())
        ranked = sorted(sc.values(), reverse=True)
        for f in r["facts"]:
            cid = f.get("chunk_id") or f.get("db_chunk_id")
            if cid is None or cid not in sc:
                continue
            out.append({"id": r["id"], "chunk": cid, "score": sc[cid], "gap": round(top - sc[cid], 3),
                        "rank": ranked.index(sc[cid]) + 1, "in_model": f["in_model_context"]})
    return out


def quantiles(xs: list[float]) -> str:
    if not xs:
        return "-"
    xs = sorted(xs)
    q = lambda p: xs[min(len(xs) - 1, int(p * (len(xs) - 1) + 0.5))]  # noqa: E731
    return f"n={len(xs)} min {xs[0]:.2f} p10 {q(.1):.2f} p25 {q(.25):.2f} median {q(.5):.2f} max {xs[-1]:.2f}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenario", choices=("plan", "noplan", "scope"), default="plan")
    ap.add_argument("--cap", type=int, default=16000, help="request cap of the primary model (limits_system.yaml)")
    ap.add_argument("--out", default=f"runs/{dt.date.today().isoformat()}_context_slots")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--only", default=None, help="comma list of question ids")
    ap.add_argument("--variants", default="off,on", help="off = current rule, on = minimum slot for selected documents")
    a = ap.parse_args(argv)
    out = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    from sqlalchemy.orm import Session
    from rulesapp.db import get_engine
    from rulesapp.ingest import indexer
    from rulesapp.models import Game
    from rulesapp.qa import retrieval
    from rulesapp.seed import slugify
    cov.NoLLM.request_cap = lambda self, model: a.cap
    db = Session(get_engine())
    games = {g.slug: g for g in db.query(Game)}
    embed, rerank = indexer.get_encoder(), retrieval.default_rerank()
    qs = cov.load_jsonl(cov.QUESTIONS)[: a.limit]
    if a.only:
        qs = [q for q in qs if q["id"] in a.only.split(",")]
    router = cache_only_router() if a.scenario in ("plan", "scope") else None
    results: dict[str, list[dict]] = {}
    for variant in a.variants.split(","):
        retrieval.GUARANTEE_SELECTED = variant == "on"
        rows = []
        for q in qs:
            g = games.get(slugify(q["game"]))
            if g is None:
                continue
            r = cov.run_question(db, g.id, g, q, a.scenario == "scope", embed, rerank, router)
            r["n_ctx_per_doc_retrieved"] = per_doc(r, "retrieved_chunk_ids")
            r["n_ctx_per_doc_model"] = per_doc(r, "model_chunk_ids")
            rows.append(r)
            print(variant, r["id"], f"{r['n_in_model']}/{r['n_facts']}", flush=True)
        results[variant] = rows
        (out / f"results_{a.scenario}_{variant}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    (out / f"summary_{a.scenario}.md").write_text(summarize(a, results), encoding="utf-8")
    from ragrules.runmeta import write_config
    write_config(out, {"scenario": a.scenario, "cap": a.cap, "variants": a.variants, "llm_calls": 0,
                       "questions": str(cov.QUESTIONS.relative_to(ROOT))}, seed=0)
    print(f"-> {out}")
    return 0


def summarize(a, results: dict[str, list[dict]]) -> str:
    L = [f"# Context slots, scenario `{a.scenario}`, cap {a.cap} (no LLM)", "",
         "Chunks per deliberately selected document (user-selected or auto-selected) in the final model context "
         "(after build_messages trimming). off = current code, on = minimum-slot rule.", ""]
    variants = list(results)
    base = {r["id"]: r for r in results[variants[0]]}
    L += ["| id | selected docs (user + auto) | " + " | ".join(f"chunks/doc {v}" for v in variants) + " | " +
          " | ".join(f"facts {v}" for v in variants) + " | " + " | ".join(f"tokens {v}" for v in variants) + " |",
          "|---|---|" + "---|" * (3 * len(variants))]
    for qid, r0 in base.items():
        sel_docs = list(dict.fromkeys(list(r0["selected_documents"]) + list(r0["auto_documents"])))
        rows = [next(x for x in results[v] if x["id"] == qid) for v in variants]
        cells = ["; ".join(f"{short(d)}={rw['n_ctx_per_doc_model'].get(d, 0)}" for d in sel_docs) or "-" for rw in rows]
        L.append(f"| {qid} | {', '.join(short(d) for d in sel_docs) or '-'} | " + " | ".join(cells) + " | " +
                 " | ".join(f"{rw['n_in_model']}/{rw['n_facts']}" for rw in rows) + " | " +
                 " | ".join(str(rw["tokens_after_trim"]) for rw in rows) + " |")
    L += ["", "## Totals", "", "| variant | facts in retrieved | facts in model | max tokens before trim | max prompt est | "
          "selected docs with 0 chunks in model |", "|---|---|---|---|---|---|"]
    for v in variants:
        rows = results[v]
        zero = sum(1 for r in rows for d in dict.fromkeys(list(r["selected_documents"]) + list(r["auto_documents"]))
                   if r["n_ctx_per_doc_model"].get(d, 0) == 0)
        L.append(f"| {v} | {sum(r['n_in_retrieved'] for r in rows)}/{sum(r['n_facts'] for r in rows)} | "
                 f"{sum(r['n_in_model'] for r in rows)}/{sum(r['n_facts'] for r in rows)} | "
                 f"{max(r['tokens_before_trim'] for r in rows)} | {max(r['prompt_tokens_est'] for r in rows)} | {zero} |")
    L += ["", "## Gold-chunk reranker scores (variant " + variants[0] + ")", ""]
    gs = gold_chunk_scores(results[variants[0]])
    L += [f"- score of the chunk holding a gold quote: {quantiles([g['score'] for g in gs])}",
          f"- gap to the best candidate of the question: {quantiles([g['gap'] for g in gs])}",
          f"- rank among candidates: {quantiles([float(g['rank']) for g in gs])}"]
    gold_ids = {g["chunk"] for g in gs}
    others, allg = [], []
    for r in results[variants[0]]:
        sc = r["cand_scores"]
        if sc:
            top = max(sc.values())
            others += [top - s for i, s in sc.items() if i not in gold_ids]
            allg += [top - s for s in sc.values()]
    L += [f"- gap of the OTHER candidates (no gold quote): {quantiles(others)}"]
    from rulesapp.qa import retrieval
    fl = retrieval.SLOT_FLOOR_GAP
    L += [f"- sanity floor SLOT_FLOOR_GAP={fl}: gold chunks below it {sum(g['gap'] > fl for g in gs)}/{len(gs)}; "
          f"other candidates below it {sum(x > fl for x in others)}/{len(others)}"]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
