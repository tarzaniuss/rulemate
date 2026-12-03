"""Planner type accuracy against annotations/questions/routing_check.jsonl (96 questions: general/setup/turn/specific).

  python scripts/system_planner_route_check.py [--game catan] [--limit N] [--max-calls 96] [--out runs/<date>_planner_route_check]

REAL LLM CALLS (service role, system router, cached on disk): one planner call per question, <= --max-calls, 0 for
cached ones. Run only when told. Planner type "term" counts as "specific" (the check set has no term class). Each
question is planned alone (no history) with the documents of --game. No retrieval, no GPU. Out: config.yaml,
results.jsonl, summary.md (accuracy, confusion matrix, failures/fallbacks, token use)."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "app" / "backend"))
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

QUESTIONS = ROOT / "annotations" / "questions" / "routing_check.jsonl"
CLASSES = ("general", "setup", "turn", "specific")


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def summarize(rows: list[dict], calls: int, cached: int) -> str:
    ok = [r for r in rows if not r["fallback"]]
    acc = sum(r["predicted"] == r["label"] for r in ok)
    L = ["# Planner type check (routing_check.jsonl)", "",
         f"- questions: {len(rows)}; planned: {len(ok)}; fallbacks (invalid output / limit): {len(rows) - len(ok)}",
         f"- real LLM calls: {calls}; from cache: {cached}",
         f"- type accuracy over planned questions: {acc}/{len(ok)}" + (f" ({100 * acc / len(ok):.0f}%)" if ok else ""),
         f"- accuracy counting fallbacks as wrong: {acc}/{len(rows)}" + (f" ({100 * acc / len(rows):.0f}%)" if rows else ""),
         f"- prompt tokens (real calls): mean {_mean([r['tokens'].get('prompt', 0) for r in ok if not r['cached']]):.0f}; "
         f"estimated request mean {_mean([r['tokens'].get('est_prompt', 0) for r in ok]):.0f}",
         "", "## Confusion (rows = label, columns = planner type; term -> specific)", "",
         "| label | " + " | ".join(CLASSES) + " |", "|---|" + "---|" * len(CLASSES)]
    for lab in CLASSES:
        L.append(f"| {lab} | " + " | ".join(str(sum(r["label"] == lab and r["predicted"] == c for r in ok)) for c in CLASSES) + " |")
    L += ["", "## Per label", ""]
    for lab in CLASSES:
        rs = [r for r in ok if r["label"] == lab]
        L.append(f"- {lab}: {sum(r['predicted'] == lab for r in rs)}/{len(rs)}")
    L += ["", "## Errors", ""]
    bad = [r for r in rows if r["fallback"] or r["predicted"] != r["label"]]
    L += [f"- {r['id']} label={r['label']} planner={r['predicted'] or 'FALLBACK ' + str(r.get('reason'))}: {r['text']}" for r in bad] or ["- none"]
    return "\n".join(L) + "\n"


def _mean(v):
    return sum(v) / len(v) if v else 0.0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=f"runs/{dt.date.today().isoformat()}_planner_route_check")
    ap.add_argument("--game", default="catan", help="slug of the library game whose documents the planner sees")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--max-calls", type=int, default=96)
    a = ap.parse_args(argv)
    out = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    from sqlalchemy.orm import Session
    from rulesapp.db import get_engine
    from rulesapp.deps import make_router
    from rulesapp.models import Game
    from rulesapp.qa import planner
    db = Session(get_engine())
    game = db.query(Game).filter(Game.slug == a.game).first()
    if game is None:
        print(f"game {a.game!r} not in the library")
        return 2
    langs, docs = planner.game_context(db, game)
    router = make_router()
    rows, calls, cached = [], 0, 0
    for q in load_jsonl(QUESTIONS)[: a.limit]:
        if calls >= a.max_calls:
            print("call limit reached, stopping")
            break
        got = planner.plan(router, q["text"], [], game.title, langs, docs)
        d = got.to_dict()
        if not d["fallback"]:
            calls += 0 if got.cached else 1
            cached += 1 if got.cached else 0
        else:
            calls += 0 if d["reason"] in ("request_too_large",) else 1
        pred = None if d["fallback"] else ("specific" if got.type == "term" else got.type)
        rows.append({"id": q["id"], "label": q["label"], "text": q["text"], "predicted": pred, "fallback": d["fallback"],
                     "reason": d.get("reason"), "cached": d.get("cached", False), "tokens": d.get("tokens", {}),
                     "plan": None if d["fallback"] else {k: d[k] for k in ("standalone_question", "type", "term", "queries", "documents")}})
        print(q["id"], q["label"], pred, flush=True)
    (out / "results.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    (out / "summary.md").write_text(summarize(rows, calls, cached), encoding="utf-8")
    from ragrules.runmeta import write_config
    write_config(out, {"questions": str(QUESTIONS.relative_to(ROOT)), "game": a.game, "llm_calls": calls,
                       "cached": cached, "role": planner.ROLE, "max_completion": planner.MAX_COMPLETION}, seed=0)
    print(f"{len(rows)} rows, {calls} real calls -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
