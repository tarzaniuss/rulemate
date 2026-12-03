"""Validate annotations/parsing/*.json and assert every correction row of review.md is applied.

Usage: python scripts/check_layout_gold.py
Exit code 1 on any failure.
"""
from __future__ import annotations
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "annotations/parsing"
FIELDS = {"region", "header_level", "section", "order"}
errs: list[str] = []


def err(m):
    errs.append(m)


def validate(f: Path):
    d = json.loads(f.read_text(encoding="utf8"))
    bl = d["blocks"]
    ids = {b["block_id"] for b in bl}
    ords = sorted(b["order"] for b in bl if b["order"] is not None)
    if ords != list(range(len(ords))):
        err(f"{f.name}: order not gapless 0..n-1")
    for b in bl:
        for k in ("heading_text", "ambiguous", "score_order", "section_continued"):
            if k not in b:
                err(f"{f.name}: block missing {k}")
        if b["region"] == "title" and b["header_level"] not in (1, 2, 3):
            err(f"{f.name}: title without level {b['block_id']}")
        if b["region"] != "title" and b["header_level"] is not None:
            err(f"{f.name}: level on non-title {b['block_id']}")
        if (b["order"] is None) != (b["region"] in ("picture", "header_footer")):
            err(f"{f.name}: order null mismatch {b['block_id']}")
        if b["merge_with"] and b["merge_with"] not in ids:
            err(f"{f.name}: bad merge target {b['block_id']}")
    if d.get("checked_by") != "checker" or "corrections_applied" not in d:
        err(f"{f.name}: review fields missing")
    return d


def review_rows():
    rows = []
    for ln in (D / "review.md").read_text(encoding="utf8").splitlines():
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        if len(c) >= 5 and c[2] in FIELDS and c[1].isdigit():
            rows.append((c[0], int(c[1]), c[2], c[4]))
    return rows


def main():
    docs = {f.stem: validate(f) for f in sorted(D.glob("*.json"))}
    rows = review_rows()
    for dp, blk, fld, want in rows:
        d = docs.get(dp)
        if d is None:
            err(f"review row: no file {dp}")
            continue
        got = d["blocks"][blk][fld]
        w = int(want) if fld in ("header_level", "order") else want
        if got != w:
            err(f"{dp} b{blk} {fld}: expected {w!r} got {got!r}")
    print(f"files={len(docs)} blocks={sum(len(d['blocks']) for d in docs.values())} review_rows={len(rows)} errors={len(errs)}")
    for e in errs:
        print("ERR", e)
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
