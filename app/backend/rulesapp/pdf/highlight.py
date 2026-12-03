"""Find a quote on a PDF page, graded: exact (search_for / word alignment) -> approx (best block/line window by
word coverage) -> [chunk region, decided in the API from stored chunk boxes] -> none."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf as fitz

from ragrules.textnorm import normalize, prenormalize

EXACT_MIN = 0.9    # all (>= 90%) content words found, only spread over several blocks/lines: shown as exact
APPROX_MIN = 0.6    # share of the quote's content words a block/line window must contain
MAX_WINDOW_LINES = 60


def _merge_lines(rects: list[fitz.Rect]) -> list[fitz.Rect]:
    """Union rects that sit on the same text line (overlapping vertically, in reading order)."""
    out: list[fitz.Rect] = []
    for r in rects:
        if out:
            p = out[-1]
            overlap = min(p.y1, r.y1) - max(p.y0, r.y0)
            if overlap > 0.5 * min(p.height, r.height) and r.x0 <= p.x1 + 12 and r.x1 >= p.x0:
                out[-1] = p | r
                continue
        out.append(fitz.Rect(r))
    return out


def _page_tokens(page: fitz.Page, sort: bool = True) -> tuple[list[str], list[fitz.Rect]]:
    toks: list[str] = []
    rects: list[fitz.Rect] = []
    for w in page.get_text("words", sort=sort):
        r = fitz.Rect(w[:4])
        for t in normalize(w[4]).split():
            toks.append(t)
            rects.append(r)
    return toks, rects


_HYPHENS = "-‐‑­"


def _joined_tokens(page: fitz.Page, sort: bool = True) -> tuple[list[str], list[fitz.Rect], dict[int, fitz.Rect]]:
    """Like _page_tokens, but a word broken at a line end ('две-' / 'рей') becomes ONE token ('дверей').
    Its rect is the first fragment's; the second fragment's rect is in the returned `extra[token_index]`."""
    words = page.get_text("words", sort=sort)
    first_of: dict[tuple[int, int], tuple] = {}
    for w in page.get_text("words", sort=False):
        k = (w[5], w[6])
        if k not in first_of or w[7] < first_of[k][7]:
            first_of[k] = w
    last_of: dict[tuple[int, int], tuple] = {}
    for w in page.get_text("words", sort=False):
        k = (w[5], w[6])
        if k not in last_of or w[7] > last_of[k][7]:
            last_of[k] = w
    join: dict[tuple, tuple] = {}     # (block, line, word) of a line-final fragment -> following fragment
    skip: set[tuple] = set()
    for (b, ln), w in last_of.items():
        nxt = first_of.get((b, ln + 1))
        t = w[4]
        if nxt is None or len(t) < 3 or t[-1] not in _HYPHENS or not t[-2].isalpha() or not nxt[4][:1].isalpha():
            continue
        join[(w[5], w[6], w[7])] = nxt
        skip.add((nxt[5], nxt[6], nxt[7]))
    toks: list[str] = []
    rects: list[fitz.Rect] = []
    extra: dict[int, fitz.Rect] = {}
    for w in words:
        key = (w[5], w[6], w[7])
        if key in skip:
            continue
        r = fitz.Rect(w[:4])
        text = w[4]
        nxt = join.get(key)
        if nxt is not None:
            text = text[:-1] + nxt[4]
        parts = normalize(text).split()
        for t in parts:
            toks.append(t)
            rects.append(r)
        if nxt is not None and parts:
            extra[len(toks) - 1] = fitz.Rect(nxt[:4])
    return toks, rects, extra


def _rects_at(rects: list[fitz.Rect], extra: dict[int, fitz.Rect], idx) -> list[fitz.Rect]:
    out = []
    for k in idx:
        out.append(rects[k])
        if k in extra:
            out.append(extra[k])
    return out


def _find_seq(hay: list[str], needle: list[str]) -> int:
    n = len(needle)
    for i in range(len(hay) - n + 1):
        if hay[i:i + n] == needle:
            return i
    return -1


def _orders(page: fitz.Page, sorts=(False, True)):
    """Token streams to match against: PDF block order and geometric order, each as-is and with line-end
    hyphenated words joined. -> [(tokens, rects, extra)]"""
    out = []
    for sort in sorts:
        t, r = _page_tokens(page, sort=sort)
        out.append((t, r, {}))
        jt, jr, je = _joined_tokens(page, sort=sort)
        if je:
            out.append((jt, jr, je))
    return out


def _by_tokens(page: fitz.Page, qwords: list[str]) -> list[fitz.Rect]:
    """Exact word-sequence match in either reading order (also ignoring 1-letter icon glyphs)."""
    if not qwords:
        return []
    orders = _orders(page)
    for toks, rects, extra in orders:
        i = _find_seq(toks, qwords)
        if i >= 0:
            return _merge_lines(_rects_at(rects, extra, range(i, i + len(qwords))))
    q1 = [t for t in qwords if len(t) > 1 or t.isdigit()]
    if len(q1) >= 3:
        for toks, rects, extra in orders:
            keep = [k for k, t in enumerate(toks) if len(t) > 1 or t.isdigit()]
            i = _find_seq([toks[k] for k in keep], q1)
            if i >= 0:
                return _merge_lines(_rects_at(rects, extra, keep[i:i + len(q1)]))
    return []


def _find_all(hay: list[str], needle: list[str]) -> list[int]:
    n = len(needle)
    return [i for i in range(len(hay) - n + 1) if hay[i:i + n] == needle]


def _partial(toks: list[str], rects: list[fitz.Rect], qwords: list[str],
             extra: dict[int, fitz.Rect] | None = None) -> tuple[float, list[fitz.Rect]]:
    """Cover the quote with exact windows (long first, then short). A window that occurs several times on the
    page is taken where it lies closest to the windows already placed (not at its first occurrence)."""
    extra = extra or {}
    covered = [False] * len(qwords)
    hit: set[int] = set()
    for size in (8, 4):
        if len(qwords) < size:
            continue
        for s in range(0, len(qwords) - size + 1):
            if all(covered[s:s + size]):
                continue
            occ = _find_all(toks, qwords[s:s + size])
            if not occ:
                continue
            if hit and len(occ) > 1:
                j = min(occ, key=lambda o: min(abs(o - h) for h in hit))
            else:
                j = occ[0]
            for k in range(size):
                covered[s + k] = True
                hit.add(j + k)
    return sum(covered) / len(qwords), _merge_lines(_rects_at(rects, extra, sorted(hit)))


_BULLETS = "•·▪●■◦‣*-–—"
_NUMERATOR = re.compile(r"^\s*(?:[%s]+\s*)?(?:(?:\d{1,2}[a-z]?|[A-Za-z]\d{1,2}|[A-Z])[.):]?\s+)*(?=\S)" % re.escape(_BULLETS))
_HYPH_SPACE = re.compile(r"(\w)-\s+(\w)")
_STOP = frozenset("the a an of to and or in on at for with by is are be as it its this that from your you each".split())


def clean_quote(quote: str) -> str:
    quote = quote.replace("�", "")      # corrupted apostrophes in some annotations
    return _HYPH_SPACE.sub(r"\1-\2", quote)   # 'face- down' -> 'face-down'


def strip_numerator(quote: str) -> str:
    """Drop leading step numerators / bullets ('5 ', '5a ', 'C1 ', 'A ', '- ')."""
    return _NUMERATOR.sub("", quote, count=1).lstrip()


def _content(words) -> list[str]:
    return [w for w in words if w not in _STOP and (len(w) > 1 or w.isdigit())]


@dataclass
class Found:
    rects: list[fitz.Rect] = field(default_factory=list)
    kind: str = "none"            # exact | approx | none
    coverage: float | None = None


def _lines(page: fitz.Page):
    """[(block_no, token set, rect)] per text line, in the PDF's block/line order."""
    acc: dict[tuple[int, int], list] = {}
    for w in page.get_text("words", sort=False):
        e = acc.setdefault((w[5], w[6]), [set(), fitz.Rect(w[:4])])
        e[0].update(normalize(w[4]).split())
        e[1] |= fitz.Rect(w[:4])
    return [(k[0], v[0], v[1]) for k, v in sorted(acc.items())]


def approx_rects(page: fitz.Page, qwords: list[str]) -> tuple[float, list[fitz.Rect]]:
    """Best contiguous line window (<= MAX_WINDOW_LINES) by F1 of content-word overlap, then other lines that add
    >= 2 new quote words (text in a separate block / other reading order). -> (recall, one rect per block)."""
    q = set(_content(qwords))
    if len(q) < 2:
        return 0.0, []
    lines = _lines(page)
    n = len(lines)
    best = (0.0, 0.0, 0, 0)  # (f1, recall, i, j)
    for i in range(n):
        allw: set[str] = set()
        for j in range(i, min(n, i + MAX_WINDOW_LINES)):
            allw |= lines[j][1]
            have = q & allw
            rec = len(have) / len(q)
            prec = len(have) / max(1, len(_content(allw)))
            f1 = 2 * rec * prec / (rec + prec) if rec + prec else 0.0
            if f1 > best[0]:
                best = (f1, rec, i, j)
    if best[1] < 0.2:
        return 0.0, []
    _, _, i, j = best
    chosen = set(range(i, j + 1))
    covered = q & set().union(*(lines[k][1] for k in chosen))
    while len(covered) / len(q) < 0.95:
        gain_best, pick = 1, None
        for k in range(n):
            if k not in chosen:
                gain = len((q & lines[k][1]) - covered)
                if gain > gain_best:
                    gain_best, pick = gain, k
        if pick is None:
            break
        chosen.add(pick)
        covered |= q & lines[pick][1]
    recall = len(covered) / len(q)
    if recall < APPROX_MIN:
        return recall, []
    by_block: dict[int, fitz.Rect] = {}
    for k in sorted(chosen):
        b, _, r = lines[k]
        by_block[b] = (by_block[b] | r) if b in by_block else fitz.Rect(r)
    return recall, list(by_block.values())


EXACT_SHARE = 0.97   # final share of quote words inside the returned rects for kind 'exact'
NEAR_X = 120.0       # max horizontal gap (pt) for a loose word to join a highlighted line
MAX_ADD_GAP_LINES = 6   # an added box further than this (line heights) from every matched box is dropped
MAX_LINES_RATIO = 4.0   # refined result covering more than this x the lines the quote needs -> keep the tight one
BLOCK_GAP_LINES = 4  # a block holding >= 2 missing words may be added within this many line heights


def _gap(r: fitz.Rect, o: fitz.Rect) -> tuple[float, float]:
    dx = max(0.0, r.x0 - o.x1, o.x0 - r.x1)
    dy = max(0.0, r.y0 - o.y1, o.y0 - r.y1)
    return dx, dy


def _inside(w: fitz.Rect, rects: list[fitz.Rect]) -> bool:
    cx, cy = (w.x0 + w.x1) / 2, (w.y0 + w.y1) / 2
    return any(r.x0 <= cx <= r.x1 and r.y0 <= cy <= r.y1 for r in rects)


def refine_rects(page: fitz.Page, qwords: list[str], rects: list[fitz.Rect]) -> tuple[list[fitz.Rect], float]:
    """Extend `rects` with quote words left out next to the match (numbers, 1-letter glyphs, a neighbouring line,
    a heading block) and return (rects, coverage). Coverage = share of quote words whose box centre is inside the
    rects, words absent from the page text left out of the denominator."""
    if not rects or not qwords:
        return rects, 0.0
    words = []   # (token, rect, block)
    for w in page.get_text("words", sort=False):
        r = fitz.Rect(w[:4])
        for t in normalize(w[4]).split():
            words.append((t, r, w[5]))
    qc = Counter(qwords)
    onpage = Counter(t for t, _, _ in words)
    need = {w: min(n, onpage[w]) for w, n in qc.items()}
    denom = sum(need.values())
    if denom == 0:
        return rects, 0.0
    rects = list(rects)
    orig = list(rects)

    def missing() -> Counter:
        have = Counter(t for t, r, _ in words if t in need and _inside(r, rects))
        return Counter({w: n - have[w] for w, n in need.items() if n > have[w]})

    miss = missing()
    if miss:
        hit_blocks = {b for _, r, b in words if _inside(r, rects)}
        cand = []
        for t, r, b in words:
            if t not in miss or _inside(r, rects):
                continue
            h = r.height
            near = None
            for q in rects:
                dx, dy = _gap(r, q)
                if dy <= h and dx <= NEAR_X:        # same line / one adjacent line
                    near = min(near, dx + dy) if near is not None else dx + dy
            if near is None and b in hit_blocks:     # same block, but never far from the match (a block can be a column)
                dy_near = min(_gap(r, q)[1] for q in rects)
                if dy_near <= BLOCK_GAP_LINES * h:
                    near = 1e3
            if near is not None:
                cand.append((near, t, r))
        cand.sort(key=lambda c: c[0])
        add = []
        for _, t, r in cand:
            if miss[t] > 0:
                miss[t] -= 1
                add.append(r)
        if add:
            rects = rects + add
        miss = missing()
    if sum(miss.values()) >= 2:   # heading / side-panel block close to the match
        blocks: dict[int, list] = {}
        for t, r, b in words:
            blocks.setdefault(b, []).append((t, r))
        while sum(miss.values()) >= 2:
            best = None
            for b, ws in blocks.items():
                if any(_inside(r, rects) for _, r in ws):
                    continue
                m = miss.copy()
                got: list[fitz.Rect] = []
                for t, r in ws:
                    if m[t] > 0:
                        m[t] -= 1
                        got.append(r)
                gain = len(got)
                u = fitz.Rect(ws[0][1])
                for _, r in ws:
                    u |= r
                dist = min(_gap(u, q)[1] for q in rects)
                lh = max(r.height for _, r in ws)
                if gain >= 2 and dist <= BLOCK_GAP_LINES * lh and (best is None or gain > best[0]):
                    best = (gain, got)     # only the quote's own words, never the block's other lines
            if best is None:
                break
            rects.extend(best[1])
            miss = missing()
    # consistency: an added box must stay close to the match (legit additions in the 371-citation scan: <= 4.6 line
    # heights; strays were 9.5 and 13.5)
    rects = orig + [r for r in rects[len(orig):]
                    if min(_gap(r, q)[1] for q in orig) <= MAX_ADD_GAP_LINES * max(r.height, 1.0)]
    have = Counter(t for t, r, _ in words if t in need and _inside(r, rects))
    got = sum(min(n, have[w]) for w, n in need.items())
    return _merge_lines(rects), round(got / denom, 3)


def _line_count(page: fitz.Page, rects: list[fitz.Rect]) -> tuple[float, float]:
    """(lines highlighted, lines the quote should need) -- the second from the page's own median line height
    and words-per-line; quote length is passed through `_expected` by the caller."""
    ws = page.get_text("words", sort=False)
    if not ws:
        return 0.0, 1.0
    hs = sorted(w[3] - w[1] for w in ws)
    lh = max(hs[len(hs) // 2], 1.0)
    return float(sum(max(1, round(r.height / lh)) for r in rects)), lh


def _words_per_line(page: fitz.Page) -> float:
    per: Counter = Counter((w[5], w[6]) for w in page.get_text("words", sort=False))
    vals = sorted(per.values())
    return float(vals[len(vals) // 2]) if vals else 8.0


def _finish(page: fitz.Page, qw: list[str], f: Found) -> Found:
    if f.kind == "none" or not f.rects:
        return f
    rects, cov = refine_rects(page, qw, f.rects)
    if cov <= 0:
        return f
    if len(rects) > len(f.rects):     # guard: refinement must not blow the highlight up beyond what the quote can fill
        expected = max(1.0, len(qw) / _words_per_line(page))
        n_new, _ = _line_count(page, rects)
        n_old, _ = _line_count(page, f.rects)
        if n_new / expected > MAX_LINES_RATIO and n_new - n_old >= 3:
            return f
    return Found(rects, "exact" if cov >= EXACT_SHARE else "approx", cov)


def find_quote(page: fitz.Page, quote: str) -> Found:
    f = _find_quote(page, quote)
    qw = normalize(clean_quote(quote)).split()
    return _finish(page, qw, f)


def _find_quote(page: fitz.Page, quote: str) -> Found:
    quote = clean_quote(quote)
    variants = [quote]
    stripped = strip_numerator(quote)
    if stripped and stripped != quote:
        variants.append(stripped)
    for v in variants:
        q = prenormalize(v)
        if not q:
            continue
        rects = list(page.search_for(q))
        if rects:
            return Found(_merge_lines(rects), "exact", 1.0)
        rects = _by_tokens(page, normalize(v).split())
        if rects:
            return Found(rects, "exact", 1.0)
    qw = normalize(variants[-1]).split()
    cands: list[tuple[float, int, list[fitz.Rect]]] = []
    if qw:
        for toks, rects, extra in _orders(page, (False,)):
            cov, found = _partial(toks, rects, qw, extra)
            if cov >= APPROX_MIN and found:
                cands.append((cov, 1, found))
        rec, found = approx_rects(page, qw)
        if rec >= APPROX_MIN and found:
            cands.append((rec, 0, found))
    if cands:
        cov, _, rects = max(cands, key=lambda c: (round(c[0], 3), c[1]))
        cov = round(min(cov, 1.0), 3)
        return Found(rects, "exact" if cov >= EXACT_MIN else "approx", cov)
    return Found()


def find_quote_rects(page: fitz.Page, quote: str) -> list[fitz.Rect]:
    """Rects for exact and approx matches (legacy helper)."""
    return find_quote(page, quote).rects


@dataclass
class HighlightResult:
    rects: list[tuple[float, float, float, float]]
    page_size: tuple[float, float]
    kind: str
    coverage: float | None


def highlight_pdf_ex(path: Path, page_no: int, quote: str) -> HighlightResult | None:
    with fitz.open(path) as doc:
        if not 1 <= page_no <= doc.page_count:
            return None
        pg = doc[page_no - 1]
        f = find_quote(pg, quote)
        return HighlightResult([(r.x0, r.y0, r.x1, r.y1) for r in f.rects],
                               (pg.rect.width, pg.rect.height), f.kind, f.coverage)


def highlight_pdf(path: Path, page_no: int, quote: str):
    """Return (rects, (w, h)) for 1-based page, or None if the page is out of range."""
    r = highlight_pdf_ex(path, page_no, quote)
    return None if r is None else (r.rects, r.page_size)


# ---------- chunk region (level 3) ----------

def quote_recall(quote: str, text: str) -> float:
    """Share of the quote's content words present in `text`."""
    q = set(_content(normalize(strip_numerator(clean_quote(quote))).split()))
    if not q:
        return 0.0
    return len(q & set(normalize(text).split())) / len(q)


def pick_chunk_region(quote: str, page: int, chunks: list[tuple[str, str, dict | None]],
                      chunk_id: str | None = None, min_recall: float = 0.5):
    """chunks: [(id, text, bbox)] of one document. Returns (chunk_id, rects) or None.
    Uses `chunk_id` when given (if the quote is plausibly in its text), else the most similar chunk on the page."""
    if chunk_id:   # the chunk that verified the quote: its own region wins, whatever the word overlap
        for cid, _t, bbox in chunks:
            if cid == chunk_id and (bbox or {}).get(str(page)):
                return cid, [tuple(b) for b in bbox[str(page)]]
    best = None
    for cid, text, bbox in chunks:
        boxes = (bbox or {}).get(str(page))
        if not boxes:
            continue
        rec = quote_recall(quote, text)
        if rec < min_recall:
            continue
        score = rec + (1.0 if cid == chunk_id else 0.0)
        if best is None or score > best[0]:
            best = (score, cid, boxes)
    if best is None:
        return None
    return best[1], [tuple(b) for b in best[2]]
