"""Follow-up chips check (experiments/followups.yaml): suggestions for the 12 newest non-refusal answers (4 per game),
the first suggestion of each asked through the real ask path in a new conversation; a blind review sheet.

  python scripts/system_followups_run.py run      -> runs/2026-11-21_followups/{results.jsonl,config.yaml}, review sheet
  python scripts/system_followups_run.py score    -> summary.md (needs annotations/followups_labels.json)"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

OUT = ROOT / "runs" / "2026-11-21_followups"
CFG = ROOT / "experiments" / "followups.yaml"
GAMES = ("carcassonne", "wingspan", "ark-nova")
PER_GAME = 4
REVIEW = ROOT / "annotations" / "followups_review.md"
KEY = ROOT / "annotations" / "followups_key.json"
LABELS = ROOT / "annotations" / "followups_labels.json"


def run() -> None:
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from ragrules import runmeta
    from rulesapp import models as m
    from rulesapp import schemas_api as S
    from rulesapp.db import get_engine
    from rulesapp.deps import make_router
    from rulesapp.qa import followups, service

    OUT.mkdir(parents=True, exist_ok=True)
    runmeta.write_config(OUT, {"experiment": "followups", "config_file": str(CFG.relative_to(ROOT)), "mode": "system",
                               "prompt_version": followups.PROMPT_VERSION})
    router = make_router()
    rows = []
    with Session(get_engine()) as db:
        for slug in GAMES:
            g = db.scalars(select(m.Game).where(m.Game.slug == slug)).one()
            msgs = db.scalars(select(m.Message).join(m.Conversation).where(
                m.Conversation.game_id == g.id, m.Message.role == m.MessageRole.assistant).order_by(m.Message.id.desc()))
            picked = [x for x in msgs if not (x.answer_json or {}).get("refusal") and (x.text or "").strip()
                      and (x.answer_json or {}).get("citations")][:PER_GAME]
            for x in picked:
                q = followups._context(db, x)[1]
                sug = followups.suggest(db, router, x.id) or []
                asked = None
                if sug:
                    r = service.ask(db, router, g.id, S.AskRequest(question=sug[0]))
                    asked = {"question": sug[0], "refusal": r.refusal, "answer": r.answer,
                             "citations": [{"page": c.page, "quote": c.quote[:200]} for c in r.citations]}
                rows.append({"message_id": x.id, "game": slug, "question": q, "answer": x.text, "followups": sug,
                             "asked": asked})
                print(x.id, slug, len(sug), asked and asked["refusal"], flush=True)
    (OUT / "results.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    # blind sheet: every suggestion with its exchange, in random order, no sign of which one was asked
    items = [(r["message_id"], i, r) for r in rows for i in range(len(r["followups"]))]
    random.Random(7).shuffle(items)
    L, key = ["# Follow-up chips: blind review", "",
              "Per item: relevant (follows from this exchange), new (not already answered), language (clean Ukrainian).", ""], []
    for n, (mid, i, r) in enumerate(items, 1):
        key.append({"item": n, "message_id": mid, "index": i})
        L += [f"## {n}", f"**Q:** {r['question']}", "", f"**A:** {r['answer']}", "", f"**Suggestion:** {r['followups'][i]}", ""]
    REVIEW.write_text("\n".join(L), encoding="utf-8")
    KEY.write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")


def score() -> None:
    rows = [json.loads(x) for x in (OUT / "results.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    key = {k["item"]: k for k in json.loads(KEY.read_text(encoding="utf-8"))}
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    n_sug = len(key)
    tot = {f: sum(1 for it, lab in labels.items() if lab.get(f)) for f in ("relevant", "new", "language")}
    valid = sum(1 for r in rows if len(r["followups"]) == 3)
    answerable = sum(1 for r in rows if r["asked"] and not r["asked"]["refusal"])
    L = ["# Follow-up chips (experiments/followups.yaml)", "",
         f"- answers: {len(rows)}; valid (3 questions): {valid} of {len(rows)}",
         f"- answerable (first suggestion asked, no refusal): {answerable} of {len(rows)}",
         f"- blind review of {n_sug} suggestions: relevant {tot['relevant']}, new {tot['new']}, language {tot['language']}",
         "", "Adoption: valid >= 11/12, answerable >= 10/12, relevant >= 30/36, new >= 30/36, language >= 33/36"]
    (OUT / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    {"run": run, "score": score}[sys.argv[1] if len(sys.argv) > 1 else "run"]()
