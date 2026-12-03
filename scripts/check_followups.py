"""Check annotations/followups/followups.jsonl: every evidence quote must occur on the stated PDF page
(PyMuPDF text layer, whitespace-collapsed exact substring), plus structural checks.

Run: python scripts/check_followups.py [path]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
GAMES = {"catan", "dominion", "pandemic", "carcassonne", "wingspan"}
FIELDS = {"id", "game", "first_question", "first_answer_short", "followup", "standalone", "evidence", "scope", "author", "checked_by"}


def ws(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def pdf_path(doc_id: str) -> Path:
    for d in ("data/pdfs", "data/seed_pdfs"):
        p = ROOT / d / f"{doc_id}.pdf"
        if p.exists():
            return p
    raise FileNotFoundError(doc_id)


_cache: dict[str, list[str]] = {}


def page_text(doc_id: str, page: int) -> str:
    if doc_id not in _cache:
        with pymupdf.open(pdf_path(doc_id)) as d:
            _cache[doc_id] = [ws(p.get_text()) for p in d]
    pages = _cache[doc_id]
    return pages[page - 1] if 1 <= page <= len(pages) else ""


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "annotations/followups/followups.jsonl"
    rows = [json.loads(l) for l in path.read_text(encoding="utf8").splitlines() if l.strip()]
    bad = 0
    per_game: dict[str, int] = {}
    same_page = 0
    for r in rows:
        errs = []
        missing = FIELDS - r.keys()
        if missing:
            errs.append(f"missing fields {sorted(missing)}")
        per_game[r["game"]] = per_game.get(r["game"], 0) + 1
        if len(r["first_answer_short"]) > 300:
            errs.append("first_answer_short > 300")
        if not r["evidence"]:
            errs.append("no evidence")
        for e in r["evidence"]:
            if ws(e["quote"]) not in page_text(e["document_id"], e["page"]):
                errs.append(f"quote not on page: {e['document_id']} p{e['page']}: {e['quote'][:50]}")
            if e["document_id"] not in r["scope"]:
                errs.append(f"evidence doc {e['document_id']} not in scope")
        same_page += bool(r.get("same_page_as_first"))
        print(("ok   " if not errs else "FAIL ") + r["id"] + ("" if not errs else " " + "; ".join(errs)))
        bad += bool(errs)
    print(f"{len(rows)} rows, {bad} failed; per game {per_game}; same-page-as-first {same_page} (limit 3)")
    if len(rows) != 15 or set(per_game) != GAMES or any(n != 3 for n in per_game.values()) or same_page > 3:
        print("FAIL structure (need 15 rows, 3 per game on 5 games, <= 3 same-page)")
        bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
