"""Evidence matching: a quote "hits" a text if >= 80% of its words (multiset) occur in it."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

from ragrules.schemas import Chunk, Evidence, Question
from ragrules.textnorm import prenormalize, words


def _coverage(qwords: list[str], twords: Counter) -> float:
    q = Counter(qwords)
    hit = sum(min(n, twords.get(w, 0)) for w, n in q.items())
    return hit / len(qwords)


_HYPH = re.compile(r"(\w)-[ \t]*\r?\n\s*(\w)")


def _dehyphenate(t: str) -> str:
    return _HYPH.sub(r"\1\2", t)


def _variants(t: str) -> set[str]:
    """Raw, legacy de-hyphenated and fully pre-normalised forms (hyphens, ligatures, quotes, dashes)."""
    return {t, _dehyphenate(t), prenormalize(t)}


def quote_coverage(quote: str, text: str) -> float:
    """Share of quote words found in text, respecting multiplicity.

    Line-break hyphenation is handled: the max over raw/de-hyphenated quote and text.
    """
    if not words(quote):
        raise ValueError("empty quote")
    qvars = _variants(quote)
    tvars = _variants(text)
    best = 0.0
    for t in tvars:
        tw = Counter(words(t))
        for q in qvars:
            best = max(best, _coverage(words(q), tw))
    return best


def contains_evidence(text: str, ev: Evidence, threshold: float = 0.8) -> bool:
    return quote_coverage(ev.quote, text) >= threshold - 1e-9


def chunk_hits(chunk: Chunk, ev: Evidence, threshold: float = 0.8) -> bool:
    """Document and page must match too, otherwise the same phrase elsewhere would count."""
    if chunk.document_id != ev.document_id or ev.page not in chunk.pages:
        return False
    return contains_evidence(chunk.text, ev, threshold)


def _resolve_pdf(registry_path: Path, doc_id: str) -> Path | None:
    from ragrules.corpus.registry import load_registry
    for e in load_registry(registry_path):
        if e.id != doc_id:
            continue
        cands = []
        if e.local_path:
            lp = Path(e.local_path)
            cands += [lp, registry_path.parent.parent / lp, registry_path.parent / lp]
        cands.append(registry_path.parent / "pdfs" / f"{doc_id}.pdf")
        return next((c for c in cands if c.exists()), None)
    return None


@lru_cache(maxsize=64)
def _pages_text(pdf: str) -> tuple[str, ...]:
    import pymupdf
    with pymupdf.open(pdf) as doc:
        return tuple(p.get_text("text") for p in doc)


def quote_is_contiguous(quote: str, page_text: str) -> bool:
    """True if the quote's normalised word sequence occurs contiguously in the text.

    Raw and de-hyphenated variants of both quote and text are tried.
    """
    if not words(quote):
        raise ValueError("empty quote")
    for t in _variants(page_text):
        tw = words(t)
        for q in _variants(quote):
            qw = words(q)
            n = len(qw)
            if n and any(tw[i:i + n] == qw for i in range(len(tw) - n + 1)):
                return True
    return False


def check_evidence_on_page(ev: Evidence, registry_path="data/registry.jsonl", threshold: float = 0.8,
                           strict: bool = False) -> dict:
    """strict=True: `ok` additionally requires the quote to be contiguous text on the page."""
    res = {"ok": False, "coverage": 0.0, "page_found": False, "document_found": False, "best_page": None,
           "contiguous": False}
    qw = words(ev.quote)
    if not qw:
        res["error"] = "empty quote"
        return res
    pdf = _resolve_pdf(Path(registry_path), ev.document_id)
    if pdf is None:
        return res
    res["document_found"] = True
    pages = _pages_text(str(pdf))
    covs = [quote_coverage(ev.quote, p) for p in pages]
    if covs:
        best = max(range(len(covs)), key=lambda i: (covs[i], -i))
        res["best_page"] = best + 1
    if 1 <= ev.page <= len(pages):
        res["page_found"] = True
        res["coverage"] = covs[ev.page - 1]
        res["contiguous"] = quote_is_contiguous(ev.quote, pages[ev.page - 1])
        res["ok"] = res["coverage"] >= threshold - 1e-9 and (res["contiguous"] or not strict)
    return res


def check_questions(path_jsonl, registry_path="data/registry.jsonl", threshold: float = 0.8,
                    strict: bool = False) -> list[dict]:
    """Returns one dict per evidence/question problem; empty list means everything is fine."""
    problems: list[dict] = []
    lines = Path(path_jsonl).read_text(encoding="utf-8").splitlines()
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            q = Question.model_validate(json.loads(line))
        except Exception as ex:
            problems.append({"line": n, "question_id": None, "problem": f"invalid question: {ex}"})
            continue
        if not q.evidence:
            if q.qtype != "unanswerable":
                problems.append({"line": n, "question_id": q.id, "problem": "no evidence for answerable question"})
            continue
        for i, ev in enumerate(q.evidence):
            r = check_evidence_on_page(ev, registry_path, threshold, strict)
            if not r["ok"]:
                problems.append({"line": n, "question_id": q.id, "evidence_index": i,
                                 "problem": "evidence not found on page" if r["document_found"] else "document not found",
                                 "page": ev.page, "coverage": round(r["coverage"], 3),
                                 "best_page": r["best_page"]})
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Validate questions and their evidence quotes against PDF text layers")
    ap.add_argument("path")
    ap.add_argument("--registry", default="data/registry.jsonl")
    ap.add_argument("--threshold", type=float, default=0.8)
    ap.add_argument("--strict", dest="strict", action="store_true", default=True,
                    help="require quotes to be contiguous text (default)")
    ap.add_argument("--no-strict", dest="strict", action="store_false")
    a = ap.parse_args(argv)
    total = sum(1 for l in Path(a.path).read_text(encoding="utf-8").splitlines() if l.strip())
    probs = check_questions(a.path, a.registry, a.threshold, a.strict)
    bad = len({p["line"] for p in probs})
    print(f"{a.path}: {total - bad} ok, {bad} with problems (of {total} questions)")
    for p in probs:
        print("  " + json.dumps(p, ensure_ascii=False))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
