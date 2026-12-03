"""Dispute judge check (experiments/dispute.yaml): every dispute through the real ask path (rulesapp.qa.service.ask, live DB /
Qdrant, real models through the router, system mode) twice: dispute=True and the plain ask (baseline). Resumable: done
(id, mode) pairs in results.jsonl are skipped. Then a blind review list (modes shuffled, key in annotations/dispute_key.json).
The conversations it creates (client id below) are deleted at the end.

  python scripts/system_dispute_run.py run        # asks (skips done)
  python scripts/system_dispute_run.py review     # annotations/dispute_review.md + dispute_key.json
  python scripts/system_dispute_run.py score      # summary.md from annotations/dispute_labels.json"""
from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")
import yaml  # noqa: E402

OUT = ROOT / "runs" / "2026-11-21_dispute"
IT = "v2" if "--v2" in sys.argv else ""   # iteration 2 (amendment_1): dispute mode only, plain answers from iteration 1
OUT1 = OUT
if IT:
    OUT = ROOT / "runs" / "2026-11-21_dispute_v2"
CFG = ROOT / "experiments" / "dispute.yaml"
CLIENT = "00000000-0000-4000-8000-0000d15e0001"
ANN = ROOT / "annotations"
SEED = 20261121


def load_rows() -> list[dict]:
    def rd(d: Path) -> list[dict]:
        p = d / "results.jsonl"
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []
    if not IT:
        return rd(OUT)
    return rd(OUT) + [r for r in rd(OUT1) if r["mode"] == "plain"]


def run() -> None:
    from sqlalchemy import delete, select
    from sqlalchemy.orm import Session

    from ragrules import runmeta
    from rulesapp import models as m
    from rulesapp import schemas_api as S
    from rulesapp.db import get_engine
    from rulesapp.deps import make_router
    from rulesapp.qa import generation

    cfg = yaml.safe_load(CFG.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    if not (OUT / "config.yaml").exists():
        runmeta.write_config(OUT, {"experiment": "dispute", "config_file": str(CFG.relative_to(ROOT)),
                                   "prompt_version": generation.DISPUTE_PROMPT_VERSION, "mode": "system"})
    from rulesapp.qa import service
    done = {(r["id"], r["mode"]) for r in load_rows() if not r.get("error")}
    router = make_router()
    with Session(get_engine()) as db:
        games = {g.slug: g for g in db.scalars(select(m.Game))}
        for d in cfg["disputes"]:
            for mode in (("dispute",) if IT else ("dispute", "plain")):
                if (d["id"], mode) in done:
                    continue
                t0 = time.perf_counter()
                try:
                    r = service.ask(db, router, games[d["game"]].id, S.AskRequest(question=d["text"], dispute=mode == "dispute"),
                                    client_key=CLIENT)
                    row = {"id": d["id"], "mode": mode, "game": d["game"], "text": d["text"], "answer": r.answer,
                           "refusal": r.refusal, "dispute": r.dispute.model_dump() if r.dispute else None, "model": r.model,
                           "fallback_used": r.fallback_used, "latency_s": round(time.perf_counter() - t0, 2),
                           "citations": [{"page": c.page, "document_id": c.document_id, "quote": c.quote,
                                          "quote_translation": c.quote_translation} for c in r.citations],
                           "spans": [s.model_dump() for s in r.citation_spans]}
                except Exception as e:  # noqa: BLE001
                    db.rollback()
                    row = {"id": d["id"], "mode": mode, "game": d["game"], "error": f"{type(e).__name__}: {str(e)[:300]}"}
                with (OUT / "results.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
                print(d["id"], mode, "|", row.get("error") or f"{row['model']} {row['latency_s']}s verdict={row['dispute']}",
                      flush=True)
        ids = [c.id for c in db.scalars(select(m.Conversation).where(m.Conversation.client_id == CLIENT))]
        if ids:
            db.execute(delete(m.Conversation).where(m.Conversation.id.in_(ids)))
            db.commit()


def _marked(text: str, cits: list[dict], spans: list[dict]) -> str:
    out, last = [], 0
    for sp in sorted(spans, key=lambda s: s["end"]):
        out.append(text[last:sp["end"]])
        out.append("".join(f"[{i + 1}]" for i in sp["citation_indexes"]))
        last = sp["end"]
    out.append(text[last:])
    return "".join(out)


def review() -> None:
    rows = {(r["id"], r["mode"]): r for r in load_rows() if not r.get("error")}
    cfg = yaml.safe_load(CFG.read_text(encoding="utf-8"))
    items = [(d, rows[(d["id"], mo)]) for d in cfg["disputes"] for mo in ("dispute", "plain") if (d["id"], mo) in rows]
    random.Random(SEED + (2 if IT else 0)).shuffle(items)
    key, L = {}, ["# Dispute review (blind: mode hidden)", "",
                  "Label per item in annotations/dispute_labels.json: {n: {verdict_correct, clear_first, cited}} (yes/no).", ""]
    for n, (d, r) in enumerate(items, 1):
        key[n] = {"id": d["id"], "mode": r["mode"]}
        L += [f"## {n}. {d['game']}: {d['text']}", "", f"gold: {d['gold']}", "", _marked(r["answer"], r["citations"], r["spans"]), ""]
        for i, c in enumerate(r["citations"], 1):
            L.append(f"- [{i}] p.{c['page']}: {(c.get('quote_translation') or c['quote'])[:400]}")
        L.append("")
    (ANN / f"dispute{IT and '_' + IT}_review.md").write_text("\n".join(L), encoding="utf-8")
    (ANN / f"dispute{IT and '_' + IT}_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(items), "items")


def score() -> None:
    cfg = yaml.safe_load(CFG.read_text(encoding="utf-8"))
    gold = {d["id"]: d for d in cfg["disputes"]}
    key = json.loads((ANN / f"dispute{IT and '_' + IT}_key.json").read_text(encoding="utf-8"))
    labels = json.loads((ANN / f"dispute{IT and '_' + IT}_labels.json").read_text(encoding="utf-8"))
    rows = {(r["id"], r["mode"]): r for r in load_rows() if not r.get("error")}
    agg: dict = {}
    for n, lab in labels.items():
        k = key[n]
        if k["id"].startswith("X"):
            continue
        a = agg.setdefault(k["mode"], {"n": 0, "verdict_correct": 0, "clear_first": 0, "cited": 0})
        a["n"] += 1
        for f in ("verdict_correct", "clear_first", "cited"):
            a[f] += lab[f] == "yes"
    field_ok, field_n = 0, 0                     # automatic: the dispute field against gold (dispute mode)
    for (i, mo), r in rows.items():
        if mo != "dispute" or i.startswith("X"):
            continue
        field_n += 1
        g = gold[i]
        acc = {w: {v} | set(g.get("accept_other") or []) if v != "right" else {v} for w, v in g["gold"].items()}
        got = [p["verdict"] for p in (r.get("dispute") or {}).get("positions", [])]
        want = list(g["gold"].values())
        field_ok += len(got) == len(want) and all(gv in acc[w] for gv, w in zip(got, g["gold"]))
    lat = {mo: sorted(r["latency_s"] for (i, m_), r in rows.items() if m_ == mo) for mo in ("dispute", "plain")}
    L = ["# Dispute judge: summary", "", f"Protocol: experiments/dispute.yaml; labels: annotations/dispute_labels.json", "",
         "| mode | n | verdict correct | who-is-right first | deciding rule cited |", "|---|---|---|---|---|"]
    for mo in ("dispute", "plain"):
        a = agg.get(mo, {"n": 0, "verdict_correct": 0, "clear_first": 0, "cited": 0})
        L.append(f"| {mo} | {a['n']} | {a['verdict_correct']} | {a['clear_first']} | {a['cited']} |")
    L += ["", f"dispute field equal to gold (dispute mode, order of positions): {field_ok} of {field_n}", "",
          "median latency s: " + ", ".join(f"{mo} {v[len(v) // 2]}" for mo, v in lat.items() if v)]
    (OUT / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    {"run": run, "review": review, "score": score}[(([a for a in sys.argv[1:] if not a.startswith("--")] or ["run"])[0])]()
