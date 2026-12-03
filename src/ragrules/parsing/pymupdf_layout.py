"""PyMuPDF Layout adapter: pymupdf4llm.to_json (layout model, no OCR) -> Block.

boxclass -> Block.region
    title, section-header  -> title   (header_level from layout if > 0, else 1)
    text, list-item, footnote, formula, code and unknown classes -> text
    caption                -> caption
    table                  -> table
    picture                -> picture (see below)
    page-header, page-footer -> header_footer
    (sidebar is never produced by the layout model)

Picture rule (prototype/fixpic.py): text lines assigned to a "picture" box whose
span centre does not lie over a real raster image of the page (images covering
>= 60% of the page are ignored as backgrounds) are returned as region="text";
text over a real image stays region="picture".

Header/footer rule: normalised text (digits -> '#') found in the top/bottom 8%
of the page on >= 30% of the pages of the WHOLE document (at least 3) becomes
"header_footer". Repetition is computed from the PDF text layer of all pages
(cheap, cached in-process per file), so single-page calls (pages=[p]) give the
same labels as whole-document calls.

Layout quirk: the model sometimes returns text/section-header boxes with empty
`textlines` (coraquest-questbook p13: 99% of words missing); for those boxes the
text is taken from the PDF text layer (words whose centre is inside the box).

Figure blocks (flag `figure_blocks`, default off, experiments/layout_figure_split.yaml): with the flag the
"text" part of a picture box (lines not over a raster image, i.e. vector-diagram labels) gets region="figure"
instead of "text", and so does a text box that is a label cluster (>= LABEL_MIN_LINES lines, median
<= LABEL_MAX_MEDIAN_WORDS words per line, no line ending in sentence punctuation). The chunker keeps figure
blocks out of the main chunks (flag `figure_chunks`); the words are not dropped.

section_path is left empty (filled by chunking). If layout fails on a page, the
page falls back to TextLayerParser blocks (parser still "pymupdf_layout"), a
warning is logged and the page number is appended to `self.last_failures`.
"""
from __future__ import annotations

import contextlib
import io
import json
import logging
import math
import re
import statistics
from collections import defaultdict
from pathlib import Path

import pymupdf

from ragrules.parsing.base import register
from ragrules.parsing.textlayer import TextLayerParser
from ragrules.schemas import Block
from ragrules.textnorm import normalize

log = logging.getLogger(__name__)

BOXCLASS_TO_REGION = {
    "title": "title", "section-header": "title",
    "text": "text", "list-item": "text", "footnote": "text", "formula": "text", "code": "text",
    "caption": "caption", "table": "table", "picture": "picture",
    "page-header": "header_footer", "page-footer": "header_footer",
}
MARGIN_FRAC = 0.08
MIN_PAGE_FRAC = 0.30
MIN_PAGES = 3
BACKGROUND_FRAC = 0.6
LABEL_MIN_LINES = 4
LABEL_MAX_MEDIAN_WORDS = 3
_SENT_END = (".", "!", "?", ":", ";", "…")


def hf_key(text: str) -> str:
    """Normalised text with digit runs replaced by '#'."""
    return re.sub(r"\d+", "#", normalize(text))


def find_repeating(entries: list[tuple[int, str]], n_pages: int,
                   min_frac: float = MIN_PAGE_FRAC, min_pages: int = MIN_PAGES) -> set[str]:
    """entries: (page, key) of margin blocks. Return keys present on enough distinct pages."""
    pages_by_key: dict[str, set[int]] = defaultdict(set)
    for page, key in entries:
        if key:
            pages_by_key[key].add(page)
    need = max(min_pages, math.ceil(min_frac * n_pages))
    return {k for k, ps in pages_by_key.items() if len(ps) >= need}


_REPEAT_CACHE: dict[tuple, set[str]] = {}


def document_repeating_keys(pdf_path) -> set[str]:
    """Repeating margin keys over the whole document, from the text layer (cached)."""
    st = Path(pdf_path).stat()
    ck = (str(Path(pdf_path).resolve()), st.st_size, st.st_mtime_ns)
    if ck not in _REPEAT_CACHE:
        entries = []
        with pymupdf.open(str(pdf_path)) as doc:
            n = doc.page_count
            for i, page in enumerate(doc, start=1):
                h = page.rect.height
                for b in page.get_text("blocks"):
                    if b[6] == 0 and (b[3] <= h * MARGIN_FRAC or b[1] >= h * (1 - MARGIN_FRAC)):
                        entries.append((i, hf_key(b[4])))
        _REPEAT_CACHE[ck] = find_repeating(entries, n)
    return _REPEAT_CACHE[ck]


def over_real_image(span_bbox, image_rects, page_area: float,
                    background_frac: float = BACKGROUND_FRAC) -> bool:
    """True if the span centre lies inside a non-background raster image."""
    r = pymupdf.Rect(span_bbox)
    c = (r.tl + r.br) * 0.5
    for im in image_rects:
        im = pymupdf.Rect(im)
        if im.get_area() < page_area * background_frac and im.contains(c):
            return True
    return False


def _line_text(line) -> str:
    return " ".join(s["text"].strip() for s in (line.get("spans") or []) if s["text"].strip()).strip()


def is_label_cluster(lines) -> bool:
    """Diagram labels rather than prose: many short lines, none ending in sentence punctuation (general rule)."""
    texts = [_line_text(l) for l in lines]
    texts = [t for t in texts if t]
    if len(texts) < LABEL_MIN_LINES:
        return False
    if any(t.rstrip("\"'”’)]").endswith(_SENT_END) for t in texts):
        return False
    return statistics.median(len(t.split()) for t in texts) <= LABEL_MAX_MEDIAN_WORDS


def _lines_bbox(lines, fallback):
    xs0, ys0, xs1, ys1 = [], [], [], []
    for l in lines:
        for s in (l.get("spans") or []):
            x0, y0, x1, y1 = s["bbox"]
            xs0.append(x0); ys0.append(y0); xs1.append(x1); ys1.append(y1)
    if not xs0:
        return fallback
    return (min(xs0), min(ys0), max(xs1), max(ys1))


def _textlayer_text_in_box(page, bbox, used: set[int]) -> str:
    """Fallback for boxes the layout model returned without any text lines (seen on
    e.g. coraquest-questbook p13): take unused text-layer words whose centre is in the box."""
    lines: dict[tuple, list[str]] = {}
    for i, (x0, y0, x1, y1, w, bn, ln, _wn) in enumerate(page.get_text("words")):
        if i in used or not w.strip():
            continue
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if bbox[0] <= cx <= bbox[2] and bbox[1] <= cy <= bbox[3]:
            used.add(i)
            lines.setdefault((bn, ln), []).append(w)
    return "\n".join(" ".join(ws) for ws in lines.values())


@register
class PyMuPDFLayoutParser:
    name = "pymupdf_layout"

    def __init__(self, figure_blocks: bool = False):
        self.last_failures: list[int] = []
        self.figure_blocks = figure_blocks

    # -- layout extraction -------------------------------------------------
    @staticmethod
    def _to_json(pdf_path, page_idx0: list[int] | None) -> dict:
        import pymupdf.layout  # noqa: F401  (activates layout model)
        import pymupdf4llm
        with contextlib.redirect_stdout(io.StringIO()):
            data = pymupdf4llm.to_json(str(pdf_path), pages=page_idx0, use_ocr=False)
        return json.loads(data) if isinstance(data, str) else data

    def _layout_pages(self, pdf_path, page_nums: list[int]) -> dict[int, list[dict]]:
        out: dict[int, list[dict]] = {}
        try:
            data = self._to_json(pdf_path, [p - 1 for p in page_nums])
            for pg in data["pages"]:
                out[pg["page_number"]] = pg["boxes"]
            missing = [p for p in page_nums if p not in out]
        except Exception as e:  # noqa: BLE001
            log.warning("layout failed on whole batch (%s); retrying page by page", e)
            missing = list(page_nums)
        for p in missing:
            try:
                data = self._to_json(pdf_path, [p - 1])
                out[p] = data["pages"][0]["boxes"]
            except Exception as e:  # noqa: BLE001
                log.warning("layout failed on page %d: %s", p, e)
        return out

    # -- main --------------------------------------------------------------
    def parse(self, pdf_path, document_id, pages=None) -> list[Block]:
        self.last_failures = []
        with pymupdf.open(str(pdf_path)) as doc:
            page_nums = list(pages) if pages is not None else list(range(1, doc.page_count + 1))
            layout = self._layout_pages(pdf_path, page_nums)
            # items: (page, region, bbox, text, header_level)
            raw: list[tuple[int, str, tuple, str, int | None]] = []
            page_h: dict[int, float] = {}
            for pno in page_nums:
                page = doc[pno - 1]
                page_h[pno] = page.rect.height
                if pno not in layout:
                    self.last_failures.append(pno)
                    for b in TextLayerParser().parse(pdf_path, document_id, pages=[pno]):
                        raw.append((pno, b.region, tuple(b.bbox), b.text, None))
                    continue
                page_area = page.rect.get_area()
                imgs = [i["bbox"] for i in page.get_image_info()]
                used: set[int] = set()
                for box in layout[pno]:
                    raw.extend(self._convert_box(pno, box, imgs, page_area, page, used, self.figure_blocks))

        def in_margin(pno, bbox):
            h = page_h[pno]
            return bbox[3] <= h * MARGIN_FRAC or bbox[1] >= h * (1 - MARGIN_FRAC)

        repeating = document_repeating_keys(pdf_path)

        blocks: list[Block] = []
        idx_on_page: dict[int, int] = defaultdict(int)
        for order, (pno, region, bbox, text, hl) in enumerate(raw):
            if in_margin(pno, bbox) and hf_key(text) in repeating:
                region = "header_footer"
            if region != "title":
                hl = None
            i = idx_on_page[pno]
            idx_on_page[pno] += 1
            blocks.append(Block(
                id=f"{document_id}:{self.name}:p{pno}:b{i}", document_id=document_id, page=pno,
                bbox=tuple(float(v) for v in bbox), text=text, region=region, header_level=hl,
                section_path=[], parser=self.name, order=order))
        return blocks

    @staticmethod
    def _convert_box(pno, box, imgs, page_area, page=None, used=None, figure_blocks=False):
        bbox = (box["x0"], box["y0"], box["x1"], box["y1"])
        region = BOXCLASS_TO_REGION.get(box["boxclass"], "text")
        lines = [l for l in (box.get("textlines") or []) if _line_text(l)]
        if region == "picture":
            on, off = [], []
            for l in lines:
                spans = [s for s in (l.get("spans") or []) if s["text"].strip()]
                n_on = sum(over_real_image(s["bbox"], imgs, page_area) for s in spans)
                (on if n_on * 2 >= len(spans) else off).append(l)
            res = []
            if on:
                res.append((pno, "picture", _lines_bbox(on, bbox),
                            "\n".join(_line_text(l) for l in on), None))
            if off:
                res.append((pno, "figure" if figure_blocks else "text", _lines_bbox(off, bbox),
                            "\n".join(_line_text(l) for l in off), None))
            return res
        text = "\n".join(_line_text(l) for l in lines).strip()
        if not text and region != "table" and page is not None:
            text = _textlayer_text_in_box(page, bbox, used if used is not None else set())
        if not text and region == "table" and isinstance(box.get("table"), dict):
            text = str(box["table"].get("markdown", "")).strip()
        if not text:
            return []
        hl = (box.get("header_level") or 1) if region == "title" else None
        if figure_blocks and box["boxclass"] == "text" and is_label_cluster(lines):
            region = "figure"
        return [(pno, region, bbox, text, hl)]
