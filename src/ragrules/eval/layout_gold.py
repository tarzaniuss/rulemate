"""Evaluate parser output (list[Block]) against the layout gold (annotations/parsing/*.json).

Rules (also written into summary.md):
- Matching: gold block -> parser blocks of the same page; score = intersection area / gold area;
  threshold 0.5; the parser block with the largest score wins (ties: larger IoU). No pair = "not found".
- Headings are scored at heading-line level (title blocks + `heading_text` of fused blocks).
- Ambiguous gold blocks are excluded from the main numbers.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from ragrules.schemas import Block
from ragrules.textnorm import words

REGIONS = ["text", "title", "sidebar", "caption", "table", "picture", "header_footer"]
MATCH_THR = 0.5
WORD_THR = 0.8


# ---------------------------------------------------------------- geometry / matching
def _area(b) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _inter(a, b) -> float:
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def cover_score(gold_bbox, parser_bbox) -> float:
    """Share of the gold block's area covered by the parser block."""
    ga = _area(gold_bbox)
    if ga <= 0:  # degenerate gold box: fall back to point-in-box
        cx, cy = (gold_bbox[0] + gold_bbox[2]) / 2, (gold_bbox[1] + gold_bbox[3]) / 2
        return 1.0 if parser_bbox[0] <= cx <= parser_bbox[2] and parser_bbox[1] <= cy <= parser_bbox[3] else 0.0
    return _inter(gold_bbox, parser_bbox) / ga


def _iou(a, b) -> float:
    i = _inter(a, b)
    u = _area(a) + _area(b) - i
    return i / u if u > 0 else 0.0


def match_block(gold_bbox, parser_blocks: list[Block], thr: float = MATCH_THR) -> Block | None:
    best, key = None, (-1.0, -1.0)
    for pb in parser_blocks:
        c = cover_score(gold_bbox, pb.bbox)
        if c < thr:
            continue
        k = (round(c, 6), _iou(gold_bbox, pb.bbox))
        if k > key:
            best, key = pb, k
    return best


# ---------------------------------------------------------------- headings
def clean_heading(s: str) -> str:
    # text layer appends a bullet glyph after a hair space ("2. Trade<U+200A>Y"); drop it
    return re.sub(" .*$", "", s, flags=re.S).strip()


def word_recall(heading: str, text: str) -> float:
    hw = Counter(words(clean_heading(heading)))
    if not hw:
        return 0.0
    tw = Counter(words(text))
    return sum(min(n, tw[w]) for w, n in hw.items()) / sum(hw.values())


def word_precision(heading: str, text: str) -> float:
    """Share of the parser block's words that belong to the heading."""
    tw = words(text)
    if not tw:
        return 0.0
    hw = Counter(words(clean_heading(heading)))
    t = Counter(tw)
    return sum(min(n, hw[w]) for w, n in t.items()) / len(tw)


def gold_headings(gold_blocks: list[dict]) -> list[dict]:
    """One entry per heading line: {text, bbox, level, fused, ambiguous}."""
    out = []
    for b in gold_blocks:
        ht = b.get("heading_text")
        hts = [ht] if isinstance(ht, str) else list(ht or [])
        if b["region"] == "title" and not hts:
            out.append(dict(text=b.get("text_preview", ""), bbox=b["bbox"], level=b.get("header_level"),
                            fused=False, ambiguous=bool(b.get("ambiguous"))))
        for i, h in enumerate(hts):
            # the block level belongs to the first heading line of a title block only
            lvl = b.get("header_level") if (i == 0 and b["region"] == "title") else None
            out.append(dict(text=h, bbox=b["bbox"], level=lvl, fused=True, ambiguous=bool(b.get("ambiguous"))))
    return out


def find_heading(h: dict, parser_blocks: list[Block]) -> tuple[Block | None, Block | None]:
    """Return (strict_block, lenient_block) for one gold heading."""
    titles = [p for p in parser_blocks if p.region == "title"]
    if not h["fused"]:
        m = match_block(h["bbox"], titles)
        return m, m
    strict = lenient = None
    sk = lk = -1.0
    for p in titles:
        r = word_recall(h["text"], p.text)
        if r < WORD_THR:
            continue
        if word_precision(h["text"], p.text) >= 0.5 and r > sk:  # heading separated from body
            strict, sk = p, r
        if r > lk:
            lenient, lk = p, r
    return strict, lenient


def level_pairs(found: list[tuple[int | None, int | None]]) -> tuple[int, int]:
    """found = [(gold_level, parser_level)]. Returns (agreeing pairs, pairs with different gold level)."""
    ok = tot = 0
    items = [(g, p) for g, p in found if g is not None and p is not None]
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            dg = items[i][0] - items[j][0]
            if dg == 0:
                continue
            tot += 1
            dp = items[i][1] - items[j][1]
            ok += (dg > 0) == (dp > 0) and dp != 0
    return ok, tot


# ---------------------------------------------------------------- order
def kendall_tau_b(a: list[float], b: list[float]) -> float | None:
    n = len(a)
    if n < 2:
        return None
    c = d = ta = tb = 0
    for i in range(n):
        for j in range(i + 1, n):
            x, y = a[i] - a[j], b[i] - b[j]
            if x == 0 and y == 0:
                continue
            if x == 0:
                ta += 1
            elif y == 0:
                tb += 1
            elif (x > 0) == (y > 0):
                c += 1
            else:
                d += 1
    den = math.sqrt((c + d + ta) * (c + d + tb))
    return None if den == 0 else (c - d) / den


# ---------------------------------------------------------------- region
def macro_accuracy(correct: dict[str, int], total: dict[str, int]) -> float | None:
    accs = [correct.get(r, 0) / total[r] for r in REGIONS if total.get(r, 0) > 0]
    return sum(accs) / len(accs) if accs else None


# ---------------------------------------------------------------- one page
def evaluate_page(gold: dict, parser_blocks: list[Block], include_ambiguous: bool = False) -> dict:
    """Per-page raw counts (summable). `parser_blocks` must be the blocks of this page only."""
    gb = gold["blocks"]
    amb = lambda b: bool(b.get("ambiguous")) and not include_ambiguous  # noqa: E731
    res: dict = {"document_id": gold["document_id"], "page": gold["page"], "n_parser_blocks": len(parser_blocks)}

    matches = {b["block_id"]: match_block(b["bbox"], parser_blocks) for b in gb}
    reg_total, reg_ok = Counter(), Counter()
    conf: dict[str, Counter] = defaultdict(Counter)
    scored = [b for b in gb if not amb(b)]
    res["n_gold_scored"] = len(scored)
    res["n_not_found"] = sum(matches[b["block_id"]] is None for b in scored)
    for b in scored:
        if b.get("heading_text"):  # fused / trailing-heading blocks: not in the confusion matrix
            continue
        m = matches[b["block_id"]]
        pred = m.region if m else "not_found"
        reg_total[b["region"]] += 1
        reg_ok[b["region"]] += pred == b["region"]
        conf[b["region"]][pred] += 1
    res["region_total"], res["region_correct"] = dict(reg_total), dict(reg_ok)
    res["confusion"] = {k: dict(v) for k, v in conf.items()}

    gh = [h for h in gold_headings(gb) if include_ambiguous or not h["ambiguous"]]
    amb_boxes = [b["bbox"] for b in gb if b.get("ambiguous")] if not include_ambiguous else []
    found_pairs = {"strict": [], "lenient": []}
    used = {"strict": set(), "lenient": set()}
    tp = {"strict": 0, "lenient": 0}
    for h in gh:
        s, l = find_heading(h, parser_blocks)
        for mode, p in (("strict", s), ("lenient", l)):
            if p is not None:
                tp[mode] += 1
                used[mode].add(p.id)
                found_pairs[mode].append((h["level"], p.header_level))
    p_titles = [p for p in parser_blocks if p.region == "title"]
    for mode in ("strict", "lenient"):
        fp = 0
        for p in p_titles:
            if p.id in used[mode]:
                continue
            if any(_inter(p.bbox, ab) > 0 for ab in amb_boxes):
                continue  # parser title on an ambiguous gold block: neither right nor wrong
            fp += 1
        res[f"title_{mode}"] = {"tp": tp[mode], "fn": len(gh) - tp[mode], "fp": fp}
    ok, tot = level_pairs(found_pairs["strict"])
    res["level_pairs_ok"], res["level_pairs_total"] = ok, tot
    res["level_parser_has_levels"] = any(p.header_level is not None for p in p_titles)

    go, po = [], []
    for b in gb:
        if b.get("score_order") and b.get("order") is not None and not amb(b):
            m = matches[b["block_id"]]
            if m is not None:
                go.append(b["order"])
                po.append(m.order)
    res["order_n"] = len(go)
    res["kendall_tau"] = kendall_tau_b(go, po)
    return res


# ---------------------------------------------------------------- aggregation
def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p and r else (0.0 if p is not None and r is not None else None)
    return {"precision": p, "recall": r, "f1": f}


def aggregate(pages: list[dict]) -> dict:
    """Aggregate per-page results of one parser (micro for counts, mean over pages for tau)."""
    out: dict = {"n_pages": len(pages)}
    for mode in ("strict", "lenient"):
        tp = sum(p[f"title_{mode}"]["tp"] for p in pages)
        fp = sum(p[f"title_{mode}"]["fp"] for p in pages)
        fn = sum(p[f"title_{mode}"]["fn"] for p in pages)
        out[f"title_{mode}"] = prf(tp, fp, fn)
    lt = sum(p["level_pairs_total"] for p in pages)
    has_levels = any(p["level_parser_has_levels"] for p in pages)
    out["levels_agree"] = (sum(p["level_pairs_ok"] for p in pages) / lt) if (lt and has_levels) else None
    out["level_pairs"] = lt
    rt, rc = Counter(), Counter()
    conf: dict[str, Counter] = defaultdict(Counter)
    for p in pages:
        rt.update(p["region_total"])
        rc.update(p["region_correct"])
        for g, d in p["confusion"].items():
            conf[g].update(d)
    out["region_acc"] = {r: (rc[r] / rt[r] if rt[r] else None) for r in REGIONS}
    out["region_n"] = {r: rt[r] for r in REGIONS}
    out["region_macro"] = macro_accuracy(rc, rt)
    out["confusion"] = {k: dict(v) for k, v in conf.items()}
    taus = [p["kendall_tau"] for p in pages if p["kendall_tau"] is not None]
    out["kendall_tau"] = sum(taus) / len(taus) if taus else None
    out["tau_pages"] = len(taus)
    n = sum(p["n_gold_scored"] for p in pages)
    out["not_found_pct"] = 100 * sum(p["n_not_found"] for p in pages) / n if n else None
    return out


def load_gold(gold_dir: str | Path) -> list[dict]:
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(Path(gold_dir).glob("*_p*.json"))]
