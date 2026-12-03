"""Three comparison figures (Wingspan, Carcassonne, Dominion pages): original page + what each parser extracted.

Usage: python scripts/make_parser_figures.py
Output: reports/figures/p2_parsers_{wingspan,carcassonne,dominion}.png
Red = reference words (PDF text layer) lost by the parser; orange = words found only in picture blocks.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pymupdf  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ragrules.eval.lost_words import locate_lost_words  # noqa: E402
from ragrules.parsing.base import read_blocks_jsonl  # noqa: E402

DPI = 110
OUT = ROOT / "reports" / "figures"
PANELS = [("textlayer (reference)", "2026-10-07_parse_textlayer"),
          ("pymupdf_layout", "2026-10-07_parse_pymupdf_layout"),
          ("layout_residual", "2026-10-08_parse_layout_residual"),
          ("docling", "2026-10-08_parse_docling"),
          ("mineru_vlm", "2026-10-08_parse_mineru_vlm")]
COLORS = {"text": "#1f77b4", "title": "#2ca02c", "sidebar": "#9467bd", "caption": "#17becf",
          "table": "#8c564b", "picture": "#7f7f7f", "header_footer": "#bcbd22"}


def registry() -> dict:
    return {json.loads(x)["id"]: json.loads(x) for x in
            (ROOT / "data" / "registry.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()}


def pdf_path(row: dict) -> Path:
    return ROOT / (row.get("local_path") or f"data/pdfs/{row['id']}.pdf")


def load_page_blocks(run: str, doc: str, page: int):
    p = ROOT / "runs" / run / "blocks" / f"{doc}.jsonl"
    return [b for b in read_blocks_jsonl(p) if b.page == page] if p.exists() else []


def results(run: str) -> list[dict]:
    p = ROOT / "runs" / run / "results.jsonl"
    last = {}
    for ln in p.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            last[(r["document_id"], r["page"])] = r
    return list(last.values())


def page_tokens(page) -> list:
    return [((w[4]), (w[0], w[1], w[2], w[3])) for w in page.get_text("words")]


def render(page) -> np.ndarray:
    pix = page.get_pixmap(dpi=DPI, alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)


def pic_area(blocks) -> float:
    return sum((b.bbox[2] - b.bbox[0]) * (b.bbox[3] - b.bbox[1]) for b in blocks if b.region == "picture")


def choose_pages(reg: dict) -> dict:
    layout = results("2026-10-07_parse_pymupdf_layout")
    ch = {}
    wing = [r for r in layout if r["document_id"] == "wingspan" and not r.get("error")]
    r = max(wing, key=lambda r: r["in_pictures"] + r["lost"])
    ch["wingspan"] = (r["page"], f"max in_pictures+lost = {r['in_pictures'] + r['lost']} words (pymupdf_layout)")
    doc = pymupdf.open(pdf_path(reg["carcassonne"]))
    cand = [(pic_area(load_page_blocks("2026-10-07_parse_pymupdf_layout", "carcassonne", i + 1)), i + 1)
            for i in range(len(doc)) if "example" in doc[i].get_text().lower()]
    a, p = max(cand)
    ch["carcassonne"] = (p, f"page with 'example' and the largest picture area ({a:.0f} pt^2); candidates {[c[1] for c in cand]}")
    dom = [r for r in layout if r["document_id"] == "dominion"]
    best = max(dom, key=lambda r: (pic_area(load_page_blocks("2026-10-07_parse_pymupdf_layout", "dominion", r["page"])),
                                   r["lost"]))
    ch["dominion"] = (best["page"], "largest picture-block area in pymupdf_layout, ties by lost words")
    return ch


def figure(doc_id: str, page_no: int, reg: dict) -> Path:
    doc = pymupdf.open(pdf_path(reg[doc_id]))
    page = doc[page_no - 1]
    img = render(page)
    tokens = page_tokens(page)
    sx = img.shape[1] / page.rect.width
    sy = img.shape[0] / page.rect.height
    n = len(PANELS) + 1
    fig, axes = plt.subplots(1, n, figsize=(6.2 * n, 6.2 * img.shape[0] / img.shape[1] + 1.2))
    axes[0].imshow(img)
    axes[0].set_title(f"original: {doc_id} p{page_no}", fontsize=13)
    used = set()
    for ax, (label, run) in zip(axes[1:], PANELS):
        blocks = load_page_blocks(run, doc_id, page_no)
        loc = locate_lost_words(tokens, blocks)
        ax.imshow(img, alpha=0.35)
        for b in blocks:
            used.add(b.region)
            x0, y0, x1, y1 = b.bbox
            ax.add_patch(Rectangle((x0 * sx, y0 * sy), (x1 - x0) * sx, (y1 - y0) * sy, fill=False,
                                   edgecolor=COLORS.get(b.region, "k"), linewidth=1.4))
        for kind, col in (("in_pictures", "orange"), ("lost", "red")):
            for x0, y0, x1, y1 in loc[kind]:
                ax.add_patch(Rectangle((x0 * sx, y0 * sy), (x1 - x0) * sx, (y1 - y0) * sy, fill=True,
                                       facecolor=col, alpha=0.55, edgecolor=col, linewidth=0.5))
        n_ref = loc["ref_words"]
        lost = len(loc["lost"])
        pct = 100 * lost / n_ref if n_ref else 0
        ax.set_title(f"{label}\nlost {lost}/{n_ref} ({pct:.1f}%), in pictures {len(loc['in_pictures'])}", fontsize=12)
    for ax in axes:
        ax.set_xlim(0, img.shape[1])
        ax.set_ylim(img.shape[0], 0)
        ax.axis("off")
    handles = [Patch(edgecolor=COLORS[k], facecolor="none", label=k) for k in COLORS if k in used]
    handles += [Patch(facecolor="red", alpha=0.55, label="reference word lost"),
                Patch(facecolor="orange", alpha=0.55, label="word only inside picture block")]
    fig.legend(handles=handles, loc="lower center", ncol=len(handles), fontsize=11, frameon=False)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"p2_parsers_{doc_id}.png"
    fig.savefig(path, dpi=80)
    plt.close(fig)
    return path


def main() -> int:
    reg = registry()
    for doc_id, (p, why) in choose_pages(reg).items():
        print(f"{doc_id}: page {p} -- {why}")
        print("  ->", figure(doc_id, p, reg))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
