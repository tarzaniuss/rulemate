"""Docling adapter: DocumentConverter (layout + TableFormer, no OCR) -> Block.

Docling label -> Block.region
    title, section_header          -> title   (header_level = item.level if set, else 1)
    text, paragraph, list_item, footnote, formula, code, reference and
    unknown labels                 -> text
    caption                        -> caption
    table, document_index          -> table   (text = markdown export of the table)
    picture, chart                 -> picture (text = joined text, usually empty;
                                              blocks with empty text are dropped)
    page_header, page_footer       -> header_footer (furniture layer is included)

Coordinates: Docling gives BOTTOMLEFT points; converted to PyMuPDF top-left
points using the page height from the DoclingDocument. An item spanning
several pages yields one Block per provenance entry. section_path is left
empty (filled by chunking).

Robustness (T2.3b): Docling's threaded pipeline can stall or die natively on
Windows (main thread waits forever in `get_batch`). Therefore the conversion
runs in a persistent worker *process* (spawn). The WHOLE document is converted
once; the parent keeps the raw items of the last document (keyed by sha256) and
serves page subsets from it. If a document exceeds its time budget
(DOCLING_TIMEOUT_BASE_S + DOCLING_TIMEOUT_PER_PAGE_S * pages) or the worker dies,
the worker is killed and restarted, the error is logged, all requested pages go
to `self.last_failures` and [] is returned. Pass `isolate=False` to run in-process.
"""
from __future__ import annotations

import hashlib
import logging
import multiprocessing as mp
import os
from collections import defaultdict

from ragrules.parsing.base import register
from ragrules.schemas import Block

log = logging.getLogger(__name__)

LABEL_TO_REGION = {
    "title": "title", "section_header": "title",
    "text": "text", "paragraph": "text", "list_item": "text", "footnote": "text",
    "formula": "text", "code": "text", "reference": "text",
    "caption": "caption",
    "table": "table", "document_index": "table",
    "picture": "picture", "chart": "picture",
    "page_header": "header_footer", "page_footer": "header_footer",
}
TIMEOUT_BASE_S = float(os.environ.get("DOCLING_TIMEOUT_BASE_S", 120))
TIMEOUT_PER_PAGE_S = float(os.environ.get("DOCLING_TIMEOUT_PER_PAGE_S", 20))
NUM_THREADS = int(os.environ.get("DOCLING_NUM_THREADS", 4))


def to_topleft(bbox: tuple[float, float, float, float], page_h: float) -> tuple[float, float, float, float]:
    """(l, b, r, t) in BOTTOMLEFT points -> (x0, y0, x1, y1) top-left."""
    l, b, r, t = bbox
    y0, y1 = page_h - t, page_h - b
    return (float(l), float(min(y0, y1)), float(r), float(max(y0, y1)))


def _build_converter():
    os.environ.setdefault("TQDM_DISABLE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    import torch
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import AcceleratorOptions, PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption
    opts = PdfPipelineOptions()
    opts.do_ocr = False
    opts.do_table_structure = True
    opts.accelerator_options = AcceleratorOptions(
        device="cuda" if torch.cuda.is_available() else "cpu", num_threads=NUM_THREADS)
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})


def _extract_raw(converter, pdf_path):
    """Convert the whole PDF. Returns (raw, doc_pages); raw items are
    (page, region, bbox_topleft, text, header_level)."""
    from docling_core.types.doc import ContentLayer
    from docling_core.types.doc.document import TableItem
    res = converter.convert(str(pdf_path), raises_on_error=False)
    doc = res.document
    if str(getattr(res.status, "value", res.status)).lower() not in ("success", "partial_success"):
        raise RuntimeError(f"docling status {res.status}")
    raw = []
    for item, _lvl in doc.iterate_items(included_content_layers=set(ContentLayer),
                                        with_groups=False):
        label = getattr(item.label, "value", str(item.label))
        region = LABEL_TO_REGION.get(label, "text")
        try:
            if isinstance(item, TableItem):
                text = item.export_to_markdown(doc=doc).strip()
            else:
                text = (getattr(item, "text", "") or "").strip()
        except Exception as e:  # noqa: BLE001
            log.warning("docling text export failed (%s): %s", label, e)
            text = (getattr(item, "text", "") or "").strip()
        if not text:
            continue
        hl = (getattr(item, "level", None) or 1) if region == "title" else None
        for prov in item.prov:
            page = doc.pages.get(prov.page_no)
            if page is None:
                continue
            bb = prov.bbox
            if getattr(bb.coord_origin, "name", "") == "TOPLEFT":
                box = (float(bb.l), float(min(bb.t, bb.b)), float(bb.r), float(max(bb.t, bb.b)))
            else:
                box = to_topleft((bb.l, bb.b, bb.r, bb.t), page.size.height)
            raw.append((prov.page_no, region, box, text, hl))
    return raw, sorted(doc.pages)


def _worker(conn):
    converter = None
    while True:
        try:
            pdf = conn.recv()
        except EOFError:
            return
        if pdf is None:
            return
        try:
            if converter is None:
                converter = _build_converter()
            conn.send(("ok", _extract_raw(converter, pdf)))
        except BaseException as e:  # noqa: BLE001
            conn.send(("err", f"{type(e).__name__}: {e}"))


def _sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@register
class DoclingParser:
    name = "docling"

    def __init__(self, isolate: bool = True):
        self.last_failures: list[int] = []
        self.isolate = isolate
        self._converter = None
        self._proc = None
        self._conn = None
        self._cache: tuple[str, list, list[int]] | None = None  # (sha256, raw, doc pages)

    # -- worker process ----------------------------------------------------
    def _stop_worker(self):
        if self._proc is not None:
            if self._proc.is_alive():
                self._proc.kill()
            self._proc.join(5)
        self._proc = self._conn = None

    def close(self):
        if self._conn is not None:
            try:
                self._conn.send(None)
            except Exception:  # noqa: BLE001
                pass
        self._stop_worker()

    def __del__(self):
        try:
            self._stop_worker()
        except Exception:  # noqa: BLE001
            pass

    def _convert_isolated(self, pdf_path, n_pages: int):
        if self._proc is None or not self._proc.is_alive():
            self._stop_worker()
            ctx = mp.get_context("spawn")
            parent, child = ctx.Pipe()
            self._proc = ctx.Process(target=_worker, args=(child,), daemon=True)
            self._proc.start()
            child.close()
            self._conn = parent
        self._conn.send(str(pdf_path))
        budget = TIMEOUT_BASE_S + TIMEOUT_PER_PAGE_S * n_pages
        if not self._conn.poll(budget):
            self._stop_worker()
            raise TimeoutError(f"docling timeout after {budget:.0f}s")
        try:
            kind, payload = self._conn.recv()
        except (EOFError, OSError) as e:
            self._stop_worker()
            raise RuntimeError(f"docling worker died: {e}") from e
        if kind == "err":
            raise RuntimeError(payload)
        return payload

    # -- main --------------------------------------------------------------
    def parse(self, pdf_path, document_id, pages=None) -> list[Block]:
        self.last_failures = []
        wanted = sorted(set(pages)) if pages is not None else None
        try:
            sha = _sha256(pdf_path)
            if self._cache is None or self._cache[0] != sha:
                self._cache = None
                if self.isolate:
                    import pymupdf
                    with pymupdf.open(str(pdf_path)) as d:
                        n = d.page_count
                    raw, doc_pages = self._convert_isolated(pdf_path, n)
                else:
                    if self._converter is None:
                        self._converter = _build_converter()
                    raw, doc_pages = _extract_raw(self._converter, pdf_path)
                self._cache = (sha, raw, doc_pages)
            _sha, raw, doc_pages = self._cache
        except Exception as e:  # noqa: BLE001
            log.warning("docling failed on %s: %s", pdf_path, e)
            self.last_failures = list(wanted) if wanted else [0]
            return []

        sel = [r for r in raw if wanted is None or r[0] in wanted]
        blocks: list[Block] = []
        idx_on_page: dict[int, int] = defaultdict(int)
        for order, (pno, region, box, text, hl) in enumerate(sel):
            i = idx_on_page[pno]
            idx_on_page[pno] += 1
            blocks.append(Block(
                id=f"{document_id}:{self.name}:p{pno}:b{i}", document_id=document_id, page=pno,
                bbox=box, text=text, region=region, header_level=hl,
                section_path=[], parser=self.name, order=order))
        if wanted:
            self.last_failures = [p for p in wanted if p not in doc_pages]
        return blocks
