"""Checks the quality demo set: every quote exists on the stated PDF page of the text layer.

Usage (conda env `rag`):
    python scripts/check_quality_demo.py

Files checked:
    annotations/questions/quality_demo.jsonl            (36 questions, key_facts + related_evidence)
    annotations/followups/quality_demo_dialogs.jsonl    (12 dialogs, key_facts of every turn)

A quote is ok if its normalised word sequence occurs contiguously on the page (strict)
and >= 80% word coverage (the project hit rule). Exit code 1 if anything fails.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pymupdf  # noqa: E402

from ragrules.eval.evidence_check import quote_coverage, quote_is_contiguous  # noqa: E402

QUESTIONS = ROOT / "annotations" / "questions" / "quality_demo.jsonl"
DIALOGS = ROOT / "annotations" / "followups" / "quality_demo_dialogs.jsonl"
PDF_DIRS = [ROOT / "data" / "pdfs", ROOT / "data" / "seed_pdfs"]
_cache: dict[str, list[str]] = {}


def pages_of(doc_id: str) -> list[str] | None:
    if doc_id in _cache:
        return _cache[doc_id]
    for d in PDF_DIRS:
        p = d / f"{doc_id}.pdf"
        if p.exists():
            with pymupdf.open(p) as doc:
                _cache[doc_id] = [pg.get_text("text") for pg in doc]
            return _cache[doc_id]
    return None


def check_fact(owner: str, f: dict) -> bool:
    pages = pages_of(f["document_id"])
    if pages is None:
        print(f"FAIL {owner}: pdf not found for {f['document_id']}")
        return False
    pg = f["page"]
    if not 1 <= pg <= len(pages):
        print(f"FAIL {owner}: page {pg} out of range for {f['document_id']} ({len(pages)} pages)")
        return False
    text = pages[pg - 1]
    cov = quote_coverage(f["quote"], text)
    cont = quote_is_contiguous(f["quote"], text)
    if cov >= 0.8 and cont:
        return True
    where = [i + 1 for i, t in enumerate(pages) if quote_is_contiguous(f["quote"], t)]
    print(f"FAIL {owner}: {f['document_id']} p{pg} cov={cov:.2f} contiguous={cont} found_on_pages={where} :: {f['quote'][:80]!r}")
    return False


def load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> int:
    bad = 0
    nfacts = 0
    qs = load(QUESTIONS)
    ids = [q["id"] for q in qs]
    if len(ids) != len(set(ids)):
        print("FAIL duplicate question ids")
        bad += 1
    for q in qs:
        for key in ("id", "game", "text", "language", "answer_type", "key_facts", "pdf_has_answer", "trap", "notes",
                    "checked_by"):
            if key not in q:
                print(f"FAIL {q.get('id')}: missing field {key}")
                bad += 1
        if q.get("checked_by") != "agent":
            print(f"FAIL {q['id']}: checked_by must be 'agent'")
            bad += 1
        if q["pdf_has_answer"] and not q["key_facts"]:
            print(f"FAIL {q['id']}: pdf_has_answer=true but no key_facts")
            bad += 1
        if not q["pdf_has_answer"] and q["key_facts"]:
            print(f"FAIL {q['id']}: pdf_has_answer=false but key_facts not empty")
            bad += 1
        if q["pdf_has_answer"] and not 2 <= len(q["key_facts"]) <= 4:
            print(f"FAIL {q['id']}: key_facts count {len(q['key_facts'])} not in 2..4")
            bad += 1
        for i, f in enumerate(q["key_facts"] + q.get("related_evidence", [])):
            nfacts += 1
            if not check_fact(f"{q['id']}#{i}", f):
                bad += 1
    ds = load(DIALOGS) if DIALOGS.exists() else []
    for d in ds:
        for t_i, t in enumerate(d["turns"]):
            if t["pdf_has_answer"] and not 1 <= len(t["key_facts"]) <= 4:
                print(f"FAIL {d['id']} turn {t_i}: key_facts count {len(t['key_facts'])}")
                bad += 1
            for i, f in enumerate(t["key_facts"]):
                nfacts += 1
                if not check_fact(f"{d['id']}.t{t_i}#{i}", f):
                    bad += 1
    print(f"questions={len(qs)} dialogs={len(ds)} quotes_checked={nfacts}")
    print("by game:", dict(Counter(q["game"] for q in qs)))
    print("by type:", dict(Counter(q["answer_type"] for q in qs)))
    print("by language:", dict(Counter(q["language"] for q in qs)),
          "| dialogs:", dict(Counter(d["language"] for d in ds)))
    print("no answer in PDF:", sum(1 for q in qs if not q["pdf_has_answer"]), "| traps:", sum(1 for q in qs if q["trap"]))
    print("RESULT:", "ok" if bad == 0 else f"fail ({bad} problems)")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
