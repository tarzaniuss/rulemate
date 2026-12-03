"""Naive baseline: PyMuPDF text layer, one PyMuPDF text block -> one Block."""
from __future__ import annotations

from pathlib import Path

import pymupdf

from ragrules.parsing.base import register
from ragrules.schemas import Block
from ragrules.textnorm import words


@register
class TextLayerParser:
    name = "textlayer"

    def parse(self, pdf_path, document_id, pages=None) -> list[Block]:
        blocks: list[Block] = []
        order = 0
        with pymupdf.open(str(pdf_path)) as doc:
            page_nums = pages if pages is not None else range(1, doc.page_count + 1)
            for pno in page_nums:
                page = doc[pno - 1]
                idx = 0
                for b in page.get_text("dict", sort=True)["blocks"]:
                    if b.get("type") != 0:
                        continue
                    lines = []
                    for ln in b.get("lines", []):
                        s = "".join(sp["text"] for sp in ln.get("spans", [])).strip()
                        if s:
                            lines.append(s)
                    text = "\n".join(lines).strip()
                    if not text:
                        continue
                    x0, y0, x1, y1 = b["bbox"]
                    blocks.append(Block(
                        id=f"{document_id}:textlayer:p{pno}:b{idx}",
                        document_id=document_id, page=pno,
                        bbox=(x0, y0, x1, y1), text=text, region="text",
                        header_level=None, section_path=[], parser=self.name, order=order,
                    ))
                    idx += 1
                    order += 1
        return blocks


def page_words(pdf_path: str | Path, page: int) -> list[str]:
    """Normalised words of the PDF text layer for a 1-based page."""
    with pymupdf.open(str(pdf_path)) as doc:
        return words(doc[page - 1].get_text("text"))
