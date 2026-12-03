"""Retrieval coverage of the app (NO LLM calls): does each key-fact quote reach the model context?

For every question of annotations/questions/quality_demo.jsonl the context is selected by the SAME function as the app
(qa.service.select_context; the LLM term bridge is skipped -> `term_bridge_skipped`), then trimmed exactly as the
request builder does (generation.build_messages, answer cap 1600 tokens). Each key-fact quote is a hit if some chunk of
its document holds >= 80% of the quote words (ragrules.eval.evidence_check.quote_coverage). Misses get a reason.

  python scripts/system_retrieval_coverage.py [--limit N] [--no-scope] [--planner [--max-calls 50]] [--out runs/<date>_retrieval_coverage]
Needs the library DB, Qdrant and the GPU embedder/reranker; no keys, no LLM. With --planner (default off) the LLM
query planner (qa/planner.py, one service call per question, 0 for cached ones) plans type / queries / documents;
those are the ONLY LLM calls (counted; the run stops at --max-calls real calls; a failed plan = old path, recorded). Out: config.yaml, results.jsonl, summary.md."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "app" / "backend"))
if "--planner" not in sys.argv:          # --planner makes the only LLM calls (real router, system mode, cached)
    os.environ["RULESAPP_LLM"] = "fake"
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

QUESTIONS = ROOT / "annotations" / "questions" / "quality_demo.jsonl"
THRESH = 0.8
DETAIL = ("pandemic", "dominion", "ark-nova")


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


class NoLLM:
    """No LLM calls; only the static model/cap lookups of the real system limits (the context depends on the cap)."""

    def __init__(self):
        from ragrules.llm.router import Router
        from rulesapp.deps import LIMITS_SYSTEM
        self._r = Router(LIMITS_SYSTEM, "cache", "cache/ledger.jsonl", mode="system")

    def model_for(self, role):
        return self._r.model_for(role)

    def request_cap(self, model):
        return self._r.request_cap(model)

    def __getattr__(self, name):
        raise RuntimeError("LLM must not be called in the coverage script")


def mode_of(sel) -> str:
    return "term" if sel.is_term else ("general" if sel.is_general else ("seq" if sel.is_seq else "plain"))


def analyse_fact(db, fact, sel, shown_ids, scope, rerank, question, method="structural") -> dict:
    from sqlalchemy import select
    from ragrules.eval.evidence_check import quote_coverage
    from rulesapp import models as m
    from rulesapp.qa import sections
    quote, doc = fact["quote"], fact["document_id"]
    chunks = sel.res.chunks
    best = None
    for pos, c in enumerate(chunks):
        if c.document_id == doc:
            cov = quote_coverage(quote, c.text)
            if cov >= THRESH - 1e-9 and (best is None or cov > best[1]):
                best = (pos, cov, c)
    r = {"fact": fact.get("fact"), "document_id": doc, "page": fact.get("page"), "quote": quote,
         "in_retrieved": best is not None, "in_model_context": bool(best and best[2].id in shown_ids)}
    if best:
        pos, cov, c = best
        r.update(chunk_id=c.id, position=pos, coverage=round(cov, 3), chunk_tokens=c.tokens,
                 section_path=c.section_path, pages=c.pages)
        if not r["in_model_context"]:
            r["reason"] = "trimmed_by_request_cap"
        return r
    # miss: find the chunk(s) in the DB that hold the quote
    if doc not in scope:
        r["reason"] = "document_not_in_scope"
        return r
    rows = [(quote_coverage(quote, c.text), c) for c in db.scalars(
        select(m.Chunk).where(m.Chunk.document_id == doc, m.Chunk.method == method))]
    rows.sort(key=lambda x: -x[0])
    if not rows or rows[0][0] < THRESH - 1e-9:
        r["reason"] = "no_single_chunk_holds_quote"
        r["best_chunk_coverage"] = round(rows[0][0], 3) if rows else None
        if rows:
            r["best_chunk_id"], r["best_chunk_section"] = rows[0][1].id, rows[0][1].section_path
        return r
    cov, ch = rows[0]
    cands = sel.res.candidates
    cand_pos = next((i for i, c in enumerate(cands) if c.id == ch.id), None)
    sc = rerank(question, [ch.text])[0]
    higher = sum(1 for c in cands if (c.rerank_score or 0) > sc)
    sel_keys = {(c.document_id, sections.section_key(c.section_path)) for c in chunks}
    r.update(db_chunk_id=ch.id, db_section_path=ch.section_path, db_pages=list(ch.pages), db_tokens=ch.tokens,
             rerank_score=round(float(sc), 3), rerank_rank_among_candidates=higher + 1, n_candidates=len(cands),
             in_dense_top30=cand_pos is not None,
             section_matches_selected=(doc, sections.section_key(ch.section_path)) in sel_keys)
    if cand_pos is None:
        r["reason"] = "not_in_dense_top30"
    elif sel.is_seq and r["section_matches_selected"]:
        r["reason"] = "section_expansion_missed"
    elif sel.is_seq:
        r["reason"] = "candidate_not_selected_wrong_section"
    else:
        r["reason"] = "candidate_not_selected_budget"
    return r


class Counting:
    """Router wrapper: counts real (non-cache) calls and refuses more than `limit`."""
    def __init__(self, router, limit):
        self.router, self.limit, self.calls, self.cached = router, limit, 0, 0

    def model_for(self, role):
        return self.router.model_for(role)

    def complete(self, *a, **k):
        if self.calls >= self.limit:
            raise RuntimeError(f"planner call limit {self.limit} reached")
        r = self.router.complete(*a, **k)
        if getattr(r, "cached", False):
            self.cached += 1
        else:
            self.calls += 1
        return r


def run_question(db, gid, game, q, use_scope, embed, rerank, router=None) -> dict:
    from sqlalchemy import select
    from ragrules.corpus.inspect import detect_language
    from ragrules.llm.router import estimate_tokens
    from rulesapp import models as m
    from rulesapp import schemas_api as S
    from rulesapp.qa import generation, ordering, service
    req_docs = []
    if use_scope:
        in_game = set(db.scalars(select(m.GameDocument.document_id).where(m.GameDocument.game_id == gid)))
        req_docs = [d for d in q.get("scope", []) if d in in_game]
    text = q["text"]
    lang = detect_language(text)
    plan, plan_info = None, None
    if router is not None:
        from rulesapp.qa import planner
        langs, docs = planner.game_context(db, game)
        got = planner.plan(router, text, [], game.title, langs, docs)
        plan_info = got.to_dict()
        plan = got if isinstance(got, planner.Plan) else None
    nollm = NoLLM()
    from rulesapp import budget
    cap = budget.model_cap(nollm)
    sel = service.select_context(db, nollm, game, text, plan.standalone_question if plan else text, req_docs, lang,
                                 embed=embed, rerank=rerank, bridge=False, route_embed=embed, plan=plan)
    chunks = sel.res.chunks
    settings = S.AskRequest(question=text).settings.model_dump()
    if chunks:
        msgs, used = generation.build_messages(text, chunks, lang, settings,
                                               mode="term" if sel.is_term else ("general" if sel.is_general else None),
                                               known_terms=sel.memory, doc_rank=ordering.document_ranks(db, gid),
                                               sequence=sel.is_seq_q, cap=cap)
        prompt_est = estimate_tokens(msgs)
    else:
        used, prompt_est = [], 0
    shown = {c.id for c in used}
    facts = [analyse_fact(db, f, sel, shown, sel.res.scope, rerank, text) for f in q.get("key_facts") or []]
    return {"id": q["id"], "game": q["game"], "language": q.get("language"), "question": text,
            "answer_type": q.get("answer_type"), "qtype": q.get("qtype"), "mode": mode_of(sel),
            "term_bridge_skipped": sel.term_bridge_skipped, "planner": plan_info, "selected_documents": req_docs, "scope": sel.res.scope,
            "n_chunks_retrieved": len(chunks), "n_chunks_model": len(used),
            "tokens_before_trim": sum(c.tokens for c in chunks), "tokens_after_trim": sum(c.tokens for c in used),
            "prompt_tokens_est": prompt_est, "model_chunk_ids": [c.id for c in used],
            "retrieved_chunk_ids": [c.id for c in chunks],
            "auto_documents": [i for i, _ in sel.auto_documents],
            "cand_scores": {c.id: round(c.rerank_score, 3) for c in sel.res.candidates if c.rerank_score is not None},
            "chunk_docs": {c.id: c.document_id for c in sel.res.candidates + chunks},
            "chunk_tokens": {c.id: c.tokens for c in chunks},
            "facts": facts, "n_facts": len(facts), "n_in_retrieved": sum(f["in_retrieved"] for f in facts),
            "n_in_model": sum(f["in_model_context"] for f in facts)}


def reasons(r: dict) -> str:
    c: dict[str, int] = {}
    for f in r["facts"]:
        if not f["in_model_context"]:
            c[f["reason"]] = c.get(f["reason"], 0) + 1
    return ", ".join(f"{k} x{v}" for k, v in c.items()) or "-"


MISS_KEYS = ("db_chunk_id", "db_section_path", "db_pages", "db_tokens", "rerank_score", "rerank_rank_among_candidates",
             "n_candidates", "in_dense_top30", "section_matches_selected", "best_chunk_coverage", "best_chunk_id",
             "best_chunk_section")


def detail_block(r: dict) -> list[str]:
    skip = ", bridge skipped" if r["term_bridge_skipped"] else ""
    L = [f"### {r['id']} [{r['game']}, mode={r['mode']}{skip}] {r['question']}",
         f"selected docs: {r['selected_documents'] or '(default scope)'}; chunks {r['n_chunks_retrieved']}->"
         f"{r['n_chunks_model']}; tokens {r['tokens_before_trim']}->{r['tokens_after_trim']}", ""]
    for f in r["facts"]:
        st = "IN MODEL" if f["in_model_context"] else ("TRIMMED" if f["in_retrieved"] else "MISSED")
        L.append(f"- **{st}** {f.get('fact') or ''} (doc {f['document_id']} p.{f['page']}) quote: \"{f['quote'][:110]}\"")
        if f["in_retrieved"]:
            tail = "" if f["in_model_context"] else " -> dropped by the request cap"
            L.append(f"  - chunk {f['chunk_id']} pos {f['position']} tokens {f['chunk_tokens']} "
                     f"section `{f['section_path']}` cov {f['coverage']}{tail}")
        else:
            L.append(f"  - reason: **{f['reason']}**" + "".join(f"; {k}={f[k]}" for k in MISS_KEYS if k in f))
    return L + [""]


def pct(a: int, b: int) -> str:
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "-"


def summarize(rows: list[dict], skipped: list[str]) -> str:
    L = ["# Retrieval coverage (no LLM)", "",
         "Context = qa.service.select_context (same code as the app) + generation.build_messages trimming "
         "(request cap of the primary model, DECISIONS 34: 16000 incl. 3000 completion for Gemini). Hit = chunk of the fact's document with >= 80% quote words. "
         "Term bridge (LLM) is skipped (* = mode term, bridge skipped). Questions use the documents of their `scope` "
         "as the user's selection (unless --no-scope).", "",
         f"Skipped (game not in library): {', '.join(skipped) or '-'}", "",
         "| id | game | mode | facts | in_retrieved | in_model | tok before | tok after | reasons of misses |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        star = "*" if r["term_bridge_skipped"] else ""
        L.append(f"| {r['id']} | {r['game']} | {r['mode']}{star} | {r['n_facts']} | {r['n_in_retrieved']} | "
                 f"{r['n_in_model']} | {r['tokens_before_trim']} | {r['tokens_after_trim']} | {reasons(r)} |")
    allf = [f for r in rows for f in r["facts"]]
    withf = [r for r in rows if r["n_facts"]]
    L += ["", "## Totals", "", f"- questions: {len(rows)}; with facts: {len(withf)}; facts: {len(allf)}",
          f"- facts in retrieved (before trim): {pct(sum(f['in_retrieved'] for f in allf), len(allf))}",
          f"- facts in model context (after trim): {pct(sum(f['in_model_context'] for f in allf), len(allf))}",
          f"- questions with ALL facts in model context: {pct(sum(r['n_in_model'] == r['n_facts'] for r in withf), len(withf))}",
          f"- questions with NO fact in model context: {pct(sum(r['n_in_model'] == 0 for r in withf), len(withf))}",
          "", "### Miss reasons (facts not in model context)", ""]
    rc: dict[str, int] = {}
    for f in allf:
        if not f["in_model_context"]:
            rc[f["reason"]] = rc.get(f["reason"], 0) + 1
    L += [f"- {k}: {v}" for k, v in sorted(rc.items(), key=lambda x: -x[1])] or ["- none"]
    L += ["", "### Fact coverage by answer_type", "", "| answer_type | facts | in_retrieved | in_model |", "|---|---|---|---|"]
    for at in sorted({r["answer_type"] for r in rows}):
        fs = [f for r in rows if r["answer_type"] == at for f in r["facts"]]
        L.append(f"| {at} | {len(fs)} | {pct(sum(f['in_retrieved'] for f in fs), len(fs))} | "
                 f"{pct(sum(f['in_model_context'] for f in fs), len(fs))} |")
    L += ["", "### By mode", "", "| mode | questions | facts | in_model |", "|---|---|---|---|"]
    for md in sorted({r["mode"] for r in rows}):
        rs = [r for r in rows if r["mode"] == md]
        fs = [f for r in rs for f in r["facts"]]
        L.append(f"| {md} | {len(rs)} | {len(fs)} | {pct(sum(f['in_model_context'] for f in fs), len(fs))} |")
    worst = sorted(withf, key=lambda r: (r["n_in_model"] / r["n_facts"], -r["n_facts"]))[:8]
    L += ["", "## Worst questions", ""]
    L += [f"- {r['id']} ({r['mode']}): {r['n_in_model']}/{r['n_facts']} facts in model context; {reasons(r)}" for r in worst]
    L += ["", "## Detail: Pandemic, Dominion, Ark Nova", ""]
    for r in rows:
        if r["game"].lower().replace(" ", "-") in DETAIL:
            L += detail_block(r)
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=f"runs/{dt.date.today().isoformat()}_retrieval_coverage")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--planner", action="store_true", help="LLM query planner (real calls, counted); default off")
    ap.add_argument("--max-calls", type=int, default=50, help="max real planner calls with --planner")
    ap.add_argument("--no-scope", action="store_true", help="select no extra documents (base + appendices only)")
    a = ap.parse_args(argv)
    out = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    from sqlalchemy.orm import Session
    from rulesapp.db import get_engine
    from rulesapp.ingest import indexer
    from rulesapp.models import Game
    from rulesapp.qa import retrieval
    from rulesapp.seed import slugify
    db = Session(get_engine())
    games = {g.slug: g for g in db.query(Game)}
    embed, rerank = indexer.get_encoder(), retrieval.default_rerank()
    qs = load_jsonl(QUESTIONS)[: a.limit]
    router = None
    if a.planner:
        from rulesapp.deps import make_router
        router = Counting(make_router(), a.max_calls)
    rows, skipped = [], []
    for q in qs:
        g = games.get(slugify(q["game"]))
        if g is None:
            skipped.append(q["id"])
            continue
        rows.append(run_question(db, g.id, g, q, not a.no_scope, embed, rerank, router))
        print(rows[-1]["id"], rows[-1]["mode"], f"{rows[-1]['n_in_model']}/{rows[-1]['n_facts']}", flush=True)
    (out / "results.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    (out / "summary.md").write_text(summarize(rows, skipped), encoding="utf-8")
    from ragrules.runmeta import write_config
    write_config(out, {"questions": str(QUESTIONS.relative_to(ROOT)), "threshold": THRESH, "method": "structural",
                       "use_scope_as_selection": not a.no_scope, "llm_calls": router.calls if router else 0,
                       "planner": a.planner, "planner_cached": router.cached if router else 0,
                       "planner_fallbacks": sum(bool((r.get("planner") or {}).get("fallback")) for r in rows),
                       "limit": a.limit}, seed=0)
    if router:
        print(f"planner: {router.calls} real calls, {router.cached} cached")
    print(f"{len(rows)} rows -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
