"""Routing check (NO LLM): old word-pattern rules vs the new meaning-based routing (qa.routing) on
annotations/questions/routing_check.jsonl (hand-written, disjoint from the routing prototypes).

  python scripts/system_routing_check.py [--out reports/system/routing_check.md]
Needs the GPU bge-m3 embedder (the app's own); no keys, no LLM. Old rules: general = is_general_question; seq =
is_sequence_question (split to setup / turn by sections.question_kind only for this table; the app used one 'seq' flag)."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "app" / "backend"))
os.environ["RULESAPP_LLM"] = "fake"

CLASSES = ("general", "setup", "turn", "terms", "specific")
DATA = ROOT / "annotations" / "questions" / "routing_check.jsonl"


def old_class(q: str) -> str:
    from rulesapp.qa import general, sections
    if general.is_general_question(q):
        return "general"
    if sections.is_sequence_question(q):
        return "turn" if sections.question_kind(q) == sections.KIND_TURN else "setup"
    return "specific"


def confusion(rows, key):
    M = {a: {b: 0 for b in CLASSES} for a in CLASSES}
    for r in rows:
        M[r["label"]][r[key]] += 1
    return M


def metrics(M) -> dict:
    out = {}
    for c in CLASSES:
        tp = M[c][c]
        n = sum(M[c].values())
        pred = sum(M[a][c] for a in CLASSES)
        out[c] = {"recall": tp / n if n else 0.0, "precision": tp / pred if pred else 0.0, "n": n}
    tot = sum(sum(v.values()) for v in M.values())
    out["accuracy"] = sum(M[c][c] for c in CLASSES) / tot
    seq_n = sum(sum(M[c].values()) for c in ("setup", "turn"))
    out["seq_recall"] = sum(M[a][b] for a in ("setup", "turn") for b in ("setup", "turn")) / seq_n   # setup or turn, either
    return out


def table(M) -> list[str]:
    L = ["| true \\ predicted | " + " | ".join(CLASSES) + " |", "|---|" + "---|" * len(CLASSES)]
    L += [f"| **{a}** | " + " | ".join(str(M[a][b]) for b in CLASSES) + " |" for a in CLASSES]
    return L


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="reports/system/routing_check.md")
    a = ap.parse_args()
    from rulesapp.ingest import indexer
    from rulesapp.qa import routing
    embed = indexer.get_encoder()
    rows = [json.loads(x) for x in DATA.read_text(encoding="utf-8").splitlines() if x.strip()]
    for r in rows:
        r["old"] = old_class(r["text"])
        d = routing.classify_detail(r["text"], embed)
        r["new"], r["src"], r["scores"] = d["class"], d["source"], d["scores"]
    mo, mn = confusion(rows, "old"), confusion(rows, "new")
    to, tn = metrics(mo), metrics(mn)
    # protos disjointness
    protos = {p.strip().lower() for v in routing.PROTOTYPES.values() for p in v}
    overlap = [r["id"] for r in rows if r["text"].strip().lower() in protos]
    L = ["# Routing check (no LLM)", "",
         f"Set: `annotations/questions/routing_check.jsonl`, {len(rows)} questions written by hand "
         f"({', '.join(f'{c} {sum(r['label'] == c for r in rows)}' for c in CLASSES)}); "
         f"uk/en/pl, chatty, typos, no question mark, hard negatives (specific questions that mention start / turn / rules). "
         f"Prototypes of `qa/routing.py` were written separately and NOT tuned on this set (exact overlap with prototypes: "
         f"{len(overlap)}). Thresholds (MIN_SIM {routing.MIN_SIM}, MARGIN {routing.MARGIN}, STRONG_MARGIN {routing.STRONG_MARGIN}) "
         f"were fixed before the first run. Honest note: after the first run (accuracy 0.896) the number / counting / condition guard "
         f"was widened from 'embedding says specific' to 'specific, setup or turn' and the bare word 'when' was removed from it "
         f"(rules, not prototypes; the set is therefore not a clean hold-out for those two rules).", "",
         "## Accuracy and recall", "", "| | old rules | new routing |", "|---|---|---|",
         f"| accuracy | {to['accuracy']:.2f} | {tn['accuracy']:.2f} |"]
    for c in CLASSES:
        L.append(f"| recall {c} | {to[c]['recall']:.2f} | {tn[c]['recall']:.2f} |")
    for c in CLASSES:
        L.append(f"| precision {c} | {to[c]['precision']:.2f} | {tn[c]['precision']:.2f} |")
    L.append(f"| recall setup-or-turn (either) | {to['seq_recall']:.2f} | {tn['seq_recall']:.2f} |")
    L += ["", "## Confusion, old rules", ""] + table(mo) + ["", "## Confusion, new routing", ""] + table(mn)
    L += ["", "## Errors of the new routing", "", "| id | true | new | old | source | text |", "|---|---|---|---|---|---|"]
    for r in rows:
        if r["new"] != r["label"]:
            L.append(f"| {r['id']} | {r['label']} | {r['new']} | {r['old']} | {r['src']} | {r['text']} |")
    L += ["", "## Errors of the old rules", "", "| id | true | old | text |", "|---|---|---|---|"]
    for r in rows:
        if r["old"] != r["label"]:
            L.append(f"| {r['id']} | {r['label']} | {r['old']} | {r['text']} |")
    out = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"accuracy old {to['accuracy']:.3f} new {tn['accuracy']:.3f}")
    for c in CLASSES:
        print(c, f"recall old {to[c]['recall']:.2f} new {tn[c]['recall']:.2f}; precision old {to[c]['precision']:.2f} new {tn[c]['precision']:.2f}")
    print(f"setup-or-turn recall old {to['seq_recall']:.2f} new {tn['seq_recall']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
