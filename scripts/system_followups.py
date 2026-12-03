"""S2.4d: do follow-up questions still find their evidence after rewriting? (SPEC 6.2a)

15 dialogues (annotations/followups/followups.jsonl). For each dialogue three dense searches through the service
`rulesapp.qa.retrieval.retrieve` (scope = dialogue scope, budget 2500, whole chunks, bge-reranker-v2-m3):
  (a) reference: the gold `standalone` question;
  (b) rewritten: `service.rewrite_question` (the same function /ask uses; role service, system router, history =
      first_question + first_answer_short) applied to `followup`, then search by the result;
  (c) control: the raw `followup`, no rewriting.
Metric = share of dialogues whose context contains ALL evidence (ragrules.eval.retrieval, hit >= 80% quote words,
document and page must match). Target for (b): >= 13/15.
Documents are prepared in the isolated regression DB / collection of S2.6 (system_regression.prepare_documents).

  python scripts/system_followups.py --dry-run            # plan, no GPU / DB / LLM
  python scripts/system_followups.py                      # full run: 15 real service-model calls (~10k tokens)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app" / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

GOLD = ROOT / "annotations" / "followups" / "followups.jsonl"
TARGET = 13
BUDGET = 2500
VARIANTS = ("reference", "rewritten", "control")


# ------------------------------------------------------------------------------------------------ pure logic
def load_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def evidence_found(chunks, evidence) -> tuple[list, bool]:
    """(ranks per evidence item, all found). chunks: objects with document_id / pages / text."""
    from ragrules.eval.retrieval import all_recall_at_k, evidence_ranks
    ranks = evidence_ranks(list(chunks), list(evidence))
    return ranks, bool(all_recall_at_k(ranks, len(chunks) or 1)) if chunks else False


def summarize(rows: list[dict], target: int = TARGET) -> dict:
    """rows: one per dialogue with keys `<variant>_all` (bool). Counts per variant + target check for rewritten."""
    out = {"n": len(rows)}
    for v in VARIANTS:
        out[v] = sum(1 for r in rows if r.get(f"{v}_all"))
    out["target"] = target
    out["target_met"] = out["rewritten"] >= target
    out["rewrite_unchanged"] = sum(1 for r in rows if r.get("rewritten_question", "").strip() == r["followup"].strip())
    return out


def process_dialogue(d: dict, retrieve_fn, rewrite_fn) -> dict:
    """retrieve_fn(question, scope) -> result with .chunks; rewrite_fn(followup, pairs) -> str."""
    from ragrules.schemas import Evidence
    ev = [Evidence(**e) for e in d["evidence"]]
    rew = rewrite_fn(d["followup"], [(d["first_question"], d["first_answer_short"])])
    row = {"id": d["id"], "game": d["game"], "followup_type": d["followup_type"], "followup": d["followup"],
           "standalone": d["standalone"], "rewritten_question": rew, "n_evidence": len(ev)}
    for v, qtext in (("reference", d["standalone"]), ("rewritten", rew), ("control", d["followup"])):
        res = retrieve_fn(qtext, d["scope"])
        ranks, ok = evidence_found(res.chunks, ev)
        row[f"{v}_ranks"] = ranks
        row[f"{v}_all"] = ok
        row[f"{v}_chunks"] = [c.id for c in res.chunks]
    return row


def render(rows: list[dict], s: dict, run: str, note: str) -> str:
    yn = lambda b: "yes" if b else "no"
    L = ["# S2.4d follow-up rewriting check", "",
         f"Run `{run}`. {s['n']} dialogues, dense search, budget {BUDGET} tokens, scope from the dialogue. {note}", "",
         "| variant | all evidence in context |", "|---|---|",
         f"| (a) reference: gold standalone question | {s['reference']}/{s['n']} |",
         f"| (b) rewritten by the service model | {s['rewritten']}/{s['n']} |",
         f"| (c) control: raw follow-up | {s['control']}/{s['n']} |", "",
         f"**Target (b) >= {s['target']}/{s['n']}: {'MET' if s['target_met'] else 'NOT MET'}.** "
         f"Rewrite returned the follow-up unchanged in {s['rewrite_unchanged']} dialogues.", "",
         "| id | type | follow-up | rewritten question | (a) | (b) | (c) |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        esc = lambda t: t.replace("|", "\\|")
        L.append(f"| {r['id']} | {r['followup_type']} | {esc(r['followup'])} | {esc(r['rewritten_question'])} | "
                 f"{yn(r['reference_all'])} | {yn(r['rewritten_all'])} | {yn(r['control_all'])} |")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------------------------------------ main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=f"runs/{dt.date.today().isoformat()}_s2_followups")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    dialogs = load_jsonl(GOLD)
    docs = sorted({x for d in dialogs for x in d["scope"]})
    if a.dry_run:
        print(f"{len(dialogs)} dialogues, {len(docs)} documents: {docs}")
        print(f"3 dense searches each (reference / rewritten / control) + {len(dialogs)} rewrite calls "
              f"(role service, system router, <=700 tokens each); target rewritten >= {TARGET}/{len(dialogs)}.")
        return 0

    import system_regression as sr
    from rulesapp.deps import make_router
    from rulesapp.models import Game
    from rulesapp.qa import retrieval as rv
    from rulesapp.qa.service import rewrite_question
    from rulesapp.seed import slugify
    from ragrules.runmeta import write_config

    out.mkdir(parents=True, exist_ok=True)
    cfg = {"stage": "S2.4d", "gold": str(GOLD.relative_to(ROOT)), "budget_tokens": BUDGET, "mode": "dense",
           "regression_db": sr.REG_DB, "qdrant_collection": sr.COLLECTION, "method": sr.METHOD, "target": TARGET,
           "router": "rulesapp.deps.make_router (system limits, mode system)", "device": a.device}
    write_config(out, cfg, seed=0, extra_packages=["qdrant-client", "sentence-transformers", "torch"])
    factory, _ = sr.open_regression_session()
    sr.prepare_documents(factory, docs)
    router = make_router()
    state = out / "results.jsonl"
    done = {r["id"]: r for r in load_jsonl(state)}
    with factory() as s:
        gids = {g.slug: g.id for g in s.query(Game)}
        for d in dialogs:
            if d["id"] in done:
                continue
            gid = gids[slugify(d["game"])]

            def retrieve_fn(q, scope, gid=gid):
                return rv.retrieve(s, gid, [], q, mode="dense", budget_tokens=BUDGET, method=sr.METHOD,
                                   collection=sr.COLLECTION, scope=scope)
            row = process_dialogue(d, retrieve_fn, lambda q, pairs: rewrite_question(router, q, pairs))
            sr.append_jsonl(state, row)
            done[d["id"]] = row
            print(f"{d['id']}: a={row['reference_all']} b={row['rewritten_all']} c={row['control_all']} "
                  f"| {row['rewritten_question']}", flush=True)
    rows = [done[d["id"]] for d in dialogs]
    summ = summarize(rows)
    text = render(rows, summ, out.name, "Documents prepared in the isolated regression DB / collection of S2.6.")
    (out / "summary.md").write_text(text, encoding="utf-8")
    rp = ROOT / "reports" / "system" / "s2_followups.md"
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(text, encoding="utf-8")
    print(json.dumps(summ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
