"""'Explain the game terms' context check (NO LLM, retrieval only): which chunks reach the model for the question
"поясни мені ігрові терміни" in several games, at the 6000-token cap (Groq/local) and the 16000-token cap (Gemini).

  python scripts/system_terms_overview_context.py [--games wingspan catan ark-nova] [--out reports/system/terms_overview_context.md]
Context = qa.service.select_context (same code as the app); labels from qa.general.terms_seed_plan with the same budget."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "app" / "backend"))
os.environ["RULESAPP_LLM"] = "fake"
from dotenv import load_dotenv  # noqa: E402
load_dotenv(ROOT / ".env")

QUESTION = "поясни мені ігрові терміни"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--games", nargs="+", default=["wingspan", "catan", "game-of-thrones-hbo", "ark-nova"])
    ap.add_argument("--out", default="reports/system/terms_overview_context.md")
    a = ap.parse_args()
    from sqlalchemy.orm import Session
    from ragrules.corpus.inspect import detect_language
    from rulesapp import models as m
    from rulesapp.db import get_engine
    from rulesapp.ingest import indexer
    from rulesapp.qa import generation, general, service, terms
    db = Session(get_engine())
    games = {g.slug: g for g in db.query(m.Game)}
    embed = indexer.get_encoder()
    lang = detect_language(QUESTION)
    L = ["# Terms-overview context (no LLM)", "",
         f"Question: `{QUESTION}`. Script `scripts/system_terms_overview_context.py`, code of `qa.service.select_context` "
         f"(retrieval only, no model call). Budget = tokens left for fragments in the answer request "
         f"(`generation.context_budget`, mode `terms`); the context is further capped by {general.TERMS_CONTEXT_MAX} tokens and "
         f"{int(general.TERMS_DOC_SHARE * 100)}% of the document. Labels: glossary / setup / turn / definitions / appendix.", ""]
    for slug in a.games:
        g = games.get(slug) or next((v for k, v in games.items() if slug.replace("-", "") in k.replace("-", "")), None)
        L += [f"## {slug}", ""]
        if g is None:
            L += ["(game not in library)", ""]
            continue
        base = db.get(m.Document, g.base_document_id)
        n_chunks = db.query(m.Chunk).filter(m.Chunk.document_id == g.base_document_id, m.Chunk.method == "structural").count()
        L += [f"Base document `{g.base_document_id}` ({base.title if base else '?'}, language {base.language if base else '?'}), "
              f"{n_chunks} structural chunks.", ""]
        for cap in (6000, 16000):
            router = NS(request_cap=lambda model, c=cap: c, model_for=lambda role: "stub")
            sel = service.select_context(db, router, g, QUESTION, QUESTION, [], lang, embed=embed, bridge=False,
                                         route_embed=embed)
            avail = generation.context_budget(QUESTION, lang, None, mode="terms", known_terms=sel.memory, cap=cap, coverage=False)
            plan = general.terms_seed_plan(db, list(sel.res.scope), avail, cost=generation.fragment_cost)
            label = {c.id: lab for c, lab in plan}
            used = sum(generation.fragment_cost(c) for c in sel.res.chunks)
            L += [f"### cap {cap}: is_terms={sel.is_terms}, route={sel.route}, budget {avail}, {len(sel.res.chunks)} chunks, "
                  f"{used} tokens used", "",
                  "| chunk id | pages | label | section | tok | start of text |", "|---|---|---|---|---|---|"]
            for c in sorted(sel.res.chunks, key=lambda c: (min(c.pages or [0]), c.id)):
                L.append(f"| {c.id.split(':', 1)[-1]} | {','.join(map(str, c.pages))} | {label.get(c.id, '?')} | "
                         f"{(c.section_path or '')[:50].replace('|', '/')} | {c.tokens} | {' '.join(c.text.split())[:70].replace('|', '/')} |")
            cnt = {}
            for lab in label.values():
                cnt[lab] = cnt.get(lab, 0) + 1
            L += ["", "Labels: " + (", ".join(f"{k} {v}" for k, v in sorted(cnt.items())) or "-"), ""]
            print(slug, cap, "is_terms", sel.is_terms, "chunks", len(sel.res.chunks), "tokens", used, "/", avail, cnt)
    out = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
