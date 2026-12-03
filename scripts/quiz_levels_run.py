"""Quiz levels experiment (experiments/quiz_levels.yaml): build the app-quiz-v7 question banks per level with the product
code (experiment router, hard call cap), then write a blind review list of v6 (stored) + v7 questions.

  python scripts/quiz_levels_run.py build wingspan pandemic ark-nova      # -> runs/<date>_quiz_levels/build_<game>_<level>.json
  python scripts/quiz_levels_run.py review wingspan pandemic ark-nova     # -> annotations/quiz_levels_review.md + _key.json
  python scripts/quiz_levels_run.py score                                 # labels + key -> runs/.../summary.md
The DB is only read (no content rows are written)."""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app" / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
import system_quiz_robustness as qr  # noqa: E402

OUT = ROOT / "runs" / f"{date.today().isoformat()}_quiz_levels"
qr.OUT = OUT
qr.ROUTER_CACHE = ROOT / "cache" / "quiz_levels"
qr.MAX_CALLS = 60
REVIEW = ROOT / "annotations" / "quiz_levels_review.md"
KEY = ROOT / "annotations" / "quiz_levels_key.json"
LABELS = ROOT / "annotations" / "quiz_levels_labels.json"


def cmd_build(games: list[str], lang: str, levels: list[str]) -> None:
    from sqlalchemy.orm import Session
    import rulesapp.jobs  # noqa: F401
    from rulesapp.db import get_engine
    from rulesapp.content import quality, quiz
    from ragrules import runmeta
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = OUT / "config.yaml"
    if not cfg.exists():
        runmeta.write_config(OUT, {"experiment": "experiments/quiz_levels.yaml", "prompt_version": quiz.PROMPT_VERSION,
                                   "games": games, "levels": levels, "lang": lang})
    state = {"calls": 0, "n503": 0}
    for key in games:
        for level in levels:
            log: list = []
            router = qr.make_router(log, state)
            with Session(get_engine(), expire_on_commit=False) as sess:
                game = qr.find_game(sess, key)
                f = OUT / f"build_{game.slug}_{level}.json"
                if f.exists():
                    print("skip (exists)", f.name)
                    continue
                rec = {"game": game.slug, "game_id": game.id, "lang": lang, "level": level}
                before, t0 = state["calls"], time.time()
                try:
                    content, g, scope = quiz.generate_quiz(sess, router, game.id, [], lang, level=level)
                    corpus = qr.corpus_of(sess, scope)
                    complete, n = quality.assess("quiz", content, lang, corpus, game.title)
                    rec.update(ok=True, complete=complete, questions=n, model=g.model, info=g.info,
                               content=content.model_dump())
                except Exception as e:  # noqa: BLE001
                    rec.update(ok=False, error_class=type(e).__name__, error=str(e)[:500])
                rec.update(wall_s=round(time.time() - t0, 1), router_calls=state["calls"] - before, call_log=log)
                f.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
                print(game.slug, level, "ok" if rec["ok"] else rec["error_class"], "questions", rec.get("questions"),
                      "calls", rec["router_calls"], "wall", rec["wall_s"], flush=True)
                if not rec["ok"] and rec["error_class"] in ("CallCap", "_Exhausted"):
                    print("stopping:", rec["error"][:200])
                    print("real attempts:", qr.attempts())
                    return
    print("router calls:", state["calls"], "| 503:", state["n503"], "| real HTTP attempts:", qr.attempts())


def v6_rows(sess, game_id: int, lang: str):
    from sqlalchemy import select
    from rulesapp import models as m
    rows = list(sess.scalars(select(m.Content).where(m.Content.game_id == game_id, m.Content.kind == m.ContentKind.quiz,
                                                     m.Content.lang == lang, m.Content.prompt_version == "app-quiz-v6")
                             .order_by(m.Content.id.desc())))
    return rows[0] if rows else None


def cmd_review(games: list[str], lang: str) -> None:
    from sqlalchemy.orm import Session
    from rulesapp.db import get_engine
    items = []
    with Session(get_engine()) as sess:
        for key in games:
            game = qr.find_game(sess, key)
            row = v6_rows(sess, game.id, lang)
            for q in ((row.json or {}).get("questions") or []) if row else []:
                items.append({"game": game.slug, "source": "v6", "level": None, **q})
            for f in sorted(OUT.glob(f"build_{game.slug}_*.json")):
                rec = json.loads(f.read_text(encoding="utf-8"))
                for q in ((rec.get("content") or {}).get("questions") or []):
                    items.append({"game": game.slug, "source": "v7", "level": rec["level"], **q})
    random.Random(20261119).shuffle(items)
    lines = ["# Quiz levels — blind review list", "",
             "Per item label: correct y/n; understanding recall/apply/edge; distractors 1-3; language ok/awkward.",
             "Source and level are in quiz_levels_key.json (open only after labelling).", ""]
    key = {}
    for i, q in enumerate(items, 1):
        key[str(i)] = {"game": q["game"], "source": q["source"], "level": q["level"]}
        lines.append(f"## {i}. ({q['game']})")
        lines.append(q["question"])
        for j, o in enumerate(q["options"]):
            lines.append(f"- {'**[x]**' if j == q['correct_index'] else '[ ]'} {o}")
        lines.append(f"Пояснення: {q.get('explanation') or '—'}")
        lines.append(f"Цитата (с. {q['page']}): {q['quote']}")
        lines.append("")
    REVIEW.write_text("\n".join(lines), encoding="utf-8")
    KEY.write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(len(items), "items ->", REVIEW.name)


def cmd_score() -> None:
    import collections
    key = json.loads(KEY.read_text(encoding="utf-8"))
    lab = json.loads(LABELS.read_text(encoding="utf-8"))
    groups: dict[str, list] = collections.defaultdict(list)
    for i, l in lab.items():
        k = key[i]
        groups[k["source"] if k["source"] == "v6" else f"v7_{k['level']}"].append(l)
        if k["source"] == "v7":
            groups["v7_all"].append(l)
            if k["level"] in ("standard", "expert"):
                groups["v7_standard+expert"].append(l)
    out = ["# Quiz levels — blind review summary", "", "| group | n | correct | non-recall | edge | distractors (mean 1-3) | awkward |",
           "|---|---|---|---|---|---|---|"]
    res = {}
    for g in ["v6", "v7_all", "v7_basic", "v7_standard", "v7_expert", "v7_standard+expert"]:
        ls = groups.get(g, [])
        if not ls:
            continue
        n = len(ls)
        r = dict(n=n, correct=sum(l["correct"] for l in ls) / n, nonrecall=sum(l["understanding"] != "recall" for l in ls) / n,
                 edge=sum(l["understanding"] == "edge" for l in ls) / n, distractors=sum(l["distractors"] for l in ls) / n,
                 awkward=sum(l["language"] != "ok" for l in ls) / n)
        res[g] = r
        out.append(f"| {g} | {n} | {r['correct']:.0%} | {r['nonrecall']:.0%} | {r['edge']:.0%} | {r['distractors']:.2f} | {r['awkward']:.0%} |")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "review_scores.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print("\n".join(out))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["build", "review", "score"])
    ap.add_argument("games", nargs="*")
    ap.add_argument("--lang", default="uk")
    ap.add_argument("--levels", default="basic,standard,expert")
    a = ap.parse_args()
    from dotenv import load_dotenv
    load_dotenv()
    if a.cmd == "build":
        cmd_build(a.games, a.lang, a.levels.split(","))
    elif a.cmd == "review":
        cmd_review(a.games, a.lang)
    else:
        cmd_score()


if __name__ == "__main__":
    main()
