"""Dispute auto-detection check (experiments/dispute.yaml amendment_2): the real planner call (qa/planner.plan, system router)
on dispute texts (positives) and ordinary questions (negatives); no answers are generated.
Output: runs/2026-11-21_dispute_detect/{results.jsonl,summary.md,config.yaml}.

  python scripts/system_dispute_detect.py"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")
import yaml  # noqa: E402

OUT = ROOT / "runs" / "2026-11-21_dispute_detect"
CFG = ROOT / "experiments" / "dispute.yaml"
QD = ROOT / "annotations" / "questions" / "quality_demo.jsonl"


def main() -> None:
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from ragrules import runmeta
    from rulesapp import models as m
    from rulesapp.db import get_engine
    from rulesapp.deps import make_router
    from rulesapp.qa import planner

    cfg = yaml.safe_load(CFG.read_text(encoding="utf-8"))
    items = [(d["game"], d["text"], True, d["id"]) for d in cfg["disputes"]]
    items += [(g, t, True, f"E{i}") for i, (g, t) in enumerate(cfg["amendment_2"]["extra_positives"], 1)]
    for x in (json.loads(l) for l in QD.read_text(encoding="utf-8").splitlines() if l.strip()):
        items.append((x["game"], x["text"], False, x["id"]))
    items += [(g, t, False, f"N{i}") for i, (g, t) in enumerate(cfg["amendment_2"]["near_miss_negatives"], 1)]
    OUT.mkdir(parents=True, exist_ok=True)
    runmeta.write_config(OUT, {"experiment": "dispute_detect", "config_file": str(CFG.relative_to(ROOT)), "mode": "system"})
    router = make_router()
    rows = []
    with Session(get_engine()) as db:
        games = list(db.scalars(select(m.Game)))

        def find(name: str) -> m.Game:
            n = name.lower()
            return next(g for g in games if g.slug == n or g.title.lower() == n or n in g.title.lower() or g.slug in n)
        for game, text, pos, iid in items:
            g = find(game)
            gd = list(db.execute(select(m.GameDocument.document_id, m.Document.title, m.GameDocument.role, m.Document.language)
                                 .join(m.Document, m.Document.id == m.GameDocument.document_id)
                                 .where(m.GameDocument.game_id == g.id)))
            p = planner.plan(router, text, [], g.title, [r[3] for r in gd], [(r[0], r[1], r[2].value) for r in gd])
            got = getattr(p, "dispute", None)
            rows.append({"id": iid, "game": g.slug, "text": text, "positive": pos, "dispute": got,
                         "failure": getattr(p, "reason", None)})
            print(iid, pos, got, flush=True)
    (OUT / "results.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    tp = sum(r["positive"] and r["dispute"] is True for r in rows)
    fp = [r["id"] for r in rows if not r["positive"] and r["dispute"] is True]
    fn = [r["id"] for r in rows if r["positive"] and r["dispute"] is not True]
    npos, nneg = sum(r["positive"] for r in rows), sum(not r["positive"] for r in rows)
    fails = [r["id"] for r in rows if r["failure"]]
    L = ["# Dispute auto-detection (planner field)", "", "Protocol: experiments/dispute.yaml amendment_2", "",
         f"- recall: {tp} of {npos} (missed: {fn or 'none'})", f"- false positives: {len(fp)} of {nneg} ({fp or 'none'})",
         f"- planner failures: {fails or 'none'}"]
    (OUT / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
