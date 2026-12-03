"""Share of verified citations by highlight kind (old matcher vs new graded matcher). No LLM, no DB.
Usage: python scripts/highlight_kind_scan.py runs/<a>/results.jsonl [...]"""
import glob
import importlib.util
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "backend"))
import pymupdf as fitz  # noqa: E402

from rulesapp.pdf.highlight import find_quote  # noqa: E402


def _old():
    """The pre-graded matcher from git (commit given by --old-ref, default HEAD) for before/after."""
    src = subprocess.run(["git", "show", "HEAD:app/backend/rulesapp/pdf/highlight.py"], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf8").stdout
    if "def find_quote(" in src:
        return None
    ns: dict = {}
    exec(compile(src, "old_highlight", "exec"), ns)
    return ns["find_quote_rects"]


def main(files):
    old = _old()
    cites = []
    for f in files:
        for ln in open(f, encoding="utf8"):
            for c in json.loads(ln).get("citations") or []:
                if c.get("verified"):
                    cites.append(c)
    docs: dict[str, fitz.Document] = {}
    before, after = Counter(), Counter()
    for c in cites:
        p = ROOT / "data" / "pdfs" / f"{c['document_id']}.pdf"
        if not p.is_file():
            before["missing_pdf"] += 1
            after["missing_pdf"] += 1
            continue
        d = docs.setdefault(c["document_id"], fitz.open(p))
        if not 1 <= c["page"] <= d.page_count:
            before["bad_page"] += 1
            after["bad_page"] += 1
            continue
        pg = d[c["page"] - 1]
        if old:
            before["found" if old(pg, c["quote"]) else "none"] += 1
        f = find_quote(pg, c["quote"])
        if f.kind == "none":  # same neighbour-page rule as the API
            alts = [find_quote(d[n - 1], c["quote"]) for n in (c["page"] + 1, c["page"] - 1) if 1 <= n <= d.page_count]
            alts = [a for a in alts if a.rects]
            ok = [a for a in alts if a.kind == "exact"] or [a for a in alts if (a.coverage or 0) >= 0.6][:1]
            if ok:
                f = ok[0]
                after["pages_corrected"] += 1
        after[f.kind] += 1
    n = len(cites)
    print("verified citations:", n, "unique docs:", len(docs))
    for name, cnt in (("before (old matcher: found/none)", before), ("after (kind)", after)):
        print(name, {k: f"{v} ({v / n:.0%})" for k, v in sorted(cnt.items())})


if __name__ == "__main__":
    main([x for a in sys.argv[1:] for x in glob.glob(a)])
