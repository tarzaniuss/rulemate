"""Context check for setup / turn questions (NO LLM, RULESAPP_LLM=fake): for every library game with documents, 3
phrasings x (planner-like plan | no plan = routing path) -> pages / sections / first 80 chars of the selected context.
'Truth' = pages of the base document where a LINE of the page text is a setup (turn) heading (independent of
section_path and of the seeding code); '+' = the context holds a chunk on a truth page. Out: reports/system/setup_context_check.md
  python scripts/setup_context_check.py [--out reports/system/setup_context_check.md]"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "app" / "backend"))
os.environ["RULESAPP_LLM"] = "fake"

PHR = {"setup": ["як почати гру / перші кроки: покроково розпиши, як почати гру", "how do I set up the game",
                 "розпиши підготовку покроково"],
       "turn": ["що робити у свій хід", "what do I do on my turn", "розпиши, з чого складається хід гравця"]}
HEAD = {"setup": re.compile(r"^\W*(game\s+)?(set\s*-?\s*up|setting\s+up|preparation|getting\s+started|before\s+(you\s+)?(play|start)|"
                            r"підготовка|przygotowanie)\b", re.I),
        "turn": re.compile(r"^\W*(a\s+|your\s+|the\s+|player\s+)?(turn|game\s*play|round|phases?|how\s+to\s+play|on\s+your\s+turn|"
                           r"playing\s+the\s+game|sequence\s+of\s+play)\b", re.I)}


# Pages read by hand from the chunk text in the DB (the heading oracle below is noisy: mis-parsed sections, spaced titles)
MANUAL = {
    "catan": {"setup": {3, 4}, "turn": {4, 5}}, "dominion": {"setup": {4, 5}, "turn": {6, 7, 8}},
    "pandemic": {"setup": {2, 3}, "turn": {3, 4, 5}}, "carcassonne": {"setup": {2}, "turn": {3}},
    "wingspan": {"setup": {2, 3}, "turn": {4, 5}}, "the-witcher-old-world": {"setup": {7, 8}, "turn": {12, 13}},
    "game-of-thrones-hbo": {"setup": {6}, "turn": {8, 9}}, "scythe": {"setup": {6, 7, 8, 9}, "turn": set(range(10, 20))},
    "terraforming-mars": {"setup": {7}, "turn": {8, 9}}, "ark-nova": {"setup": {3, 4}, "turn": {5}},
}


def truth_pages(db, doc, kind):
    if doc in MANUAL:
        return MANUAL[doc][kind]
    if "uno" in doc:
        return set()          # garbled text layer: nothing to find
    from sqlalchemy import select
    from rulesapp import models as m
    pages = set()
    for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc, m.Chunk.method == "structural")):
        lines = [ln.strip() for ln in c.text.splitlines() if ln.strip()]
        if any(len(ln) <= 50 and HEAD[kind].search(ln) and not re.search(r"\.{4,}|\.\s\.\s\.", ln) for ln in lines[:60]):
            pages |= set(c.pages)
    return pages


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="reports/system/setup_context_check.md")
    a = ap.parse_args()
    from sqlalchemy.orm import Session
    from rulesapp import models as m
    from rulesapp.db import get_engine
    from rulesapp.ingest import indexer
    from rulesapp.qa import planner, retrieval, service
    db = Session(get_engine())
    embed, rerank = indexer.get_encoder(), retrieval.default_rerank()
    L = ["# Setup / turn context check (no LLM)", "",
         "Per game: base document, 3 phrasings, planner-like plan (type + generic queries) and no plan (routing path). "
         "Truth = pages read by hand from the chunk text of the base document (MANUAL in the script; UNO has a garbled text layer, no truth). '+' = context holds a "
         "chunk on a truth page; '-' = not; 'n/a' = no heading found.", ""]
    tot = {}
    for g in db.query(m.Game).order_by(m.Game.id):
        if not g.base_document_id or not g.documents:
            continue
        base = g.base_document_id
        L += [f"## {g.title} (base `{base}`)", ""]
        for kind in ("setup", "turn"):
            tp = truth_pages(db, base, kind)
            L += [f"### {kind}: truth pages {sorted(tp) or 'n/a'}", ""]
            for q in PHR[kind]:
                for with_plan in (True, False):
                    plan = None
                    if with_plan:
                        qs = ([f"{g.title} setup guide", f"{g.title} preparation steps", f"як підготувати {g.title} до гри"] if kind == "setup"
                              else [f"{g.title} turn structure", f"{g.title} player turn actions", f"що робити у свій хід {g.title}"])
                        plan = planner.Plan(standalone_question=q, type=kind, term=None, queries=qs, documents=[base])
                    lang = "uk" if re.search(r"[а-яіїє]", q) else "en"
                    sel = service.select_context(db, None, g, q, q, [], lang, embed=embed, rerank=rerank, bridge=False,
                                                 route_embed=embed, plan=plan)
                    got = {p for c in sel.res.chunks if c.document_id == base for p in c.pages}
                    mark = "n/a" if not tp else ("+" if got & tp else "-")
                    tot.setdefault((kind, with_plan), []).append(mark)
                    rd = sel.route_detail or {}
                    L += [f"- **{mark}** `{'plan' if with_plan else 'routing'}` \"{q}\" -> route `{sel.route}`, "
                          f"general={sel.is_general}, seeds={len(rd.get('seeds', []))}, setup_missing={rd.get('setup_missing', False)}"]
                    for c in sorted(sel.res.chunks, key=lambda c: (c.document_id != base, min(c.pages))):
                        L.append(f"  - {c.document_id} p.{','.join(map(str, c.pages))} `{(c.section_path or '')[:50]}` "
                                 f"{' '.join(c.text.split())[:80]}")
            L.append("")
    L += ["## Totals", "", "| kind | path | + | - | n/a |", "|---|---|---|---|---|"]
    for (kind, wp), v in sorted(tot.items()):
        L.append(f"| {kind} | {'plan' if wp else 'routing'} | {v.count('+')} | {v.count('-')} | {v.count('n/a')} |")
    p = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    p.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[-12:]))


if __name__ == "__main__":
    main()
