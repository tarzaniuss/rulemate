"""Hybrid parser: PyMuPDF Layout structure + the rest of the PDF text layer.

Layout (pymupdf_layout) drops text in graphics, cards and maps although it exists in the
text layer. This parser keeps every layout block and appends the missing words:

1. Run PyMuPDFLayoutParser.
2. For every page take the text-layer spans (get_text("dict")). A span is *covered* if its
   centre lies inside the bbox of ANY layout block of that page (any region) AND, when
   `verify_words=True` (default), all its words are really present in the layout output of
   the page: each word is taken from the page's multiset of layout words, or, if absent, is
   accepted when it has >= 3 letters and is a prefix/suffix of some layout token (layout glues
   neighbouring spans, e.g. "increase2"). Without the word check a layout box that swallowed a line without
   emitting it (pans-island p1) hides the loss; `verify_words=False` is the pure geometric rule.
3. Uncovered spans are grouped by PyMuPDF block number; spans over a real raster image
   (same `over_real_image` rule as pymupdf_layout) form a region="picture" block, the others
   a region="text" block (one residual block per group and kind). header_level is None.
   Residual text in the page margin that repeats across the document is labelled
   header_footer (same rule as pymupdf_layout).
4. Reading order: a residual block is inserted right after the layout block that has the
   largest y0 <= residual y0 among the layout blocks with horizontal overlap (same column);
   several residuals after the same anchor are sorted by (y0, x0). With no such anchor the
   residual goes to the end of the page. Layout order is otherwise unchanged.
5. All blocks of a page are renamed id=f"{doc}:layout_residual:p{page}:b{idx}",
   parser="layout_residual"; `order` is numbered through the whole result.

`last_residual_stats`: {page: {"blocks": n, "words": n}} (pages without residual are absent).
`last_failures` is passed through from the layout parser.
"""
from __future__ import annotations

from collections import Counter, defaultdict

import pymupdf

from ragrules.parsing.base import register
from ragrules.parsing.pymupdf_layout import (BACKGROUND_FRAC, MARGIN_FRAC, PyMuPDFLayoutParser,  # noqa: F401
                                             document_repeating_keys, hf_key, over_real_image)
from ragrules.schemas import Block
from ragrules.textnorm import words


def _inside(bbox, cx: float, cy: float) -> bool:
    return bbox[0] <= cx <= bbox[2] and bbox[1] <= cy <= bbox[3]


@register
class LayoutTextResidualParser:
    name = "layout_residual"

    def __init__(self, base=None, verify_words: bool = True):
        self.verify_words = verify_words
        self._base = base if base is not None else PyMuPDFLayoutParser()
        self.last_failures: list[int] = []
        self.last_residual_stats: dict[int, dict[str, int]] = {}

    def parse(self, pdf_path, document_id, pages=None) -> list[Block]:
        layout_blocks = self._base.parse(pdf_path, document_id, pages=pages)
        self.last_failures = list(getattr(self._base, "last_failures", []) or [])
        self.last_residual_stats = {}
        repeating = document_repeating_keys(pdf_path)

        by_page: dict[int, list[Block]] = defaultdict(list)
        page_seq: list[int] = []
        for b in layout_blocks:
            if b.page not in by_page:
                page_seq.append(b.page)
            by_page[b.page].append(b)

        with pymupdf.open(str(pdf_path)) as doc:
            page_nums = list(pages) if pages is not None else list(range(1, doc.page_count + 1))
            for p in page_nums:
                if p not in by_page:
                    page_seq.append(p)
            page_seq = sorted(set(page_seq), key=lambda p: (page_nums.index(p) if p in page_nums else 10**9))
            result: list[Block] = []
            for pno in page_seq:
                page = doc[pno - 1]
                lay = sorted(by_page.get(pno, []), key=lambda b: b.order)
                residual = self._residual(page, pno, lay, repeating, self.verify_words)
                merged = self._merge(lay, residual)
                if residual:
                    self.last_residual_stats[pno] = {
                        "blocks": len(residual),
                        "words": sum(len(words(r[4])) for r in residual)}
                for i, item in enumerate(merged):
                    if isinstance(item, Block):
                        region, bbox, text, hl = item.region, item.bbox, item.text, item.header_level
                    else:
                        region, bbox, text, hl = item[5], item[:4], item[4], None
                    result.append(Block(
                        id=f"{document_id}:{self.name}:p{pno}:b{i}", document_id=document_id,
                        page=pno, bbox=tuple(float(v) for v in bbox), text=text, region=region,
                        header_level=hl, section_path=[], parser=self.name, order=len(result)))
        return result

    # -- residual spans ----------------------------------------------------
    @staticmethod
    def _residual(page, pno, lay: list[Block], repeating: set[str],
                  verify_words: bool = True) -> list[tuple]:
        """Return residual blocks as tuples (x0, y0, x1, y1, text, region)."""
        page_area = page.rect.get_area()
        h = page.rect.height
        imgs = [i["bbox"] for i in page.get_image_info()]
        boxes = [b.bbox for b in lay]
        avail: Counter = Counter(w for b in lay for w in words(b.text))
        tokens = list(avail)
        groups: dict[tuple[int, bool], list[list]] = defaultdict(list)  # (block no, on_image) -> lines
        for bi, blk in enumerate(page.get_text("dict")["blocks"]):
            if blk.get("type") != 0:
                continue
            for li, ln in enumerate(blk.get("lines", [])):
                for sp in ln.get("spans", []):
                    if not sp["text"].strip():
                        continue
                    x0, y0, x1, y1 = sp["bbox"]
                    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                    if any(_inside(bb, cx, cy) for bb in boxes):
                        if not verify_words:
                            continue
                        sw = words(sp["text"])
                        need = Counter(sw)
                        if all(avail[w] >= n or (len(w) >= 3 and any(t.startswith(w) or t.endswith(w) for t in tokens)) for w, n in need.items()):
                            for w, n in need.items():
                                avail[w] -= min(n, max(avail[w], 0))
                            continue
                    on_img = over_real_image(sp["bbox"], imgs, page_area)
                    lines = groups[(bi, on_img)]
                    lines.append((li, sp["bbox"], sp["text"].strip()))
        out = []
        for (bi, on_img), spans in groups.items():
            lines: dict[int, list] = {}
            for lid, bb, t in spans:
                lines.setdefault(lid, []).append((bb, t))
            text = "\n".join(" ".join(t for _, t in ls) for ls in lines.values())
            xs0 = [bb[0] for _, bb, _ in spans]; ys0 = [bb[1] for _, bb, _ in spans]
            xs1 = [bb[2] for _, bb, _ in spans]; ys1 = [bb[3] for _, bb, _ in spans]
            bbox = (min(xs0), min(ys0), max(xs1), max(ys1))
            region = "picture" if on_img else "text"
            if region == "text" and (bbox[3] <= h * MARGIN_FRAC or bbox[1] >= h * (1 - MARGIN_FRAC)) \
                    and hf_key(text) in repeating:
                region = "header_footer"
            out.append((*bbox, text, region))
        return out

    @staticmethod
    def _merge(lay: list[Block], residual: list[tuple]) -> list:
        """Insert residual blocks into the layout reading order (see module docstring)."""
        after: dict[int, list] = defaultdict(list)
        tail: list = []
        for r in residual:
            x0, y0, x1, _y1, text, region = r
            anchor = None
            for i, b in enumerate(lay):
                if min(b.bbox[2], x1) - max(b.bbox[0], x0) > 0 and b.bbox[1] <= y0:
                    if anchor is None or b.bbox[1] >= lay[anchor].bbox[1]:
                        anchor = i
            item = r
            (after[anchor] if anchor is not None else tail).append(item)
        merged: list = []
        for i, b in enumerate(lay):
            merged.append(b)
            merged.extend(sorted(after.get(i, []), key=lambda t: (t[1], t[0])))
        merged.extend(sorted(tail, key=lambda t: (t[1], t[0])))
        return merged
