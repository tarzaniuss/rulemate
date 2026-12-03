"""pymupdf_layout2: PyMuPDFLayoutParser + re-labelling of text that sits in picture blocks.

pymupdf_layout leaves the lines that lie over a real raster image in region="picture"; chunking
then ignores them although they are real words (headings on plates such as Wingspan p11
"bonus cards", card names, captions inside illustrations). This parser keeps block ids, bbox,
text and reading order of pymupdf_layout and only changes `region` (and `header_level`) of
picture blocks, using font data of the PDF text layer (spans whose centre is in the block bbox
and whose text occurs in the block text):

noise (stays "picture"): every token of the block has <= 2 characters (single letters/digits,
    "A|B|C", "1 2 3", map markers).
title:   not noise, <= 8 words, and max span size >= 1.2 * median body-text size of THAT page.
    header_level: nearest (by log size) of the mean span sizes of the document's existing title
    blocks per layout level; with no titles in the document: ratio to body median
    >= 2.5 -> 1, >= 1.8 -> 2, else 3.
text:    every other non-noise picture block (region="text", same bbox/order, so it stays in
    the reading flow of the layout output; section_path is filled by chunking like for all blocks).
Decisions are made per picture block (a block is a few lines the layout model grouped together).

Constants (TITLE_RATIO = 1.2, MAX_TITLE_WORDS = 8, noise = tokens <= 2 chars) are FIXED A PRIORI,
NOT FITTED: they were set before looking at the 14 gold pages and are not adjusted after
seeing them; gold is used only to report the effect.

`last_promotions`: Counter of {"title","text","picture"} decisions of the last parse call.
"""
from __future__ import annotations

import math
import re
import statistics
from collections import Counter, defaultdict

import pymupdf

from ragrules.parsing.base import register
from ragrules.parsing.pymupdf_layout import PyMuPDFLayoutParser
from ragrules.schemas import Block

TITLE_RATIO = 1.2
MAX_TITLE_WORDS = 8
MAX_NOISE_TOKEN = 2


def is_noise(text: str) -> bool:
    """True if every token has <= 2 characters (or there is no text)."""
    toks = text.split()
    return all(len(t) <= MAX_NOISE_TOKEN for t in toks)


def classify_picture_block(text: str, spans: list[dict], body_median: float) -> str:
    """-> "title" | "text" | "picture". spans: [{"size": float, "bold": bool}] of the block."""
    if is_noise(text):
        return "picture"
    if (spans and body_median > 0 and len(text.split()) <= MAX_TITLE_WORDS
            and max(s["size"] for s in spans) >= TITLE_RATIO * body_median):
        return "title"
    return "text"


def level_for_size(size: float, level_sizes: dict[int, float], body_median: float) -> int:
    """Header level for a promoted title (see module docstring)."""
    if level_sizes:
        return min(level_sizes, key=lambda lv: abs(math.log(size / level_sizes[lv])))
    r = size / body_median if body_median > 0 else 1.0
    return 1 if r >= 2.5 else 2 if r >= 1.8 else 3


class _PageSpans:
    """Text-layer spans of one page: [(size, bold, bbox, text)] and the body median size."""

    def __init__(self, page):
        self.spans = []
        sizes = []
        for blk in page.get_text("dict")["blocks"]:
            for ln in blk.get("lines", []):
                for sp in ln.get("spans", []):
                    t = sp["text"].strip()
                    if not t:
                        continue
                    bold = bool(sp["flags"] & 16) or "bold" in sp["font"].lower()
                    self.spans.append((sp["size"], bold, sp["bbox"], t))
                    sizes.extend([sp["size"]] * len(t.split()))
        self.median = statistics.median(sizes) if sizes else 0.0

    def in_block(self, bbox, text: str) -> list[dict]:
        x0, y0, x1, y1 = bbox
        out = []
        for size, bold, bb, t in self.spans:
            cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
            if x0 - 1 <= cx <= x1 + 1 and y0 - 1 <= cy <= y1 + 1 and t in text:
                out.append({"size": size, "bold": bold})
        return out


@register
class PyMuPDFLayout2Parser(PyMuPDFLayoutParser):
    name = "pymupdf_layout2"

    def __init__(self):
        super().__init__()
        self.last_promotions: Counter = Counter()

    def parse(self, pdf_path, document_id, pages=None) -> list[Block]:
        blocks = super().parse(pdf_path, document_id, pages=pages)
        self.last_promotions = Counter()
        if not any(b.region == "picture" for b in blocks):
            return blocks
        by_page = defaultdict(list)
        for i, b in enumerate(blocks):
            by_page[b.page].append(i)
        cache: dict[int, _PageSpans] = {}
        with pymupdf.open(str(pdf_path)) as doc:
            def ps(p):
                if p not in cache:
                    cache[p] = _PageSpans(doc[p - 1])
                return cache[p]

            # mean span size of existing titles per layout level (whole document)
            by_level: dict[int, list[float]] = defaultdict(list)
            for b in blocks:
                if b.region == "title":
                    sp = ps(b.page).in_block(b.bbox, b.text)
                    if sp:
                        by_level[b.header_level or 1].append(max(s["size"] for s in sp))
            level_sizes = {lv: statistics.fmean(v) for lv, v in by_level.items()}
            out = list(blocks)
            for i, b in enumerate(blocks):
                if b.region != "picture":
                    continue
                page = ps(b.page)
                sp = page.in_block(b.bbox, b.text)
                kind = classify_picture_block(b.text, sp, page.median)
                self.last_promotions[kind] += 1
                if kind == "picture":
                    continue
                hl = None
                if kind == "title":
                    hl = level_for_size(max(s["size"] for s in sp), level_sizes, page.median)
                out[i] = b.model_copy(update={"region": kind, "header_level": hl})
        return out
