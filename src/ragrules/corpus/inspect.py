"""PDF inspection: page count, scan flag, own language detection (lingua)."""
from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF

SCAN_MIN_CHARS = 50
SCAN_PAGE_SHARE = 0.5
LANG_PAGES = 10
_detector = None


def _get_detector():
    global _detector
    if _detector is None:
        from lingua import LanguageDetectorBuilder
        _detector = LanguageDetectorBuilder.from_all_languages().build()
    return _detector


def detect_language(text: str) -> str:
    """ISO 639-1 code ('en', 'uk', ...) or 'unknown' when text is too short."""
    if len(text.split()) < 5:
        return "unknown"
    lang = _get_detector().detect_language_of(text)
    return lang.iso_code_639_1.name.lower() if lang else "unknown"


def inspect_pdf(path: Path) -> dict:
    """Return {pages, is_scan, language}. Scan = more than 50% of pages with < 50 chars of text."""
    with fitz.open(path) as doc:
        n = doc.page_count
        low = 0
        sample: list[str] = []
        for i, page in enumerate(doc):
            t = page.get_text()
            if len(t.strip()) < SCAN_MIN_CHARS:
                low += 1
            if i < LANG_PAGES:
                sample.append(t)
    is_scan = n > 0 and low / n > SCAN_PAGE_SHARE
    lang = "unknown" if is_scan else detect_language(" ".join(sample))
    return {"pages": n, "is_scan": is_scan, "language": lang}
