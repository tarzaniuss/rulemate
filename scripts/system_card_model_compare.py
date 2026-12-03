"""Offline comparison: product overview/checklist generation (same prompts, support check, quality checks) with another
model, written to files instead of the DB. LLM calls go through the router (mode=experiment, experiments/card_compare_limits.yaml).

  python scripts/system_card_model_compare.py MODEL            # all three cards (Munchkin overview+checklist, Wingspan checklist)
  python scripts/system_card_model_compare.py MODEL --only 313 # only that stored row id

The model override is the existing `model=` parameter of generate_overview / generate_checklist and of the support Ctx.
The quality gate's retry on an alternative model is NOT run (one model only); its assess/text_problems checks are reported.
Reads the stored rows (read-only), never writes to the DB. Hard cap: MAX_CALLS real HTTP attempts in total.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app" / "backend"))
LIMITS = ROOT / "experiments" / "card_compare_limits.yaml"
OUT_ROOT = ROOT / "runs" / f"{date.today().isoformat()}_card_model_compare"
ROWS = [("munchkin", "overview", 313), ("munchkin", "checklist", 312), ("wingspan", "checklist", 288)]
MAX_CALLS = 12
BACKOFF = [15, 30, 60, 90]


class CallCap(Exception):
    pass


def http_attempts() -> int:
    """Real HTTP attempts so far = lines of the router ledger (persists across runs of this script)."""
    p = OUT_ROOT / "ledger.jsonl"
    return sum(1 for _ in p.open(encoding="utf-8")) if p.exists() else 0


class CountingRouter:
    """Wraps the experiment router: counts every HTTP attempt, retries 503 with backoff, records latency/tokens."""

    def __init__(self, router, model, log: list, state: dict):
        self._r, self._model, self.log, self.state = router, model, log, state

    def __getattr__(self, name):
        return getattr(self._r, name)

    def complete(self, model, messages, max_completion_tokens, operation, **kw):
        from ragrules.llm.router import _Exhausted, TransportError
        kw["use_cache"] = False
        for i in range(len(BACKOFF) + 1):
            if http_attempts() >= MAX_CALLS:
                raise CallCap(f"call cap {MAX_CALLS} reached (HTTP attempts in the ledger)")
            self.state["calls"] += 1
            t0 = time.time()
            try:
                r = self._r.complete(model, messages, max_completion_tokens, operation, **kw)
            except (_Exhausted, TransportError) as e:
                s = str(e)
                is503 = "503" in s or "UNAVAILABLE" in s or "high demand" in s or "retries exhausted" in s
                self.log.append({"op": operation, "ok": False, "s": round(time.time() - t0, 1), "error": s[:300],
                                 "is503": is503})
                if is503:
                    self.state["n503"] += 1
                if not is503 or i >= len(BACKOFF):
                    raise
                time.sleep(BACKOFF[i])
                continue
            self.log.append({"op": operation, "ok": True, "s": round(r.latency_s, 1), "prompt": r.prompt_tokens,
                             "completion": r.completion_tokens, "reasoning": r.reasoning_tokens,
                             "finish": r.finish_reason})
            return r


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("model")
    ap.add_argument("--only", type=int)
    a = ap.parse_args()
    from dotenv import load_dotenv
    load_dotenv()
    from sqlalchemy.orm import sessionmaker
    from ragrules.llm.router import Router
    from rulesapp import models as m
    from rulesapp.db import get_engine
    from rulesapp.content import checklist, overview, quality, support

    out = OUT_ROOT / a.model.replace("/", "_")
    out.mkdir(parents=True, exist_ok=True)
    router = Router(limits_path=LIMITS, mode="experiment", ledger_path=str(OUT_ROOT / "ledger.jsonl"),
                    cache_dir=ROOT / "cache" / "card_compare")
    state = {"calls": 0, "n503": 0}
    sess = sessionmaker(bind=get_engine(), expire_on_commit=False)()
    for game, kind, rid in ROWS:
        if a.only and a.only != rid:
            continue
        f = out / f"{game}_{kind}.json"
        if f.exists():
            print("skip (exists)", f.name)
            continue
        row = sess.get(m.Content, rid)
        log: list = []
        rec: dict = {"model": a.model, "game": game, "kind": kind, "game_id": row.game_id, "lang": row.lang,
                     "stored_row": rid, "stored_model": row.model}
        cr = CountingRouter(router, a.model, log, state)
        before = state["calls"]
        t0 = time.time()
        try:
            fn = overview.generate_overview if kind == "overview" else checklist.generate_checklist
            content, g, scope = fn(sess, cr, row.game_id, [], row.lang, model=a.model)
            ctx = support.Ctx(db=sess, router=cr, game_id=row.game_id, scope=scope, lang=row.lang, model=g.model)
            content, _ = support.check_card(kind, content, ctx)
            complete, n = quality.assess(kind, content, row.lang)
            rec.update(ok=True, card=content.model_dump(), generated_model=g.model, retried_json=g.retried,
                       salvaged=g.salvaged, complete=complete, sections=n,
                       problems=quality.text_problems(kind, content, row.lang))
        except Exception as e:  # noqa: BLE001
            rec.update(ok=False, error_class=type(e).__name__, error=str(e)[:600])
        rec.update(wall_s=round(time.time() - t0, 1), calls=state["calls"] - before, call_log=log)
        f.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        print(game, kind, "ok" if rec["ok"] else rec["error_class"], "calls", rec["calls"], "wall", rec["wall_s"], flush=True)
        if not rec["ok"] and rec["error_class"] in ("CallCap", "_Exhausted"):
            print("stopping:", rec["error"][:200])
            break
    print("wrapper calls", state["calls"], "503:", state["n503"], "HTTP attempts in ledger:", http_attempts())


if __name__ == "__main__":
    main()
