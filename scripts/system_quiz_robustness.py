"""Quiz robustness (reports/system/quiz_robustness.md): classify why quiz JSON failed, measure the support threshold,
build quizzes offline with the product code, optionally apply them to the DB through the product service.

  python scripts/system_quiz_robustness.py classify                 # recorded raw model replies (cache/llm) -> failure classes; no LLM
  python scripts/system_quiz_robustness.py support-stats            # score distribution of the STORED quiz questions; no LLM
  python scripts/system_quiz_robustness.py build GAME [GAME ...]    # product quiz build (router, experiment mode) -> files; DB untouched
  python scripts/system_quiz_robustness.py apply GAME [GAME ...]    # run_generation(replace) through the product service; replays
                                                                     # the router cache of `build` (same prompts), so normally 0 new calls

Real calls: HARD cap MAX_CALLS HTTP attempts (503 included) in total over all runs of `build`/`apply` (counted in the ledger
of the run directory). Output: runs/<date>_quiz_robustness/.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app" / "backend"))
LIMITS = ROOT / "experiments" / "quiz_robust_limits.yaml"
OUT = ROOT / "runs" / f"{date.today().isoformat()}_quiz_robustness"
ROUTER_CACHE = ROOT / "cache" / "quiz_robust"
MAX_CALLS = 20
BACKOFF = [20, 40]

ESC = re.compile(r"\\u[0-9a-fA-F]{4}")


# ---------------------------------------------------------------------------------------------- classify
def classify(path: Path) -> dict | None:
    from rulesapp.content import common, quiz
    d = json.loads(path.read_text(encoding="utf-8"))
    t = d.get("text") or ""
    if "\"questions\"" not in t:
        return None
    try:
        json.loads(t)
        strict_ok, err = True, ""
    except ValueError as e:
        strict_ok, err = False, str(e)[:90]
    rec = dict(file=path.name[:8], model=d["model"], fallback_from=d.get("fallback_from"),
               completion_tokens=d["completion_tokens"], reasoning_tokens=d.get("reasoning_tokens") or 0,
               finish=d.get("finish_reason"), chars=len(t), unicode_escapes=len(ESC.findall(t)), strict_ok=strict_ok)
    if strict_ok:
        rec["cls"] = "valid"
    elif d.get("finish_reason") == "length":
        rec["cls"] = ("cut_by_hidden_reasoning" if rec["reasoning_tokens"] > 0.5 * rec["completion_tokens"]
                      else "cut_by_unicode_escapes" if rec["unicode_escapes"] > 50 else "cut_at_completion_cap")
    elif re.search(r'\}\s*,\s*"question"\s*:', t):
        rec["cls"] = "missing_object_brace"
    else:
        rec["cls"] = "other_syntax"
    rec["error"] = err
    # old path = strict parse only (the stored salvage did not know the missing-brace class); new path = _extract_json + salvage
    try:
        common._extract_json(t)
        rec["new_parse"] = "ok"
    except ValueError:
        sal = common.salvage_list(t, quiz.LLMQuiz)
        rec["new_parse"] = f"salvaged {len(sal.questions)}" if sal else "FAILED"
    sal_old = None
    if not strict_ok:
        sal_old = _old_salvage(t)
    rec["old_parse"] = "ok" if strict_ok else (f"salvaged {sal_old}" if sal_old else "FAILED")
    return rec


def _old_salvage(t: str) -> int:
    """The salvage as it was before this change: complete elements only, no repair of a lost brace."""
    mt = re.search(r'"questions"\s*:\s*\[', t)
    if not mt:
        return 0
    dec, pos, n = json.JSONDecoder(), mt.end(), 0
    while True:
        while pos < len(t) and t[pos] in " \t\r\n,":
            pos += 1
        if pos >= len(t) or t[pos] == "]":
            return n
        try:
            el, pos = dec.raw_decode(t, pos)
        except ValueError:
            return n
        if isinstance(el, dict):
            n += 1


def cmd_classify() -> None:
    import collections
    recs = []
    for p in sorted((ROOT / "cache" / "llm").glob("*.json"), key=lambda x: x.stat().st_mtime):
        r = classify(p)
        if r:
            recs.append(r)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "classify.json").write_text(json.dumps(recs, ensure_ascii=False, indent=1), encoding="utf-8")
    c = collections.Counter((r["model"], r["cls"]) for r in recs)
    print(len(recs), "recorded quiz replies")
    for (mdl, cls), n in sorted(c.items()):
        print(f"{mdl:26s} {cls:26s} {n}")
    bad = [r for r in recs if not r["strict_ok"]]
    print("not strictly valid:", len(bad), "| old path recovers >=1 question:",
          sum(1 for r in bad if r["old_parse"] != "FAILED"), "| new path:", sum(1 for r in bad if r["new_parse"] != "FAILED"))
    for r in bad:
        print(r["file"], r["model"][:14], r["cls"], "tok", r["completion_tokens"], "reasoning", r["reasoning_tokens"], "old:",
              r["old_parse"], "new:", r["new_parse"])


# ---------------------------------------------------------------------------------------------- stored rows
def stored_quiz_rows(sess):
    from sqlalchemy import select
    from rulesapp import models as m
    return list(sess.scalars(select(m.Content).where(m.Content.kind == m.ContentKind.quiz).order_by(m.Content.id)))


def cmd_support_stats() -> None:
    import numpy as np
    from sqlalchemy.orm import Session
    from rulesapp.db import get_engine
    from rulesapp.ingest import indexer
    from rulesapp.qa import cite_align as ca
    enc = indexer.get_encoder()
    corr, wrong, expl, margin = [], [], [], []
    with Session(get_engine()) as db:
        rows = stored_quiz_rows(db)
        for r in rows:
            for q in (r.json or {}).get("questions") or []:
                cit = (q.get("quote_translation") or "").strip() or q["quote"]
                texts = [cit] + [f"{q['question']} {o}" for o in q["options"]] + [q.get("explanation") or ""]
                v = ca._unit(enc(texts))
                s = v[1:] @ v[0]
                k = len(q["options"])
                ci = q["correct_index"]
                corr.append(float(s[ci]))
                w = [float(s[i]) for i in range(k) if i != ci]
                wrong += w
                margin.append(max(w) - float(s[ci]))
                if q.get("explanation"):
                    expl.append(float(s[k]))
    out = {"rows": len(rows), "questions": len(corr)}
    for name, a in (("correct", corr), ("wrong", wrong), ("explanation", expl)):
        a = np.array(a)
        out[name] = {"n": len(a), "mean": round(float(a.mean()), 3),
                     **{f"p{p}": round(float(np.percentile(a, p)), 3) for p in (5, 10, 25, 50, 75, 90)}}
    mg = np.array(margin)
    out["wrong_beats_correct_by_more_than"] = {str(t): round(float((mg > t).mean()), 4) for t in (0, 0.02, 0.05, 0.08, 0.1)}
    out["correct_below"] = {str(t): round(float((np.array(corr) < t).mean()), 4) for t in (0.5, 0.55, 0.6)}
    out["wrong_at_least"] = {str(t): round(float((np.array(wrong) >= t).mean()), 4) for t in (0.5, 0.55, 0.6)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "support_stats.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


# ---------------------------------------------------------------------------------------------- router with a hard call cap
def attempts() -> int:
    """Real HTTP attempts (cache hits excluded) in the ledger of the run directory."""
    p = OUT / "ledger.jsonl"
    if not p.exists():
        return 0
    n = 0
    for line in p.open(encoding="utf-8"):
        try:
            if not json.loads(line).get("from_cache"):
                n += 1
        except ValueError:
            pass
    return n


class CallCap(Exception):
    pass


class CountingRouter:
    """Experiment router + hard cap on real attempts + backoff on 503 (all candidates busy) + call log."""

    def __init__(self, router, log: list, state: dict):
        self._r, self.log, self.state = router, log, state

    def __getattr__(self, name):
        return getattr(self._r, name)

    def complete(self, model, messages, max_completion_tokens, operation, **kw):
        from ragrules.llm.router import TransportError, _Exhausted
        for i in range(len(BACKOFF) + 1):
            if attempts() >= MAX_CALLS - 1:
                raise CallCap(f"call cap {MAX_CALLS} reached")
            self.state["calls"] += 1
            t0 = time.time()
            try:
                r = self._r.complete(model, messages, max_completion_tokens, operation, **kw)
            except (_Exhausted, TransportError) as e:
                s = str(e)
                is503 = any(x in s for x in ("503", "UNAVAILABLE", "high demand", "retries exhausted"))
                self.log.append({"ok": False, "s": round(time.time() - t0, 1), "error": s[:200], "is503": is503})
                self.state["n503"] += int(is503)
                if not is503 or i >= len(BACKOFF):
                    raise
                time.sleep(BACKOFF[i])
                continue
            self.log.append({"ok": True, "model": r.model, "cached": bool(r.cached), "s": round(r.latency_s, 1),
                             "prompt": r.prompt_tokens, "completion": r.completion_tokens, "reasoning": r.reasoning_tokens,
                             "finish": r.finish_reason, "fallback_from": r.fallback_from})
            return r


def make_router(log: list, state: dict):
    from ragrules.llm.router import Router
    OUT.mkdir(parents=True, exist_ok=True)
    r = Router(limits_path=LIMITS, mode="experiment", ledger_path=str(OUT / "ledger.jsonl"), cache_dir=ROUTER_CACHE)
    return CountingRouter(r, log, state)


def find_game(sess, key: str):
    from sqlalchemy import select
    from rulesapp import models as m
    g = sess.scalar(select(m.Game).where(m.Game.slug == key)) or (sess.get(m.Game, int(key)) if key.isdigit() else None)
    if g is None:
        raise SystemExit(f"game {key!r} not found")
    return g


def corpus_of(sess, scope):
    from sqlalchemy import select
    from rulesapp import models as m
    return "\n".join(sess.scalars(select(m.Chunk.text).where(m.Chunk.document_id.in_(list(scope)))))


def stored_baseline(sess, game, lang):
    """The stored v6 row: question count, gate result with the FIXED helper on the stored JSON, and how many of its
    questions the new support check would keep (no LLM)."""
    from rulesapp.content import quality, service, support
    from rulesapp import schemas_api as S
    key, scope = service.resolve(sess, game.id, "quiz", [], {}, lang)
    row = service.get_cached(sess, key)
    if row is None:
        return {"row": None}
    corpus = corpus_of(sess, scope)
    complete, n = quality.assess("quiz", row.json, lang, corpus, game.title)
    problems = quality.text_problems("quiz", row.json, lang, corpus, game.title)
    content = S.QuizContent.model_validate(row.json)
    kept, summ, _ = support.check_quiz([q.model_copy(deep=True) for q in content.questions], support.Ctx().encoder())
    return dict(row=row.id, prompt_version=row.prompt_version, model=row.model, questions=n, complete=complete,
                stored_quality=(row.json or {}).get("quality"), problems=problems, support_kept=len(kept),
                support_dropped=len(content.questions) - len(kept), explanation_sentences_dropped=summ.dropped - (len(content.questions) - len(kept)))


def cmd_build(games: list[str], lang: str) -> None:
    from sqlalchemy.orm import Session
    import rulesapp.jobs  # noqa: F401
    from rulesapp.db import get_engine
    from rulesapp.content import quality, quiz
    state = {"calls": 0, "n503": 0}
    for key in games:
        log: list = []
        router = make_router(log, state)
        with Session(get_engine(), expire_on_commit=False) as sess:
            game = find_game(sess, key)
            f = OUT / f"build_{game.slug}.json"
            if f.exists():
                print("skip (exists)", f.name)
                continue
            rec = {"game": game.slug, "game_id": game.id, "lang": lang, "baseline": stored_baseline(sess, game, lang)}
            before, t0 = state["calls"], time.time()
            try:
                content, g, scope = quiz.generate_quiz(sess, router, game.id, [], lang)
                corpus = corpus_of(sess, scope)
                complete, n = quality.assess("quiz", content, lang, corpus, game.title)
                rec.update(ok=True, complete=complete, questions=n, model=g.model, info=g.info, salvaged=g.salvaged,
                           retried_json=g.retried, problems=quality.text_problems("quiz", content, lang, corpus, game.title),
                           content=content.model_dump())
            except Exception as e:  # noqa: BLE001
                rec.update(ok=False, error_class=type(e).__name__, error=str(e)[:500])
            rec.update(wall_s=round(time.time() - t0, 1), router_calls=state["calls"] - before, call_log=log)
            f.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
            print(game.slug, "ok" if rec["ok"] else rec["error_class"], "complete", rec.get("complete"), "questions",
                  rec.get("questions"), "router calls", rec["router_calls"], "wall", rec["wall_s"], flush=True)
            if not rec["ok"] and rec["error_class"] in ("CallCap", "_Exhausted"):
                print("stopping:", rec["error"][:200])
                break
    print("router calls (wrapper):", state["calls"], "| 503:", state["n503"], "| real HTTP attempts in the ledger:", attempts())


def cmd_apply(games: list[str], lang: str) -> None:
    """The product path (service.run_generation, replace=True, accept_equal=True): a complete result with at least as many
    questions replaces the stored row; the gate's retry/keep-previous rules apply unchanged. Uses the router cache of `build`."""
    from sqlalchemy.orm import Session
    import rulesapp.jobs  # noqa: F401
    from rulesapp.db import get_engine
    from rulesapp.content import service
    state = {"calls": 0, "n503": 0}
    for key in games:
        log: list = []
        router = make_router(log, state)
        with Session(get_engine(), expire_on_commit=False) as sess:
            game = find_game(sess, key)
            ck, _ = service.resolve(sess, game.id, "quiz", [], {}, lang)
            row = service.get_cached(sess, ck)
            before = service.quality_of(row) if row else None
            old_json = row.json if row else None
            try:
                new = service.run_generation(sess, router, game.id, "quiz", [], lang, ck, replace=row is not None,
                                             accept_equal=True)
                after = service.quality_of(new)
                replaced = old_json is None or new.json is not old_json and new.json != old_json
                print(game.slug, "row", new.id, "before", before, "after", after, "replaced", replaced, "calls", state["calls"])
            except Exception as e:  # noqa: BLE001
                print(game.slug, "FAILED", type(e).__name__, str(e)[:200])
    print("router calls (wrapper):", state["calls"], "| real HTTP attempts in the ledger:", attempts())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["classify", "support-stats", "build", "apply"])
    ap.add_argument("games", nargs="*")
    ap.add_argument("--lang", default="uk")
    a = ap.parse_args()
    from dotenv import load_dotenv
    load_dotenv()
    if a.cmd == "classify":
        cmd_classify()
    elif a.cmd == "support-stats":
        cmd_support_stats()
    elif a.cmd == "build":
        cmd_build(a.games, a.lang)
    else:
        cmd_apply(a.games, a.lang)


if __name__ == "__main__":
    main()
