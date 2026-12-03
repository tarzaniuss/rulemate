"""HRAG stage 3: 18 questions x 4 variants (V0 current, V1 contexts, V2 +game model/BGG/intent, V3 +hidden plan) through the
PRODUCT answer path rulesapp.qa.service.ask (mode=system, limits_system.yaml, normal context budgets), no answer cache.

  python scripts/hrag_run_variants.py --fake --limit 2            # fake LLM dry run (out: answers_fake/)
  python scripts/hrag_run_variants.py [--ids hr_munchkin_01] [--variants V0,V1,V2,V3] [--max-calls 125]

Out: runs/2026-11-02_hrag/answers/<variant>.jsonl (+ config.yaml). Order: question by question (all variants of a question
together, the planner call is shared through the router cache so every variant has the SAME retrieval). Resumable: finished
(question, variant) pairs are skipped. Protocol: experiments/hierarchical_rag.yaml (amendment_1). Stops before a question when the
ledger shows that fewer than --reserve real calls would remain."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
if "--fake" in sys.argv:
    os.environ["RULESAPP_LLM"] = "fake"
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

QUESTIONS = ROOT / "annotations" / "questions" / "hrag_questions.jsonl"
RUN_DIR = ROOT / "runs" / "2026-11-02_hrag"
LEDGER = ROOT / "cache" / "ledger.jsonl"
VARIANTS = ["V0", "V1", "V2", "V3"]
PLANNER_OP = "app_planner"


def load_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def ledger_since(ts: str) -> dict:
    rows = [r for r in load_jsonl(LEDGER) if r.get("ts", "") >= ts]
    real = [r for r in rows if not r.get("from_cache")]
    ok = [r for r in real if r.get("http_status") == 200]
    by_op: dict[str, int] = {}
    for r in ok:
        by_op[r["operation"]] = by_op.get(r["operation"], 0) + 1
    return {"attempts": len(real), "ok_200": len(ok), "failed": len(real) - len(ok), "cache_hits": len(rows) - len(real),
            "by_operation_200": by_op}


class RunRouter:
    """Router view: answers are never taken from the cache (the planner call may be, so the 4 variants share one plan);
    records the first request of each answer call."""

    def __init__(self, router):
        self._r = router
        self.answer_requests: list[list[dict]] = []

    def complete(self, model, messages, mct, operation, *a, **kw):
        if operation != PLANNER_OP:
            kw["use_cache"] = False
        if operation == "app_answer":
            self.answer_requests.append(messages)
        return self._r.complete(model, messages, mct, operation, *a, **kw)

    def __getattr__(self, name):
        return getattr(self._r, name)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--ids", default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--max-calls", type=int, default=125, help="stop when this many real LLM attempts were made in this run")
    ap.add_argument("--reserve", type=int, default=10, help="calls one question may still need (planner + 4 answers + repairs)")
    ap.add_argument("--since", default=None, help="ISO UTC time: count the ledger from here (resumed runs)")
    ap.add_argument("--pause", type=float, default=5.0, help="seconds between asks (Gemini 15 requests/minute)")
    ap.add_argument("--keep-db", action="store_true")
    a = ap.parse_args(argv)
    variants = [v.strip() for v in a.variants.split(",") if v.strip()]
    out = RUN_DIR / ("answers_fake" if a.fake else "answers")
    out.mkdir(parents=True, exist_ok=True)

    from sqlalchemy.orm import Session
    from ragrules.corpus.inspect import detect_language  # noqa: F401
    from ragrules.llm.router import estimate_tokens
    from rulesapp import models as m
    from rulesapp import schemas_api as S
    from rulesapp.db import get_engine
    from rulesapp.deps import make_router
    from rulesapp.ingest import indexer
    from rulesapp.qa import generation, retrieval, service
    from rulesapp.qa import hrag as hrag_mod

    started = a.since or dt.datetime.now(dt.timezone.utc).isoformat()
    router = RunRouter(make_router())
    db = Session(get_engine())
    embed, rerank = indexer.get_encoder(), retrieval.default_rerank()
    qs = load_jsonl(QUESTIONS)
    if a.ids:
        want = {x.strip() for x in a.ids.split(",")}
        qs = [q for q in qs if q["id"] in want]
    if a.limit:
        qs = qs[: a.limit]
    # fixed pseudo-random order: if the call budget ends the run early, the missing questions are a random subset
    __import__("random").Random(20261102).shuffle(qs)
    conv_file = out / "conversation_ids.txt"
    done = {(r["id"], v) for v in VARIANTS for r in load_jsonl(out / f"{v}.jsonl") if not r.get("error")}

    captured: dict = {}
    real_answer = generation.answer

    def spy(*args, **kw):          # capture the chunks the model really saw (ids) and the result
        res = real_answer(*args, **kw)
        captured["used"] = list(res.used_chunk_ids)
        return res
    generation.answer = spy

    conv_ids: list[int] = []
    n_done = 0
    for q in qs:
        todo = [v for v in variants if (q["id"], v) not in done]
        if not todo:
            continue
        used_now = ledger_since(started)["attempts"]
        if not a.fake and used_now + a.reserve > a.max_calls:
            print(f"STOP before {q['id']}: {used_now} real attempts so far, reserve {a.reserve}, max {a.max_calls}", flush=True)
            break
        game = db.get(m.Game, q["game_id"])
        for v in todo:
            if not a.fake:
                time.sleep(a.pause)
            router.answer_requests.clear()
            captured.clear()
            t0 = time.perf_counter()
            try:
                r = service.ask(db, router, game.id, S.AskRequest(question=q["text"], document_ids=[]), embed=embed,
                                rerank=rerank, hrag="off" if v == "V0" else v, two_stage=False, coverage=None)
            except Exception as e:  # noqa: BLE001
                rec = {"id": q["id"], "variant": v, "error": f"{type(e).__name__}: {str(e)[:300]}"}
                with (out / f"{v}.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print("ERROR", rec, flush=True)
                continue
            conv_ids.append(r.conversation_id)
            with conv_file.open("a", encoding="utf-8") as f:
                f.write(f"{r.conversation_id}\n")
            msg = db.get(m.Message, r.message_id)
            mj = msg.answer_json or {}
            used_ids = captured.get("used") or []
            chunks = {c.id: c for c in db.scalars(__import__("sqlalchemy").select(m.Chunk).where(m.Chunk.id.in_(used_ids)))}
            hinfo = mj.get("hrag")
            notes_text = {}
            if hinfo:
                notes_text = hrag_mod.load_contexts(game.base_document_id)
            # exact token estimate of the context part of the FIRST answer request (everything before "Question:")
            ctx_user = None
            if router.answer_requests:
                u = router.answer_requests[0][1]["content"]
                ctx_user = estimate_tokens([{"role": "user", "content": u[: u.rfind("\n\nQuestion:")]}]) - 6
            if hinfo:
                ctx_tokens = hinfo["context_tokens"]
                v0_tokens = hinfo["v0_tokens"]
            else:
                ctx_tokens = sum(generation.fragment_cost(chunks[i]) for i in used_ids if i in chunks)
                v0_tokens = ctx_tokens
            rec = {
                "id": q["id"], "variant": v, "game": q["game"], "game_id": q["game_id"], "question": q["text"],
                "answer": r.answer, "refusal": r.refusal, "parse_failed": bool(mj.get("parse_failed")),
                "citations": [c.model_dump() for c in r.citations],
                "citation_spans": [s.model_dump() for s in r.citation_spans],
                "support": mj.get("support"), "lang_check": mj.get("lang_check"), "foreign": mj.get("foreign"),
                "truncation": mj.get("truncation"), "truncation_signals": mj.get("truncation_signals"),
                "origterms": mj.get("origterms"), "coverage_step": mj.get("coverage"), "inventory": mj.get("inventory"),
                "plan": mj.get("plan"), "prompt_version": mj.get("prompt_version"), "mode": r.mode,
                "understood_as": r.understood_as, "planner": mj.get("planner"),
                "model": r.model, "provider": r.provider, "fallback_used": r.fallback_used,
                "tokens": r.tokens.model_dump(), "latency_s": r.latency_s, "timings": r.timings.model_dump(),
                "wall_s": round(time.perf_counter() - t0, 2), "n_answer_requests": len(router.answer_requests),
                "context": {"chunk_ids": used_ids, "n_chunks": len(used_ids),
                            "pages": sorted({p for i in used_ids if i in chunks for p in (chunks[i].pages or [])}),
                            "tokens_estimated": ctx_tokens, "v0_tokens": v0_tokens,
                            "ratio_to_v0": round(ctx_tokens / max(v0_tokens, 1), 4),
                            "request_context_tokens_measured": ctx_user,
                            "n_notes": sum(1 for i in used_ids if i in notes_text) if hinfo else 0,
                            "unit_ids": (hinfo or {}).get("unit_ids", []), "bgg": (hinfo or {}).get("bgg", False),
                            "layers_tokens": (hinfo or {}).get("layers_tokens", 0), "hrag": hinfo},
                "date": dt.date.today().isoformat()}
            with (out / f"{v}.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n_done += 1
            print(f"{q['id']} {v} {r.model} refusal={r.refusal} ctx={ctx_tokens}/{v0_tokens} prompt={r.tokens.prompt} "
                  f"{rec['wall_s']}s", flush=True)

    generation.answer = real_answer
    if conv_file.exists() and not a.keep_db:          # also conversations of earlier (interrupted) invocations
        conv_ids = sorted({int(x) for x in conv_file.read_text().split() if x.strip()})
        conv_file.unlink()
    if conv_ids and not a.keep_db:
        db.rollback()
        for cid in conv_ids:
            obj = db.get(m.Conversation, cid)
            if obj is not None:
                db.delete(obj)
        db.commit()
    led = ledger_since(started)
    print("ledger since start:", led)
    from ragrules.runmeta import write_config
    write_config(out, {"label": "hrag_variants", "protocol": "experiments/hierarchical_rag.yaml (amendment_1)",
                       "questions": str(QUESTIONS.relative_to(ROOT)), "variants": variants, "fake": a.fake,
                       "mode": "system (product answer path rulesapp.qa.service.ask)", "answer_cache": False,
                       "prompt_version": generation.PROMPT_VERSION, "ledger": led, "answers_written": n_done}, seed=0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
