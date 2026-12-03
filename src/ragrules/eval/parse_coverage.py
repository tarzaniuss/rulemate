"""Parsing coverage vs. the PDF text layer, on word multisets (Counter)."""
from __future__ import annotations

import statistics
from collections import Counter

from ragrules.schemas import Block
from ragrules.textnorm import words

LOST_OK_PCT = 1.0  # a page is "good" if lost_pct <= this


MIN_FONT_PT = 4.0
MAX_DIR_Y = 0.3


def content_reference_words(page_dict: dict) -> list[str]:
    """Reference words without decoration: spans with font size < MIN_FONT_PT and lines of
    rotated (non-horizontal, abs(dir_y) > MAX_DIR_Y) text are dropped.

    `page_dict` = page.get_text("dict"). Words are built per line from the concatenated spans,
    like the full reference (`words(page.get_text("text"))`), only filtered; the multiset of the
    full reference is a superset of this one.
    """
    out: list[str] = []
    for blk in page_dict.get("blocks", []):
        if blk.get("type", 0) != 0:
            continue
        for line in blk.get("lines", []):
            d = line.get("dir", (1.0, 0.0))
            if abs(d[1]) > MAX_DIR_Y:
                continue
            txt = "".join(sp.get("text", "") for sp in line.get("spans", []) if sp.get("size", 99) >= MIN_FONT_PT)
            out.extend(words(txt))
    return out


def page_content_words(pdf_path, page: int) -> list[str]:
    import pymupdf
    with pymupdf.open(pdf_path) as doc:
        return content_reference_words(doc[page - 1].get_text("dict"))


def page_coverage(reference_words: list[str], blocks: list[Block]) -> dict:
    """Compare parser output with the text-layer reference for one page.

    lost: in reference, not found in any block (picture blocks included, so words
    that sit inside pictures are not "lost" but counted in in_pictures).
    invented: in non-picture blocks, absent from the reference.
    in_pictures: reference words found only in region="picture" blocks.
    Percentages are relative to ref_words; an empty reference gives empty_page=True
    and no percentages.
    """
    ref = Counter(reference_words)
    nonpic: Counter = Counter()
    pic: Counter = Counter()
    hf = 0
    for b in blocks:
        w = words(b.text)
        if b.region == "picture":
            pic.update(w)
        else:
            nonpic.update(w)
            if b.region == "header_footer":
                hf += len(w)
    n_ref = len(reference_words)
    missing = ref - nonpic
    in_pictures = sum((missing & pic).values())
    lost = sum((missing - pic).values())
    excess = nonpic - ref
    invented = sum(excess.values())
    # excess copies of words that DO occur in the reference (duplicates) vs words absent from it
    invented_dup = sum(n for w, n in excess.items() if ref[w] > 0)
    invented_new = invented - invented_dup
    out = {
        "ref_words": n_ref, "lost": lost, "invented": invented,
        "in_pictures": in_pictures, "header_footer_words": hf,
        "invented_dup": invented_dup, "invented_new": invented_new,
        "output_words": sum(nonpic.values()),
        "block_words": sum(nonpic.values()) + sum(pic.values()),
        "empty_page": n_ref == 0,
    }
    if n_ref:
        out["lost_pct"] = 100.0 * lost / n_ref
        out["invented_pct"] = 100.0 * invented / n_ref
        out["picture_pct"] = 100.0 * in_pictures / n_ref
        out["invented_dup_pct"] = 100.0 * invented_dup / n_ref
        out["invented_new_pct"] = 100.0 * invented_new / n_ref
    else:
        out["lost_pct"] = out["invented_pct"] = out["picture_pct"] = None
        out["invented_dup_pct"] = out["invented_new_pct"] = None
    return out


def _p95(xs: list[float]) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    k = (len(s) - 1) * 0.95
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def summarize(rows: list[dict]) -> dict:
    """Aggregate per-page rows (as written to results.jsonl) for one parser.

    Rows with a non-empty `error` count as failures (no metrics). Empty pages are
    excluded from the percentages. Total shares are over summed reference words.
    """
    failed = [r for r in rows if r.get("error")]
    ok = [r for r in rows if not r.get("error")]
    scored = [r for r in ok if not r.get("empty_page")]
    lost_pcts = [r["lost_pct"] for r in scored]
    ref_total = sum(r["ref_words"] for r in scored)

    def share(key: str) -> float | None:
        return 100.0 * sum(r[key] for r in scored) / ref_total if ref_total else None

    lat = [r["latency_s"] for r in rows if r.get("latency_s") is not None]
    return {
        "pages": len(rows),
        "failures": len(failed),
        "empty_pages": len(ok) - len(scored),
        "scored_pages": len(scored),
        "lost_pct_mean": statistics.fmean(lost_pcts) if lost_pcts else None,
        "lost_pct_median": statistics.median(lost_pcts) if lost_pcts else None,
        "share_pages_lost_le_1pct": (sum(p <= LOST_OK_PCT for p in lost_pcts) / len(lost_pcts)
                                     if lost_pcts else None),
        "share_pages_lost_le_1pct_all": (sum(p <= LOST_OK_PCT for p in lost_pcts) / len(scored + failed)
                                         if scored + failed else None),
        "lost_total_pct": share("lost"),
        "invented_total_pct": share("invented"),
        "picture_total_pct": share("in_pictures"),
        "sec_per_page_mean": statistics.fmean(lat) if lat else None,
        "sec_per_page_p95": _p95(lat),
    }
