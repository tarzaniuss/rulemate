"""S2.6: regression of the SYSTEM against the pilot (SPEC 11, gate M1).

Part 1 (no LLM)   `--part retrieval`: the 67 answerable bgg+agent questions go through the SERVICE
  `rulesapp.qa.retrieval.retrieve` (scope A as in the pilot, the same 19 documents, BM25 over that same set so the IDF
  matches, 30 candidates, bge-reranker-v2-m3, whole chunks under 2500 tokens). Two modes:
    hybrid = pilot configuration  -> criterion: all-evidence in context and Recall@5 within +-0.02 of the pilot
             run `runs/2026-10-08_p8_context_curve` (variant tok2500, scope A: all-evidence 0.851);
    dense  = system configuration (DECISIONS 29) -> reported, no criterion, paired CI against hybrid.
  Metrics = ragrules.eval.retrieval (evidence_ranks / recall_at_k / all_recall_at_k, hit = chunk_hits >= 80% words).
  Recall@5 = recall_at_k(ranks of the top-10 reranked list, 5) as in run_e2.py; the context_curve run has no such
  column, so the pilot reference is recomputed by the pilot code (Stand, disk caches) and stored in
  <out>/pilot_reference.json (its all-evidence must equal 0.851, checked).
  Isolation: own Postgres database `rulesapp_regression` and own Qdrant collection `reg_app_chunks_structural`.

Part 2 (LLM)      `--part answers`: 20 questions (deterministic sample of the 76 P10 questions, stratified by qtype,
  seed fixed in config) -> service retrieval (dense, 2500) -> `generation.answer` with Router(mode="experiment") and
  NO fallback -> judge qwen-3.8-27b (Cerebras, as `judgments_common`) -> correct share with CI vs the pilot answers
  (P10, same judge) on the same questions and on all 76. `--stage generate|judge|all`. Resumable.
  Never run without the author's go-ahead: real LLM calls.

  python scripts/system_regression.py --part retrieval --limit-questions 5 --out runs/smoke_s2   # smoke
  python scripts/system_regression.py --part retrieval                                          # full part 1
  python scripts/system_regression.py --part answers --dry-run                                  # plan, no calls
  python scripts/system_regression.py --part answers                                            # full part 2
  python scripts/system_regression.py --part report                                             # rebuild summary only
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app" / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

PILOT_RUN = "runs/2026-10-08_p8_context_curve"
PILOT_VARIANT, PILOT_SCOPE = "tok2500", "A"
BUDGET = 2500
TOL = 0.02
REG_DB = "rulesapp_regression"
COLLECTION = "reg_app_chunks_structural"
METHOD = "structural"
P10_RUNS = {"gemini-3.5-flash-lite": "runs/2026-10-09_p10_gemini", "openai/gpt-oss-120b": "runs/2026-10-09_p10_gptoss120b"}
ANSWER_N = 20
SAMPLE_SEED = 20261010
JUDGE_NAME = "qwen-3.8-27b"
SYSTEM_LIMITS = ROOT / "app" / "backend" / "rulesapp" / "limits_system.yaml"
SHORT_ANSWER_CHARS = 600
N_BOOT, BOOT_SEED = 2000, 0


# ------------------------------------------------------------------------------------------------ pure logic
def mean(xs) -> float:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def criterion(system: float, reference: float, tol: float = TOL) -> dict:
    """|system - reference| <= tol (tiny epsilon against float noise)."""
    diff = system - reference
    return {"system": system, "reference": reference, "diff": diff, "tol": tol, "ok": abs(diff) <= tol + 1e-9}


def allocate(counts: dict[str, int], n: int) -> dict[str, int]:
    """Largest-remainder proportional allocation of n items over strata (ties: stratum name)."""
    total = sum(counts.values())
    if total == 0 or n <= 0:
        return {k: 0 for k in counts}
    n = min(n, total)
    raw = {k: n * v / total for k, v in counts.items()}
    out = {k: int(raw[k]) for k in counts}
    left = n - sum(out.values())
    for k in sorted(counts, key=lambda k: (-(raw[k] - out[k]), k))[:left]:
        out[k] += 1
    return {k: min(v, counts[k]) for k, v in out.items()}


def pick_sample(questions, n: int = ANSWER_N, seed: int = SAMPLE_SEED) -> list:
    """Deterministic sample stratified by qtype (proportional); returned in the original question order."""
    by: dict[str, list] = {}
    for q in questions:
        by.setdefault(q.qtype, []).append(q)
    alloc = allocate({k: len(v) for k, v in by.items()}, n)
    rnd = random.Random(seed)
    chosen: set[str] = set()
    for qt in sorted(by):
        ids = sorted(q.id for q in by[qt])
        chosen |= set(rnd.sample(ids, alloc[qt]))
    return [q for q in questions if q.id in chosen]


def load_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def append_jsonl(p: Path, rec: dict) -> None:
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_pilot_tok2500(run_dir: Path) -> dict[str, dict]:
    """question_id -> pilot row of variant tok2500 / scope A (allrec, rec, tok, retrieved_chunk_ids)."""
    return {r["question_id"]: r for r in load_jsonl(run_dir / "results.jsonl")
            if r["variant"] == PILOT_VARIANT and r["scope"] == PILOT_SCOPE}


def retrieval_row(mode: str, q, res) -> dict:
    """Metrics of one retrieval result (service RetrievalResult or anything with .chunks / .candidates)."""
    from ragrules.eval.retrieval import all_recall_at_k, evidence_ranks, recall_at_k, reciprocal_rank
    sel = list(res.chunks)
    ranks = evidence_ranks(sel, q.evidence)
    n = len(sel)
    r10 = evidence_ranks(list(res.candidates)[:10], q.evidence)
    return {"part": "retrieval", "mode": mode, "question_id": q.id, "qtype": q.qtype, "language": q.language,
            "retrieved_chunk_ids": [c.id for c in sel], "evidence_ranks_ctx": ranks, "evidence_ranks_top10": r10,
            "rec": recall_at_k(ranks, n), "allrec": all_recall_at_k(ranks, n), "r5": recall_at_k(r10, 5),
            "mrr": reciprocal_rank(r10), "tok": float(sum(c.tokens for c in sel)), "n": float(n), "lang": res.lang}


def summarize_retrieval(rows: list[dict], pilot: dict[str, dict], pilot_ref: dict | None, tol: float = TOL) -> dict:
    """rows = retrieval_row dicts of both modes. pilot = tok2500 rows of the pilot run (by question id);
    pilot_ref = pilot_reference.json (recomputed r5 per question) or None."""
    from ragrules.eval.retrieval import bootstrap_ci, paired_diff_ci
    by_mode: dict[str, dict[str, dict]] = {}
    for r in rows:
        by_mode.setdefault(r["mode"], {})[r["question_id"]] = r
    out: dict = {"modes": {}, "n": {m: len(v) for m, v in by_mode.items()}}
    for m, d in by_mode.items():
        ids = sorted(d)
        out["modes"][m] = {k: bootstrap_ci([d[i][k] for i in ids], N_BOOT, BOOT_SEED) for k in ("allrec", "rec", "r5", "mrr")}
        out["modes"][m]["tok"] = mean(d[i]["tok"] for i in ids)
    pids = [i for i in sorted(by_mode.get("hybrid", {})) if i in pilot]
    if pids:
        h = by_mode["hybrid"]
        ref = {"allrec": mean(pilot[i]["allrec"] for i in pids), "rec": mean(pilot[i]["rec"] for i in pids)}
        if pilot_ref and all(i in pilot_ref["per_question"] for i in pids):
            ref["r5"] = mean(pilot_ref["per_question"][i]["r5"] for i in pids)
        out["pilot_ref"] = ref
        out["criteria"] = {k: criterion(mean(h[i][k] for i in pids), ref[k], tol) for k in ("allrec", "r5") if k in ref}
        out["criteria"]["rec_info"] = criterion(mean(h[i]["rec"] for i in pids), ref["rec"], tol)
        out["pilot_paired"] = {k: paired_diff_ci([h[i][k] for i in pids], [pilot[i][k] for i in pids], N_BOOT, BOOT_SEED)
                               for k in ("allrec", "rec")}
        same = sum(1 for i in pids if h[i]["retrieved_chunk_ids"] == pilot[i]["retrieved_chunk_ids"])
        out["same_context_as_pilot"] = (same, len(pids))
        out["n_pilot_compared"] = len(pids)
    if "dense" in by_mode and "hybrid" in by_mode:
        ids = sorted(set(by_mode["dense"]) & set(by_mode["hybrid"]))
        out["dense_vs_hybrid"] = {k: paired_diff_ci([by_mode["dense"][i][k] for i in ids],
                                                    [by_mode["hybrid"][i][k] for i in ids], N_BOOT, BOOT_SEED)
                                  for k in ("allrec", "rec", "r5", "mrr")}
        out["dense_vs_hybrid_n"] = len(ids)
    return out


def correct_flags(rows: list[dict]) -> dict[str, float]:
    """question_id -> 1.0 / 0.0 for judged answers (verdict correct or not); unjudged are left out."""
    return {r["question_id"]: float(r["judge"]["verdict"] == "correct") for r in rows
            if (r.get("judge") or {}).get("verdict")}


def compare_answers(system: dict[str, float], pilot_same: dict[str, float], pilot_all: dict[str, float]) -> dict:
    """system / pilot_same / pilot_all: question_id -> correct flag. pilot_same is restricted to the system's questions
    inside; pilot_all = all 76. Criterion: system correct share lies inside the pilot 95% CI over all 76 questions."""
    from ragrules.eval.retrieval import bootstrap_ci, paired_diff_ci
    ids = sorted(set(system) & set(pilot_same))
    out = {"n_system": len(system), "system": bootstrap_ci(list(system.values()), N_BOOT, BOOT_SEED),
           "pilot_all": bootstrap_ci(list(pilot_all.values()), N_BOOT, BOOT_SEED), "n_pilot_all": len(pilot_all),
           "n_pairs": len(ids)}
    if ids:
        out["pilot_same"] = bootstrap_ci([pilot_same[i] for i in ids], N_BOOT, BOOT_SEED)
        out["paired"] = paired_diff_ci([system[i] for i in ids], [pilot_same[i] for i in ids], N_BOOT, BOOT_SEED)
    lo, hi = out["pilot_all"][1], out["pilot_all"][2]
    out["inside_pilot_ci"] = bool(system) and lo <= out["system"][0] <= hi
    return out


# ------------------------------------------------------------------------------------------------ questions / pilot
def load_selected_cfg() -> dict:
    import yaml
    return yaml.safe_load((ROOT / PILOT_RUN / "config.yaml").read_text(encoding="utf-8"))["selected"]


def make_stand(sel):
    from ragrules.retrieve.stand import Stand
    return Stand(sel, "cpu", 16, None, None, ROOT)


def scope_a(stand, q) -> list[str]:
    return stand.scope(q, PILOT_SCOPE)


def compute_pilot_reference(sel, out: Path, device: str) -> dict:
    """Pilot code path (Stand + disk caches) for the same 67 questions: per question r5, allrec, rec in tok2500."""
    path = out / "pilot_reference.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    import run_p8 as p8
    from ragrules.retrieve.budget import select_by_tokens
    from ragrules.retrieve.stand import Stand
    stand = Stand(sel, device, 16, None, None, ROOT)
    spec = p8.sp(sel, reranker=sel["reranker"], docs_key="all")
    stand.prepare(spec)
    stand.release_embedder()
    per = {}
    for q in stand.questions:
        ret, _ = stand.ranked_chunks(spec, q, PILOT_SCOPE)
        rm = p8.rank_metrics(ret, q)
        s, t = select_by_tokens(ret, BUDGET)
        sm = p8.sel_metrics(s, t, q)
        per[q.id] = {"r5": rm["r5"], "allrec": sm["allrec"], "rec": sm["rec"], "ids": sm["ids"]}
    stand.close()
    ref = {"per_question": per, "allrec": mean(v["allrec"] for v in per.values()),
           "r5": mean(v["r5"] for v in per.values()), "rec": mean(v["rec"] for v in per.values()),
           "note": "recomputed with ragrules.retrieve.stand (pilot code, hybrid + bge-reranker-v2-m3, structural)"}
    out.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ref, ensure_ascii=False), encoding="utf-8")
    return ref


# ------------------------------------------------------------------------------------------------ DB / index
def regression_url() -> str:
    from sqlalchemy.engine import make_url
    from rulesapp.config import get_settings
    return make_url(get_settings().DATABASE_URL).set(database=REG_DB).render_as_string(hide_password=False)


def ensure_database(url: str) -> None:
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    u = make_url(url)
    admin = create_engine(u.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        if not c.execute(text("SELECT 1 FROM pg_database WHERE datname=:n"), {"n": u.database}).scalar():
            c.execute(text(f'CREATE DATABASE "{u.database}"'))
    admin.dispose()


def open_regression_session():
    """Own database + schema + seed (idempotent). Returns (sessionmaker, engine)."""
    from sqlalchemy.orm import sessionmaker
    import rulesapp.models  # noqa: F401  (registers tables)
    from rulesapp.db import Base, get_engine
    from rulesapp.seed import seed
    url = regression_url()
    ensure_database(url)
    eng = get_engine(url)
    Base.metadata.create_all(eng)
    factory = sessionmaker(bind=eng, expire_on_commit=False)
    with factory() as s:
        seed(s)
    return factory, eng


def patch_local_pdfs() -> None:
    """Seed documents (carcassonne, wingspan) have source_url `local:data/seed_pdfs/...` and no file in DATA_DIR/pdfs:
    resolve them via the registry `local_path` instead of copying anything."""
    from rulesapp.ingest import pipeline
    orig = pipeline.pdf_path
    reg = {}
    for r in load_jsonl(ROOT / "data" / "registry.jsonl"):
        reg[r["id"]] = r.get("local_path")

    def pdf_path(doc_id: str) -> Path:
        p = orig(doc_id)
        if p.exists():
            return p
        lp = reg.get(doc_id)
        return ROOT / lp if lp and (ROOT / lp).exists() else p
    pipeline.pdf_path = pdf_path


def prepare_documents(factory, doc_ids: list[str]) -> dict:
    """ingest_document (parse + chunk, structural) + index_document into the regression collection. Idempotent."""
    from rulesapp.ingest import indexer, pipeline
    from rulesapp.models import DocStatus, Document
    patch_local_pdfs()
    stats = {"docs": len(doc_ids), "parsed": 0, "skipped": 0, "encoded": 0}
    for i, d in enumerate(doc_ids, 1):
        t0 = time.time()
        with factory() as s:
            res = pipeline.ingest_document(s, d, METHOD)
            if res["status"] == "unsupported_scan":
                raise RuntimeError(f"{d}: scan, cannot be part of the regression")
            ix = indexer.index_document(s, d, METHOD, collection=COLLECTION)
            s.get(Document, d).status = DocStatus.ready
            s.commit()
        stats["skipped" if res["skipped"] else "parsed"] += 1
        stats["encoded"] += ix["encoded"]
        print(f"  [{i}/{len(doc_ids)}] {d}: chunks={res['chunks']} skipped={res['skipped']} "
              f"encoded={ix['encoded']} {time.time() - t0:.1f}s", flush=True)
    return stats


def chunk_fidelity(factory, stand, doc_ids: list[str]) -> dict:
    """DB chunks (service ingest, live parse) vs pilot chunks (stored blocks): same ids / same text."""
    from sqlalchemy import select
    from rulesapp.models import Chunk
    cor = stand.corpus(METHOD)
    pilot = {c.id: c.text for c in cor.chunks if c.document_id in doc_ids}
    with factory() as s:
        db = {i: t for i, t in s.execute(select(Chunk.id, Chunk.text).where(Chunk.document_id.in_(doc_ids),
                                                                              Chunk.method == METHOD))}
    both = set(pilot) & set(db)
    return {"pilot_chunks": len(pilot), "db_chunks": len(db), "same_ids": len(both),
            "same_text": sum(1 for i in both if pilot[i] == db[i])}


def install_global_bm25(factory, doc_ids: list[str]) -> int:
    """The pilot BM25 is ONE index over all indexed documents (scope = mask); the service builds one per game.
    To make the IDF equal, the service function is replaced by an index over all `doc_ids`, in the pilot corpus order
    (documents sorted, chunks by position)."""
    from sqlalchemy import select
    from ragrules.retrieve.bm25 import BM25Index
    from rulesapp.models import Chunk
    from rulesapp.qa import retrieval as rv
    with factory() as s:
        rows = list(s.execute(select(Chunk.id, Chunk.document_id, Chunk.text).where(
            Chunk.document_id.in_(doc_ids), Chunk.method == METHOD)))
    rows.sort(key=lambda r: (r[1], int(r[0].rsplit(":", 1)[1])))
    bm = BM25Index([r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows])
    rv._bm25_for = lambda session, game_id, method: bm
    return len(rows)


# ------------------------------------------------------------------------------------------------ part 1
def run_retrieval(a, out: Path, sel, stand) -> dict:
    from rulesapp.models import Game
    from rulesapp.qa import retrieval as rv
    from rulesapp.seed import slugify
    qs = stand.questions[:a.limit_questions] if a.limit_questions else stand.questions
    docs = sorted({d for q in qs for d in scope_a(stand, q)}) if a.limit_questions else list(stand.docs)
    print(f"Part 1: {len(qs)} questions, {len(docs)} documents (pilot set {len(stand.docs)})", flush=True)
    pilot_ref = compute_pilot_reference(sel, out, a.device)
    factory, _ = open_regression_session()
    prep = prepare_documents(factory, docs)
    fid = chunk_fidelity(factory, stand, docs)
    nb = install_global_bm25(factory, docs)
    print(f"  chunk fidelity vs pilot: {fid}; BM25 over {nb} chunks", flush=True)
    state = out / "retrieval_state.jsonl"
    done = {(r["mode"], r["question_id"]) for r in load_jsonl(state)}
    t0 = time.time()
    with factory() as s:
        gids = {g.slug: g.id for g in s.query(Game)}
        for mode in ("hybrid", "dense"):
            for q in qs:
                if (mode, q.id) in done:
                    continue
                res = rv.retrieve(s, gids[slugify(q.game)], [], q.text, mode=mode, budget_tokens=BUDGET,
                                  method=METHOD, collection=COLLECTION, scope=scope_a(stand, q))
                append_jsonl(state, retrieval_row(mode, q, res))
            print(f"  {mode} done, {time.time() - t0:.0f}s", flush=True)
    return {"prepare": prep, "fidelity": fid, "bm25_chunks": nb, "n_documents": len(docs)}


# ------------------------------------------------------------------------------------------------ part 2
class NoFallback:
    """Experiment-mode view of a router for generation.answer: it passes allow_fallback=True, which is switched off
    here (pilot behaviour: only the requested model; 429/503 are retried on the same model)."""
    def __init__(self, router):
        self._r = router

    def model_for(self, role):
        return self._r.model_for(role)

    def complete(self, *args, **kw):
        kw["allow_fallback"] = False
        return self._r.complete(*args, **kw)


def make_routers(cache_dir: Path | None = None):
    from ragrules.llm.router import Router
    cd = cache_dir or ROOT / "cache"
    kw = dict(cache_dir=cd, ledger_path=cd / "ledger.jsonl", mode="experiment")
    return Router(limits_path=SYSTEM_LIMITS, **kw), Router(**kw)


def chunk_dict(c) -> dict:
    return {"chunk_id": c.id, "document_id": c.document_id, "page": (c.pages or [1])[0],
            "section_path": [x for x in (c.section_path or "").split(" > ") if x], "text": c.text}


def run_generation(questions, retrieve_fn, gen_router, out: Path, limit: int | None = None) -> str | None:
    """Returns None when finished, else the reason for a clean stop."""
    from rulesapp.qa import generation
    from ragrules.llm.router import BudgetExceeded, DailyLimitExceeded, RequestTooLarge, _Exhausted
    path = out / "answers_full.jsonl"
    done = {r["question_id"] for r in load_jsonl(path)}
    todo = [q for q in questions if q.id not in done]
    if limit is not None:
        todo = todo[:limit]
    router = NoFallback(gen_router)
    for i, q in enumerate(todo, 1):
        res = retrieve_fn(q)
        try:
            ar = generation.answer(router, q.text, res.chunks, res.lang)
        except (BudgetExceeded, DailyLimitExceeded, _Exhausted) as e:
            return f"{type(e).__name__}: {e}"
        except RequestTooLarge as e:
            print(f"[skip] {q.id}: {e}")
            continue
        used = [c for c in res.chunks if c.id in set(ar.used_chunk_ids)]
        append_jsonl(path, {
            "question_id": q.id, "answer": ar.answer, "refusal": ar.refusal, "lang": ar.lang,
            "citations": [{"doc": c.document_id, "page": c.page, "quote": c.quote, "verified": c.verified,
                           "page_match": c.page_match} for c in ar.citations],
            "model": ar.model, "provider": ar.provider, "fallback_used": ar.fallback_used,
            "latency_s": round(ar.latency_s, 3), "tokens": ar.tokens, "parse_failed": ar.parse_failed,
            "retried": ar.retried, "retrieved_chunk_ids": ar.used_chunk_ids,
            "context_tokens": int(sum(c.tokens for c in used)), "context": [chunk_dict(c) for c in used],
            "created_at": dt.datetime.now(dt.timezone.utc).isoformat()})
        print(f"[gen {i}/{len(todo)}] {q.id} refusal={ar.refusal} {ar.model}", flush=True)
    return None


def candidate_text(a: dict) -> str:
    """What the judge sees: the answer, the refusal marker (as in the pilot) and the citations."""
    from ragrules.eval.citation_parse import REFUSAL_MARKER
    t = a["answer"].strip()
    if a.get("refusal"):
        t += "\n" + REFUSAL_MARKER
    cits = [f"[{c['doc']}, p.{c['page']}] \"{c['quote']}\"" for c in a.get("citations") or []]
    return t + ("\n\nCitations:\n" + "\n".join(cits) if cits else "")


def run_judging(questions, judge_router, out: Path, limit: int | None = None) -> str | None:
    from ragrules.eval.judge import build_judge_prompt, check_families, judge_answer, resolve_judge_name
    from ragrules.generate import format_context
    from ragrules.llm.router import BudgetExceeded, DailyLimitExceeded, _Exhausted
    cj = resolve_judge_name(JUDGE_NAME)
    answers = {r["question_id"]: r for r in load_jsonl(out / "answers_full.jsonl")}
    jpath = out / "judgments.jsonl"
    judged = {r["question_id"] for r in load_jsonl(jpath)}
    todo = [q for q in questions if q.id in answers and q.id not in judged]
    if limit is not None:
        todo = todo[:limit]
    for i, q in enumerate(todo, 1):
        a = answers[q.id]
        check_families(a["model"], cj)
        ctx_text = "\n\n".join(format_context(k + 1, c) for k, c in enumerate(a["context"]))
        unans = q.qtype == "unanswerable"
        msgs = build_judge_prompt(q.text, q.reference_answer, candidate_text(a), [e.quote for e in q.evidence],
                                  unanswerable=unans, contexts_text=ctx_text, max_completion_tokens=900)
        try:
            j = judge_answer(judge_router, cj, msgs, unans, "none", 900)
        except (BudgetExceeded, DailyLimitExceeded, _Exhausted) as e:
            return f"{type(e).__name__}: {e}"
        append_jsonl(jpath, {"question_id": q.id, "judge": j, "judge_model": j.get("judge_model"),
                             "judge_provider": j.get("judge_provider"),
                             "created_at": dt.datetime.now(dt.timezone.utc).isoformat()})
        print(f"[judge {i}/{len(todo)}] {q.id} -> {j['verdict']}", flush=True)
    return None


def answer_rows(questions, out: Path) -> list[dict]:
    answers = {r["question_id"]: r for r in load_jsonl(out / "answers_full.jsonl")}
    jud = {r["question_id"]: r for r in load_jsonl(out / "judgments.jsonl")}
    rows = []
    for q in questions:
        a = answers.get(q.id)
        if a is None:
            continue
        ans = a["answer"]
        j = jud.get(q.id)
        ver = [c["verified"] for c in a["citations"] if c["verified"] is not None]
        rows.append({"part": "answers", "question_id": q.id, "qtype": q.qtype, "language": q.language,
                     "retrieved_chunk_ids": a["retrieved_chunk_ids"], "context_tokens": a["context_tokens"],
                     "answer": ans if len(ans) <= SHORT_ANSWER_CHARS else ans[:SHORT_ANSWER_CHARS] + " ...",
                     "refusal": a["refusal"], "citations_checked": len(ver), "citations_verified": sum(ver),
                     "parse_failed": a["parse_failed"], "fallback_used": a["fallback_used"], "model": a["model"],
                     "provider": a["provider"], "tokens": a["tokens"], "latency_s": a["latency_s"],
                     "judge": (j or {}).get("judge"), "judge_model": (j or {}).get("judge_model"),
                     "judge_provider": (j or {}).get("judge_provider")})
    return rows


def pilot_flags(gen: str, ids: set[str] | None = None) -> dict[str, float]:
    rows = load_jsonl(ROOT / P10_RUNS[gen] / "results_common.jsonl")
    f = correct_flags(rows)
    return {k: v for k, v in f.items() if ids is None or k in ids}


# ------------------------------------------------------------------------------------------------ report
def pct(x: float) -> str:
    return "n/a" if x != x else f"{100 * x:.1f}%"


def ci3(t) -> str:
    return f"{t[0]:.3f} [{t[1]:.3f}, {t[2]:.3f}]"


def dci(t) -> str:
    return f"{t[0]:+.3f} [{t[1]:+.3f}, {t[2]:+.3f}]"


def render_report(out: Path, cfg: dict, questions_sample, limited: bool) -> str:
    L = ["# S2.6 regression of the system against the pilot", "",
         f"Run `{out.name}`. Pilot reference: `{PILOT_RUN}` (variant `{PILOT_VARIANT}`, scope A, 67 questions with "
         f"evidence, bge-m3 + bge-reranker-v2-m3, structural chunking, 2500-token budget). "
         + ("**Limited smoke run, not a result.** " if limited else "") +
         f"Bootstrap 95% CI ({N_BOOT} resamples, seed {BOOT_SEED}).", ""]
    rrows = load_jsonl(out / "retrieval_state.jsonl")
    if rrows:
        pilot = load_pilot_tok2500(ROOT / PILOT_RUN)
        pref_p = out / "pilot_reference.json"
        pref = json.loads(pref_p.read_text(encoding="utf-8")) if pref_p.exists() else None
        s = summarize_retrieval(rrows, pilot, pref)
        L += ["## Part 1: retrieval through the service (no LLM)", "",
              f"Questions: {s['n']}. Documents: {cfg.get('retrieval', {}).get('n_documents', '?')}; "
              f"chunk fidelity DB vs pilot: {cfg.get('retrieval', {}).get('fidelity', 'n/a')}. "
              "`hybrid` = pilot configuration (BM25 over the same document set, RRF k=60, 30 candidates); `dense` = "
              "system configuration (DECISIONS 29).", "",
              "| mode | all-evidence in context | Recall in context | Recall@5 | MRR@10 | mean ctx tokens |",
              "|---|---|---|---|---|---|"]
        for m in ("hybrid", "dense"):
            if m in s["modes"]:
                d = s["modes"][m]
                L.append(f"| {m} | {ci3(d['allrec'])} | {ci3(d['rec'])} | {ci3(d['r5'])} | {ci3(d['mrr'])} | {d['tok']:.0f} |")
        if "criteria" in s:
            ref = s["pilot_ref"]
            L += ["", f"### Criterion (hybrid vs pilot, tolerance +-{TOL}), {s['n_pilot_compared']} questions", "",
                  "| metric | system hybrid | pilot | diff | within tolerance |", "|---|---|---|---|---|"]
            names = {"allrec": "all-evidence in context", "r5": "Recall@5 (recomputed by pilot code)",
                     "rec_info": "Recall in context (info, no criterion)"}
            for k, c in s["criteria"].items():
                L.append(f"| {names[k]} | {c['system']:.3f} | {c['reference']:.3f} | {c['diff']:+.3f} | "
                         f"{'yes' if c['ok'] else 'NO'}{' (info)' if k == 'rec_info' else ''} |")
            if "r5" not in s["criteria"]:
                L.append("| Recall@5 | - | - | - | not computed (no pilot_reference.json) |")
            same, tot = s["same_context_as_pilot"]
            L += ["", f"Identical selected context to the pilot (same chunk ids in the same order): {same}/{tot} questions. "
                  f"Paired difference system hybrid minus pilot run: all-evidence {dci(s['pilot_paired']['allrec'])}, "
                  f"Recall in context {dci(s['pilot_paired']['rec'])}.", ""]
            ok = all(c["ok"] for k, c in s["criteria"].items() if k != "rec_info") and "r5" in s["criteria"]
            L += [f"**Part 1 verdict: {'PASS' if ok else 'FAIL'}**" + (" (smoke, partial)" if limited else ""), ""]
        if "dense_vs_hybrid" in s:
            L += [f"### dense minus hybrid (paired, n={s['dense_vs_hybrid_n']}; reported, no criterion)", "",
                  "| metric | diff [95% CI] |", "|---|---|"]
            for k, t in s["dense_vs_hybrid"].items():
                L.append(f"| {k} | {dci(t)} |")
            L.append("")
    arows = answer_rows(questions_sample, out) if questions_sample else []
    if arows:
        sysf = correct_flags(arows)
        L += ["## Part 2: answers (`generation.answer`, router mode `experiment`, no fallback; "
              f"judge {JUDGE_NAME} on Cerebras)", "",
              f"Sample: {len(questions_sample)} questions of the 76 P10 questions, deterministic, stratified by qtype "
              f"(seed {SAMPLE_SEED}; the 20 answers that Opus graded in the pilot were not saved, so they cannot be "
              f"reused). Answered {len(arows)}, judged {len(sysf)}. Models: "
              f"{', '.join(sorted({r['model'] for r in arows}))}; fallback used: {sum(r['fallback_used'] for r in arows)}; "
              f"parse failures: {sum(r['parse_failed'] for r in arows)}.", "",
              "| qtype | n | judged | correct |", "|---|---|---|---|"]
        for qt in sorted({r["qtype"] for r in arows}):
            g = [r for r in arows if r["qtype"] == qt]
            f = correct_flags(g)
            L.append(f"| {qt} | {len(g)} | {len(f)} | {pct(mean(f.values()))} |")
        gen = arows[0]["model"]
        if gen in P10_RUNS and sysf:
            c = compare_answers(sysf, pilot_flags(gen, set(sysf)), pilot_flags(gen))
            L += ["", f"### Against the pilot generator `{gen}` (P10, same judge {JUDGE_NAME})", "",
                  "| | correct (95% CI) | n |", "|---|---|---|",
                  f"| system | {ci3(c['system'])} | {c['n_system']} |",
                  f"| pilot, the same questions | {ci3(c['pilot_same']) if 'pilot_same' in c else 'n/a'} | {c['n_pairs']} |",
                  f"| pilot, all 76 | {ci3(c['pilot_all'])} | {c['n_pilot_all']} |", ""]
            if "paired" in c:
                L.append(f"Paired difference system minus pilot on the same questions: {dci(c['paired'])}.")
            L += [f"**Part 2 verdict: {'PASS' if c['inside_pilot_ci'] else 'FAIL'}** (system point estimate "
                  f"{'inside' if c['inside_pilot_ci'] else 'outside'} the pilot 95% CI over 76 questions; differences "
                  "in prompt, retrieval budget and the JSON answer format are part of what is being tested).", ""]
            for g2 in P10_RUNS:
                if g2 != gen:
                    f2 = pilot_flags(g2)
                    L.append(f"Info: pilot `{g2}` on all 76: {ci3(__import__('ragrules.eval.retrieval', fromlist=['x']).bootstrap_ci(list(f2.values()), N_BOOT, BOOT_SEED))}.")
            L.append("")
    if not rrows and not arows:
        L.append("No results yet.")
    return "\n".join(L) + "\n"


def write_outputs(out: Path, cfg: dict, sample, limited: bool) -> None:
    rows = load_jsonl(out / "retrieval_state.jsonl") + (answer_rows(sample, out) if sample else [])
    with (out / "results.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    text = render_report(out, cfg, sample, limited)
    (out / "summary.md").write_text(text, encoding="utf-8")
    if not limited:
        rp = ROOT / "reports" / "system" / "s2_regression.md"
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(text, encoding="utf-8")


# ------------------------------------------------------------------------------------------------ main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--part", choices=["retrieval", "answers", "report"], required=True)
    ap.add_argument("--stage", choices=["generate", "judge", "all"], default="all", help="part answers only")
    ap.add_argument("--out", default=f"runs/{dt.date.today().isoformat()}_s2_regression")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--limit-questions", type=int, default=None, help="smoke: first N questions (part 1) / items (part 2)")
    ap.add_argument("--dry-run", action="store_true", help="plan only: no GPU, no DB, no LLM")
    a = ap.parse_args(argv)
    out = ROOT / a.out if not Path(a.out).is_absolute() else Path(a.out)
    limited = a.limit_questions is not None

    sel = load_selected_cfg()
    stand = make_stand(sel)
    from ragrules.retrieve.stand import load_questions
    p10_qs = load_questions([ROOT / p for p in sel["questions"]])          # 76 (with unanswerable)
    sample = pick_sample(p10_qs)

    if a.dry_run:
        print(f"Part 1: {len(stand.questions)} answerable questions, {len(stand.docs)} documents, modes hybrid + dense; "
              f"DB {REG_DB}, collection {COLLECTION}; no LLM calls.")
        print(f"Part 2: {len(sample)} questions {dict(Counter(q.qtype for q in sample))}: {[q.id for q in sample]}")
        print(f"  {len(sample)} generation calls (role chat, no fallback) + {len(sample)} judge calls ({JUDGE_NAME}, "
              f"Cerebras, 900 max completion); request cap 6000 tokens; estimated judge cost <= $0.09 (assumed price, "
              "trial credit); generation on the free Gemini tier.")
        return 0

    out.mkdir(parents=True, exist_ok=True)
    from ragrules.runmeta import write_config
    cfg = {"stage": "S2.6 regression", "pilot_run": PILOT_RUN, "pilot_variant": PILOT_VARIANT, "tolerance": TOL,
           "budget_tokens": BUDGET, "regression_db": REG_DB, "qdrant_collection": COLLECTION, "method": METHOD,
           "answer_sample": {"n": len(sample), "seed": SAMPLE_SEED, "ids": [q.id for q in sample]},
           "generator_router": {"limits": str(SYSTEM_LIMITS.relative_to(ROOT)), "mode": "experiment", "fallback": False},
           "judge": {"model": JUDGE_NAME, "provider": "cerebras", "reasoning_effort": "none", "max_completion": 900},
           "selected": sel, "device": a.device, "limit_questions": a.limit_questions}
    if a.part == "retrieval":
        info = run_retrieval(a, out, sel, stand)
        cfg["retrieval"] = info
    elif a.part == "answers":
        qs = sample[:a.limit_questions] if limited else sample
        write_config(out, cfg, seed=SAMPLE_SEED, extra_packages=["qdrant-client", "sentence-transformers", "torch"])
        gen_router, judge_router = make_routers()
        stop = None
        if a.stage in ("generate", "all"):
            stop = run_generation(qs, answers_retrieve_fn(stand, sel, qs, out, a), gen_router, out)
        if stop is None and a.stage in ("judge", "all"):
            stop = run_judging(qs, judge_router, out)
        write_outputs(out, cfg, sample, limited)
        if stop:
            print(f"Stopped: {stop}. Progress is saved; rerun the same command to continue.")
            return 3
        return 0
    write_config(out, cfg, seed=SAMPLE_SEED, extra_packages=["qdrant-client", "sentence-transformers", "torch"])
    write_outputs(out, cfg, sample, limited)
    print(f"written: {out / 'summary.md'}")
    return 0


def answers_retrieve_fn(stand, sel, qs, out: Path, a):
    """Service retrieval (dense = system configuration, 2500, scope A) for the answer sample."""
    from rulesapp.models import Game
    from rulesapp.qa import retrieval as rv
    from rulesapp.seed import slugify
    docs = sorted({d for q in qs for d in scope_a(stand, q)})
    factory, _ = open_regression_session()
    prepare_documents(factory, docs)
    s = factory()
    gids = {g.slug: g.id for g in s.query(Game)}

    def fn(q):
        return rv.retrieve(s, gids[slugify(q.game)], [], q.text, mode="dense", budget_tokens=BUDGET, method=METHOD,
                           collection=COLLECTION, scope=scope_a(stand, q))
    return fn


if __name__ == "__main__":
    sys.exit(main())
