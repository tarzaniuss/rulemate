"""Figure-region detection for figure descriptions (experiments/figure_descriptions.yaml). No LLM, no DB, no per-game rules.

Sources: layout picture boxes (given by the caller, from the pymupdf_layout parser), raster images, vector drawing
clusters, label-like text clusters (given by the caller). Boxes are padded, merged, filtered by size and by the
"decorative" rule (no text and no digits inside or next to the region), and cropped for the vision model."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pymupdf

PAD_MERGE = 0.0
GAP_MERGE = 4.0
MAX_MERGED_FRAC = 0.3          # merged region <= this share of the page
MAX_ASPECT = 8.0
SMALL_AREA = 2500.0
HEAD_GAP = 10.0
MIN_SIDE = 24.0
MIN_AREA = 900.0
BACKGROUND_FRAC = 0.35          # a box this large is a page / panel background, not a figure
DRAW_MERGE = 6.0
DRAW_MIN_ITEMS = 12
DRAW_MIN_AREA = 6000.0
ADJ = 40.0                     # "adjacent" distance for the decorative rule and the context
CROP_PAD = 14.0
CROP_PAD_SMALL = 40.0
SMALL_SIDE = 150.0
CROP_DPI = 170
CROP_MAX_PX = 1100
CONTEXT_WORDS = 300


@dataclass
class Region:
    page: int
    bbox: tuple[float, float, float, float]
    sources: list[str] = field(default_factory=list)
    text_inside: str = ""
    n_digits: int = 0
    title: str = ""
    context: str = ""


def _rect(b) -> pymupdf.Rect:
    return pymupdf.Rect(*[float(v) for v in b])


def merge_boxes(boxes: list[tuple[pymupdf.Rect, set[str]]], gap: float = GAP_MERGE,
                max_area: float = float("inf")) -> list[tuple[pymupdf.Rect, set[str]]]:
    """Repeatedly merge boxes that overlap or lie closer than `gap` (after the PAD_MERGE padding of each); a merge that
    would make a box larger than `max_area` is refused (decorations chain a whole page together otherwise)."""
    items = [(pymupdf.Rect(r), set(s)) for r, s in boxes]
    changed = True
    while changed:
        changed = False
        out: list[tuple[pymupdf.Rect, set[str]]] = []
        for r, s in items:
            for k, (r2, s2) in enumerate(out):
                e = PAD_MERGE + gap / 2 + 0.01           # epsilon: boxes whose edges are exactly `gap` apart merge
                a = pymupdf.Rect(r.x0 - e, r.y0 - e, r.x1 + e, r.y1 + e)
                if (a.intersects(r2) or a.contains(r2)) and (r2 | r).get_area() <= max_area:
                    out[k] = (r2 | r, s2 | s)
                    changed = True
                    break
            else:
                out.append((r, s))
        items = out
    return items


def drawing_clusters(page: pymupdf.Page) -> list[pymupdf.Rect]:
    """Vector drawings merged within DRAW_MERGE pt; kept if they have >= DRAW_MIN_ITEMS items and a large enough area."""
    boxes = []
    for d in page.get_drawings():
        r = d.get("rect")
        if r is None or r.is_empty and r.width == 0 and r.height == 0:
            continue
        r = pymupdf.Rect(r)
        if r.width > page.rect.width * 0.95 and r.height > page.rect.height * 0.95:
            continue                                   # page background
        boxes.append(r)
    clusters: list[list] = []                          # [rect, n_items]
    for r in boxes:
        grown = pymupdf.Rect(r.x0 - DRAW_MERGE, r.y0 - DRAW_MERGE, r.x1 + DRAW_MERGE, r.y1 + DRAW_MERGE)
        hit = [c for c in clusters if grown.intersects(c[0])]
        if not hit:
            clusters.append([pymupdf.Rect(r), 1])
            continue
        base = hit[0]
        base[0] |= r
        base[1] += 1
        for c in hit[1:]:
            base[0] |= c[0]
            base[1] += c[1]
            clusters.remove(c)
    return [c[0] for c in clusters if c[1] >= DRAW_MIN_ITEMS and c[0].get_area() >= DRAW_MIN_AREA]


def heading_lines(page: pymupdf.Page) -> list[pymupdf.Rect]:
    """Lines that are bold or set larger than the page's median font size (heading-like)."""
    sizes, cand = [], []
    for b in page.get_text("dict")["blocks"]:
        if b.get("type") != 0:
            continue
        for l in b["lines"]:
            sp = [s for s in l["spans"] if s["text"].strip()]
            if not sp:
                continue
            sizes += [s["size"] for s in sp]
            cand.append((pymupdf.Rect(l["bbox"]), max(s["size"] for s in sp), any(s["flags"] & 16 for s in sp)))
    if not sizes:
        return []
    sizes.sort()
    med = sizes[len(sizes) // 2]
    return [r for r, size, bold in cand if bold or size >= med * 1.15]


def text_lines(page: pymupdf.Page) -> list[tuple[pymupdf.Rect, str]]:
    out = []
    for b in page.get_text("dict")["blocks"]:
        if b.get("type") != 0:
            continue
        for l in b["lines"]:
            t = " ".join(s["text"].strip() for s in l["spans"] if s["text"].strip())
            if t:
                out.append((pymupdf.Rect(l["bbox"]), t))
    return out


def _near(r: pymupdf.Rect, box: pymupdf.Rect, dist: float) -> bool:
    return pymupdf.Rect(box.x0 - dist, box.y0 - dist, box.x1 + dist, box.y1 + dist).intersects(r)


def detect_page(page: pymupdf.Page, pno: int, layout_boxes: list[dict] | None = None,
                label_boxes: list[tuple[float, float, float, float]] | None = None) -> tuple[list[Region], dict]:
    """Regions of one page + counts per source. layout_boxes: raw pymupdf_layout boxes of the page (or None)."""
    area = page.rect.get_area()
    cand: list[tuple[pymupdf.Rect, set[str]]] = []
    counts = {"layout_picture": 0, "raster": 0, "drawing": 0, "label": 0}
    for b in layout_boxes or []:
        if b.get("boxclass") == "picture":
            if _rect((b["x0"], b["y0"], b["x1"], b["y1"])).get_area() >= area * BACKGROUND_FRAC:
                continue
            cand.append((_rect((b["x0"], b["y0"], b["x1"], b["y1"])), {"layout_picture"}))
            counts["layout_picture"] += 1
    for im in page.get_image_info():
        r = pymupdf.Rect(im["bbox"])
        if r.get_area() >= area * BACKGROUND_FRAC or r.is_empty:
            continue
        if r.width < MIN_SIDE or r.height < MIN_SIDE or r.get_area() < MIN_AREA:
            continue                                   # tiles, slivers and inline icons are not merged in
        cand.append((r, {"raster"}))
        counts["raster"] += 1
    for r in drawing_clusters(page):
        if r.get_area() >= area * BACKGROUND_FRAC:
            continue
        cand.append((r, {"drawing"}))
        counts["drawing"] += 1
    for lb in label_boxes or []:
        cand.append((_rect(lb), {"label"}))
        counts["label"] += 1
    cand = [(r & page.rect, s) for r, s in cand]
    cand = [(r, s) for r, s in cand if not r.is_empty]
    # layout pictures / label clusters are the semantic boxes; rasters and drawings only add what they do not cover
    # (a page of sliced background images would otherwise chain into one page-sized box)
    prim = merge_boxes([c for c in cand if c[1] & {"layout_picture", "label"}], max_area=area * MAX_MERGED_FRAC)
    rest = [c for c in cand if not (c[1] & {"layout_picture", "label"})
            and not any((c[0] & p[0]).get_area() >= 0.5 * c[0].get_area() for p in prim)]
    merged = prim + merge_boxes(rest, max_area=area * MAX_MERGED_FRAC)
    lines = text_lines(page)
    heads = heading_lines(page)
    regions: list[Region] = []
    for r, srcs in merged:
        if r.width < MIN_SIDE or r.height < MIN_SIDE or r.get_area() < MIN_AREA:
            continue
        if max(r.width, r.height) > MAX_ASPECT * min(r.width, r.height):
            continue                                   # strips and rules, not figures
        if r.get_area() < SMALL_AREA and not any(_near(h, r, HEAD_GAP) for h in heads):
            continue                                   # a small icon counts only next to a heading-like line
        inside = [t for lr, t in lines if r.intersects(lr) and (lr & r).get_area() >= 0.5 * lr.get_area()]
        around = [t for lr, t in lines if _near(lr, r, ADJ)]
        if not any(re.search(r"\w", t) for t in around):
            continue                                   # decorative: no text and no digits inside or adjacent
        regions.append(Region(pno, tuple(round(v, 1) for v in r), sorted(srcs), "\n".join(inside),
                              sum(ch.isdigit() for t in inside for ch in t)))
    regions.sort(key=lambda g: (g.bbox[1], g.bbox[0]))
    return regions, counts


def crop_box(page: pymupdf.Page, bbox) -> pymupdf.Rect:
    r = _rect(bbox)
    if r.get_area() < SMALL_AREA:        # an icon: include the heading it belongs to (and its continuation lines)
        heads = heading_lines(page)
        for _ in range(4):
            near = [h for h in heads if _near(h, r, HEAD_GAP) and (h | r).width < 400]
            grown = pymupdf.Rect(r)
            for h in near:
                grown |= h
            if grown == r:
                break
            r = grown
    pad = CROP_PAD_SMALL if min(r.width, r.height) < SMALL_SIDE else CROP_PAD
    return pymupdf.Rect(r.x0 - pad, r.y0 - pad, r.x1 + pad, r.y1 + pad) & page.rect


def render_crop(page: pymupdf.Page, bbox) -> bytes:
    """PNG bytes of the padded region, 170 dpi, longest side <= CROP_MAX_PX."""
    clip = crop_box(page, bbox)
    dpi = CROP_DPI
    longest = max(clip.width, clip.height) * dpi / 72
    if longest > CROP_MAX_PX:
        dpi = max(30, int(dpi * CROP_MAX_PX / longest))
    return page.get_pixmap(dpi=dpi, clip=clip, alpha=False).tobytes("png")


def attach_context(page: pymupdf.Page, region: Region, titles: list[tuple[float, str]] | None = None) -> Region:
    """Nearest title above the region + text lines inside / within ADJ pt (<= CONTEXT_WORDS words, reading order)."""
    r = _rect(region.bbox)
    ls = [(lr, t) for lr, t in text_lines(page) if _near(lr, r, ADJ)]
    ls.sort(key=lambda x: (round(x[0].y0 / 4), x[0].x0))
    words: list[str] = []
    for _, t in ls:
        words += t.split()
    region.context = " ".join(words[:CONTEXT_WORDS])
    above = [(y, t) for y, t in (titles or []) if y <= r.y1]
    region.title = max(above, key=lambda x: x[0])[1] if above else ""
    return region
