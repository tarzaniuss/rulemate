"""Locate which reference words a parser lost (same multiset logic as `page_coverage`).

Each PDF text-layer token (text, bbox) is normalised with `words`; every normalised word
consumes one unit of the same word from the non-picture blocks (blocks containing the token
centre first, then any block), then from picture blocks. Words that find no unit are lost.
Totals per word equal those of `page_coverage` (lost / in_pictures).
"""
from __future__ import annotations

from collections import Counter

from ragrules.schemas import Block
from ragrules.textnorm import words


def _inside(bbox, x: float, y: float, pad: float = 2.0) -> bool:
    return bbox[0] - pad <= x <= bbox[2] + pad and bbox[1] - pad <= y <= bbox[3] + pad


def locate_lost_words(tokens: list[tuple[str, tuple]], blocks: list[Block]) -> dict:
    """tokens: [(raw_text, (x0,y0,x1,y1))] from the PDF text layer.

    Returns {"lost": [bbox], "in_pictures": [bbox], "found": [bbox], "ref_words": int}
    (one entry per normalised word; a token that normalises to nothing is skipped).
    """
    nonpic = [(b.bbox, Counter(words(b.text))) for b in blocks if b.region != "picture"]
    pic = Counter()
    for b in blocks:
        if b.region == "picture":
            pic.update(words(b.text))
    glob: Counter = Counter()
    for _, c in nonpic:
        glob.update(c)
    out = {"lost": [], "in_pictures": [], "found": [], "ref_words": 0}
    # first pass: tokens inside a block that holds the word
    pending = []
    for raw, bb in tokens:
        cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
        for w in words(raw):
            out["ref_words"] += 1
            done = False
            for bbox, c in nonpic:
                if c[w] > 0 and _inside(bbox, cx, cy):
                    c[w] -= 1
                    glob[w] -= 1
                    out["found"].append(bb)
                    done = True
                    break
            if not done:
                pending.append((w, bb))
    for w, bb in pending:
        if glob[w] > 0:
            glob[w] -= 1
            out["found"].append(bb)
        elif pic[w] > 0:
            pic[w] -= 1
            out["in_pictures"].append(bb)
        else:
            out["lost"].append(bb)
    return out
