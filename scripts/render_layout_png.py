"""Render a PDF page to PNG with textlayer block boxes and numbers.

Usage: python scripts/render_layout_png.py --doc wingspan --page 3 [--dpi 150] [--out PATH] [--dump]
Block number = index of the TextLayerParser block on that page (id suffix :bN).
--dump prints the blocks (index, bbox, text) to stdout.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
import pymupdf
from ragrules.parsing import get_parser

ROOT = Path(__file__).resolve().parents[1]


def pdf_path(doc_id):
    for l in (ROOT / "data/registry.jsonl").read_text(encoding="utf8").splitlines():
        d = json.loads(l)
        if d["id"] == doc_id:
            return ROOT / (d.get("local_path") or f"data/pdfs/{doc_id}.pdf")
    raise SystemExit(f"unknown doc {doc_id}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", required=True)
    ap.add_argument("--page", type=int, required=True)
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--out")
    ap.add_argument("--dump", action="store_true")
    a = ap.parse_args()
    pdf = pdf_path(a.doc)
    blocks = get_parser("textlayer").parse(pdf, a.doc, pages=[a.page])
    if a.dump:
        for i, b in enumerate(blocks):
            print(i, [round(x) for x in b.bbox], repr(b.text[:90]))
    out = Path(a.out) if a.out else ROOT / f"annotations/parsing/png/{a.doc}_p{a.page}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(str(pdf)) as d:
        page = d[a.page - 1]
        for i, b in enumerate(blocks):
            r = pymupdf.Rect(*b.bbox)
            page.draw_rect(r, color=(1, 0, 0), width=0.8)
            tw = pymupdf.Rect(r.x0, r.y0 - 9, r.x0 + 6 + 5 * len(str(i)), r.y0)
            page.draw_rect(tw, color=None, fill=(1, 1, 0))
            page.insert_text((r.x0 + 1, r.y0 - 1.5), str(i), fontsize=8, color=(0, 0, 1))
        page.get_pixmap(dpi=a.dpi).save(str(out))
    print(out, len(blocks), "blocks")


if __name__ == "__main__":
    main()
