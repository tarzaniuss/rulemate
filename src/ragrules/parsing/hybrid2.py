"""layout_residual2: pymupdf_layout2 + a stricter, word-level residual.

Same as layout_residual (hybrid.py: geometric + word-verified selection of text-layer spans not
covered by the layout output, reading-order insertion after the anchor block of the same column,
header_footer rule), with two differences:

1. Base parser is pymupdf_layout2 (picture text re-labelled as title/text), not pymupdf_layout.
2. Dedup at word granularity: for every page need[w] = max(0, count_ref(w) - count_output(w)),
   where ref = words of the PDF text layer (page.get_text("text")) and output = all words of the
   layout2 blocks of the page (any region). Residual tokens are walked in residual order and a
   token is kept only while need[w] > 0 (then need[w] -= 1). So after merging, no word occurs
   more often than in the reference *because of the residual* (residual never raises a word's
   count above the reference count; copies already present in the layout output are not duplicated).
   Lines/blocks that become empty are dropped. A residual block whose kept tokens are all
   <= 2 characters is kept as region="picture" (not text: it cannot help retrieval, but the
   words are not counted as lost); header_footer blocks stay header_footer.
`last_residual_stats` counts the residual blocks/words after filtering.
"""
from __future__ import annotations

from collections import Counter

from ragrules.parsing.base import register
from ragrules.parsing.hybrid import LayoutTextResidualParser
from ragrules.parsing.pymupdf_layout2 import PyMuPDFLayout2Parser
from ragrules.textnorm import words


def dedup_residual(residual: list[tuple], need: Counter) -> list[tuple]:
    """residual: tuples (x0,y0,x1,y1,text,region). Returns filtered tuples; mutates `need`."""
    out = []
    for x0, y0, x1, y1, text, region in residual:
        lines = []
        for ln in text.split("\n"):
            kept = []
            for tok in ln.split():
                ws = words(tok)
                if not ws:
                    continue
                c = Counter(ws)
                if all(need[w] >= n for w, n in c.items()):
                    for w, n in c.items():
                        need[w] -= n
                    kept.append(tok)
            if kept:
                lines.append(" ".join(kept))
        if not lines:
            continue
        new_text = "\n".join(lines)
        if region == "text" and all(len(t) <= 2 for t in new_text.split()):
            region = "picture"
        out.append((x0, y0, x1, y1, new_text, region))
    return out


@register
class LayoutTextResidual2Parser(LayoutTextResidualParser):
    name = "layout_residual2"

    def __init__(self, base=None, verify_words: bool = True):
        super().__init__(base=base if base is not None else PyMuPDF2(), verify_words=verify_words)

    @staticmethod
    def _residual(page, pno, lay, repeating, verify_words=True):
        cand = LayoutTextResidualParser._residual(page, pno, lay, repeating, verify_words)
        if not cand:
            return cand
        need = Counter(words(page.get_text("text")))
        need.subtract(Counter(w for b in lay for w in words(b.text)))
        need = Counter({w: n for w, n in need.items() if n > 0})
        return dedup_residual(cand, need)


def PyMuPDF2():
    return PyMuPDFLayout2Parser()
