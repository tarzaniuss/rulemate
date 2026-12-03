"""HRAG writer experiment: is the language quality of the V3 answers caused by the writing model?

Two steps on the SAME V3 context (retrieval + qa/hrag.py V3 assembly through the product path rulesapp.qa.service.ask):
  1. EVIDENCE  gemini-3.5-flash-lite on the full V3 context -> compact JSON (facts with verbatim quotes, concepts), <= 2500 tokens
  2. WRITER    W-gemini = gemini-3.5-flash-lite, W-oss = openai/gpt-oss-120b (6000-token cap, sees only the evidence)
Code then verifies quotes and runs the product checks (qa/writer.py). Reference: V3 single-step answers of runs/2026-11-02_hrag.

  python scripts/hrag_writer_experiment.py --fake --limit 1          # fake LLM dry run (out: <run>/fake/)
  python scripts/hrag_writer_experiment.py [--ids ...] [--max-calls 80]
Out: runs/<date>_hrag_writer/{W-gemini,W-oss}.jsonl, evidence/<id>.json (resumable)."""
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
RUN_DIR = ROOT / "runs" / "2026-11-02_hrag_writer"
LEDGER = ROOT / "cache" / "ledger.jsonl"
OSS = "openai/gpt-oss-120b"
WRITERS = ["W-gemini", "W-oss"]
OSS_GAP_S = 50.0           # Groq tpm 8000: one ~5000-token request per minute window


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def ledger_since(ts: str) -> dict:
    rows = [r for r in load_jsonl(LEDGER) if r.get("ts", "") >= ts]
    real = [r for r in rows if not r.get("from_cache")]
    ok = [r for r in real if r.get("http_status") == 200]
    by_model: dict[str, int] = {}
    for r in real:
        by_model[r.get("model", "?")] = by_model.get(r.get("model", "?"), 0) + 1
    return {"attempts": len(real), "ok_200": len(ok), "failed": len(real) - len(ok), "cache_hits": len(rows) - len(real),
            "attempts_by_model": by_model}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--ids", default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--writers", default=",".join(WRITERS))
    ap.add_argument("--max-calls", type=int, default=80)
    ap.add_argument("--reserve", type=int, default=4)
    ap.add_argument("--since", default=None)
    ap.add_argument("--reasoning", default="low", help="reasoning_effort of the gpt-oss writer (low|medium)")
    ap.add_argument("--keep-db", action="store_true")
    a = ap.parse_args(argv)
    writers = [x.strip() for x in a.writers.split(",") if x.strip()]
    out = RUN_DIR / ("fake" if a.fake else "")
    out.mkdir(parents=True, exist_ok=True)
    (out / "evidence").mkdir(exist_ok=True)

    from sqlalchemy.orm import Session
    from rulesapp import budget
    from rulesapp import models as m
    from rulesapp import schemas_api as S
    from rulesapp.db import get_engine
    from rulesapp.deps import make_router
    from rulesapp.ingest import indexer
    from rulesapp.qa import generation, ordering, retrieval, service
    from rulesapp.qa import writer as W

    started = a.since or dt.datetime.now(dt.timezone.utc).isoformat()
    router = make_router()
    db = Session(get_engine())
    embed, rerank = indexer.get_encoder(), retrieval.default_rerank()
    qs = load_jsonl(QUESTIONS)
    if a.ids:
        want = {x.strip() for x in a.ids.split(",")}
        qs = [q for q in qs if q["id"] in want]
    if a.limit:
        qs = qs[: a.limit]
    done = {(r["id"], wr) for wr in WRITERS for r in load_jsonl(out / f"{wr}.jsonl") if not r.get("error")}

    ctx: dict = {"writer": None, "qid": None, "extra": None}
    last_oss = [0.0]

    def patched(router_, question, chunks, lang, settings=None, *, mode=None, known_terms=None, no_translate_docs=None,
                doc_rank=None, sequence=False, coverage=None, step_chunk_ids=(), embed=None, game_title=None, hrag=None):
        gem = router_.model_for(generation.ROLE)
        same = generation.same_language(chunks, no_translate_docs)
        cap_g = budget.model_cap(router_, gem)
        msgs, used = generation.build_messages(question, chunks, lang, settings, max_completion=W.EVIDENCE_COMPLETION,
                                               mode=mode, known_terms=known_terms, doc_rank=doc_rank, sequence=sequence,
                                               cap=cap_g, coverage=False, same_lang=same, hrag=hrag)
        user = msgs[1]["content"]
        epath = out / "evidence" / f"{ctx['qid']}.json"
        t0 = time.perf_counter()
        if epath.exists():
            rec = json.loads(epath.read_text(encoding="utf-8"))
            ev = W.Evidence.from_dict(rec["evidence"])
            ev_meta = rec["meta"]
        else:
            if not a.fake:
                time.sleep(5)
            ev, er = W.evidence_step(router_, gem, user, used)
            ev_meta = {"model": er.model, "prompt_tokens": er.prompt_tokens, "completion_tokens": er.completion_tokens,
                       "latency_s": er.latency_s, "finish_reason": er.finish_reason,
                       "context_tokens_estimated": generation.estimate_tokens([{"role": "user", "content": user}]) - 6,
                       "n_chunks": len(used), "raw": er.text}
            epath.write_text(json.dumps({"evidence": ev.to_dict(), "meta": ev_meta}, ensure_ascii=False, indent=1),
                             encoding="utf-8")
        if ev.parse_error:
            raise RuntimeError(f"evidence failed: {ev.parse_error}")
        wname = ctx["writer"]
        model = OSS if wname == "W-oss" else gem
        if wname == "W-oss" and not a.fake:
            gap = OSS_GAP_S - (time.time() - last_oss[0])
            if gap > 0:
                time.sleep(gap)
        elif not a.fake:
            time.sleep(5)
        res, r, info = W.writer_step(router_, model, question, ev, lang, used, cap=budget.model_cap(router_, model),
                                     reasoning_effort=a.reasoning if wname == "W-oss" else None, known_terms=known_terms,
                                     game_title=game_title, settings_text=generation._settings_text(settings),
                                     max_wait_s=120)
        if wname == "W-oss":
            last_oss[0] = time.time()
        cits = res["citations"]
        if cits:
            cits = ordering.sort_citations(cits, used, doc_rank)
        ctx["extra"] = {"writer_model": r.model, "evidence": ev.to_dict(),
                        "evidence_meta": {k: v for k, v in ev_meta.items() if k != "raw"},
                        "writer_info": info, "writer_tokens": {"prompt": r.prompt_tokens, "completion": r.completion_tokens,
                                                              "reasoning": r.reasoning_tokens},
                        "writer_latency_s": r.latency_s, "writer_finish": r.finish_reason,
                        "markers_used": res["markers_used"], "bad_markers": res["bad_markers"], "no_markers": res["no_markers"],
                        "repeat4": W.repeated_ngram_share(res["answer"]), "step_wall_s": round(time.perf_counter() - t0, 2)}
        return generation.AnswerResult(
            answer=res["answer"], refusal=False, citations=cits, lang=lang, model=r.model, provider=r.provider,
            fallback_used=False, latency_s=r.latency_s + ev_meta["latency_s"],
            prompt_tokens=r.prompt_tokens + ev_meta["prompt_tokens"],
            completion_tokens=r.completion_tokens + ev_meta["completion_tokens"], parse_failed=res["parse_failed"],
            used_chunk_ids=[generation._get(c, "id") for c in used], prompt_version=f"writer-{wname}",
            lang_check=res["lang_check"], origterms=res["origterms"], foreign=res["foreign"],
            truncation="failed" if res["truncation_signals"] else "ok", truncation_signals=res["truncation_signals"])

    real_answer = generation.answer
    generation.answer = patched
    conv_ids: list[int] = []
    n_done, oss_fail = 0, 0
    stop = False
    for q in qs:
        todo = [w for w in writers if (q["id"], w) not in done]
        if not todo or stop:
            continue
        used_now = ledger_since(started)["attempts"]
        if not a.fake and used_now + a.reserve > a.max_calls:
            print(f"STOP before {q['id']}: {used_now} real attempts, reserve {a.reserve}, max {a.max_calls}", flush=True)
            break
        game = db.get(m.Game, q["game_id"])
        for wname in todo:
            ctx.update(writer=wname, qid=q["id"], extra=None)
            t0 = time.perf_counter()
            try:
                r = service.ask(db, router, game.id, S.AskRequest(question=q["text"], document_ids=[]), embed=embed,
                                rerank=rerank, hrag="V3", two_stage=False, coverage=None)
            except Exception as e:  # noqa: BLE001
                rec = {"id": q["id"], "writer": wname, "error": f"{type(e).__name__}: {str(e)[:300]}"}
                with (out / f"{wname}.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print("ERROR", rec, flush=True)
                if wname == "W-oss":
                    oss_fail += 1
                    if oss_fail >= 3 or "DailyLimit" in rec["error"]:
                        print("STOP: Groq writer keeps failing", flush=True)
                        stop = True
                        break
                continue
            conv_ids.append(r.conversation_id)
            mj = db.get(m.Message, r.message_id).answer_json or {}
            rec = {"id": q["id"], "writer": wname, "game": q["game"], "question": q["text"], "answer": r.answer,
                   "parse_failed": bool(mj.get("parse_failed")), "citations": [c.model_dump() for c in r.citations],
                   "citation_spans": [s.model_dump() for s in r.citation_spans], "support": mj.get("support"),
                   "lang_check": mj.get("lang_check"), "foreign": mj.get("foreign"), "origterms": mj.get("origterms"),
                   "truncation": mj.get("truncation"), "truncation_signals": mj.get("truncation_signals"),
                   "tokens_total": r.tokens.model_dump(), "wall_s": round(time.perf_counter() - t0, 2),
                   **(ctx["extra"] or {}), "date": dt.date.today().isoformat()}
            with (out / f"{wname}.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n_done += 1
            print(f"{q['id']} {wname} {rec.get('writer_model')} cites={len(r.citations)} wtok={rec.get('writer_tokens')} "
                  f"{rec['wall_s']}s", flush=True)
    generation.answer = real_answer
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
    write_config(out, {"label": "hrag_writer", "questions": str(QUESTIONS.relative_to(ROOT)), "writers": writers,
                       "evidence_model": "gemini-3.5-flash-lite (role chat)", "oss_reasoning_effort": a.reasoning,
                       "fake": a.fake, "ledger": led, "answers_written": n_done,
                       "reference": "runs/2026-11-02_hrag/answers/V3.jsonl"}, seed=0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
