"""OCR for scanned PDFs (no text layer): every page is rendered and recognised by Tesseract (through PyMuPDF), the
result is a PDF that looks the same and has an invisible text layer at the original page size. The rest of the
preparation (parse, chunks, quotes, highlights) then works on that text layer as on any PDF.

The original scan is kept next to it as `<id>.scan.pdf`. Recognition errors are possible, so a document prepared this
way is marked (`documents.is_scan` stays true while its status is ready) and the UI says the text was recognised."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from ..config import get_settings

log = logging.getLogger("rulesapp.ingest")

DPI = 300
_DEFAULT_DIRS = (r"C:\Program Files\Tesseract-OCR\tessdata", "/usr/share/tesseract-ocr/5/tessdata",
                 "/usr/share/tesseract-ocr/4.00/tessdata", "/usr/share/tessdata")


def tessdata_dir() -> Path | None:
    """Tesseract language data: OCR_TESSDATA setting, TESSDATA_PREFIX, or a standard install location."""
    for d in (get_settings().OCR_TESSDATA, os.environ.get("TESSDATA_PREFIX"), *_DEFAULT_DIRS):
        if d and Path(d).is_dir():
            return Path(d)
    return None


def languages(tessdata: Path) -> str:
    """The configured languages that are installed (e.g. "ukr+eng"); "" if none."""
    want = [x for x in get_settings().OCR_LANGS.split("+") if x]
    return "+".join(x for x in want if (tessdata / f"{x}.traineddata").exists())


def available() -> bool:
    s = get_settings()
    td = tessdata_dir() if s.OCR_ENABLED else None
    return bool(td and languages(td))


def ocr_pdf(src: Path, dst: Path, dpi: int = DPI) -> int:
    """Write `dst`: `src` with an OCR text layer, same page sizes. Returns the number of recognised words."""
    import pymupdf

    from ..pdf.fitz_lock import FITZ_LOCK
    td = tessdata_dir()
    if td is None:
        raise RuntimeError("OCR: Tesseract language data not found")
    langs = languages(td)
    if not langs:
        raise RuntimeError(f"OCR: none of the languages {get_settings().OCR_LANGS!r} is installed in {td}")
    os.environ["TESSDATA_PREFIX"] = str(td)
    words = pages = 0
    tmp = dst.with_suffix(".ocr.part")
    with FITZ_LOCK:
        doc, out = pymupdf.open(str(src)), pymupdf.open()
    try:
        for i in range(doc.page_count):
            with FITZ_LOCK:                        # one page at a time: page images of other requests are not blocked
                page = doc[i]
                pix = page.get_pixmap(dpi=dpi)
                with pymupdf.open("pdf", pix.pdfocr_tobytes(language=langs)) as one:
                    p = out.new_page(width=page.rect.width, height=page.rect.height)
                    p.show_pdf_page(p.rect, one, 0)
                    words += len(p.get_text().split())
                    pages += 1
        with FITZ_LOCK:
            out.save(str(tmp), garbage=3, deflate=True)
    finally:
        with FITZ_LOCK:
            doc.close()
            out.close()
    tmp.replace(dst)
    log.info("OCR %s: %d pages, %d words (%s)", src.name, pages, words, langs)
    return words
