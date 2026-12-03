"""Structural chunking: blocks -> Chunks, identical for every parser.

Sections start at title blocks (short ones); section_path comes from block_section_paths (geometric:
nearest heading above with horizontal overlap, per header level; title blocks without a level count as level 1). Consecutive text blocks are packed into chunks of <= TARGET tokens
(hard cap HARD_CAP). A heading flushes the current chunk only if that chunk already has >= MIN_FLUSH tokens,
otherwise the tiny chunk is merged with the next section (its section_path is the one at its start).
Token count is a word-based estimate (0.75 words per token), no tokenizer needed.

Block order: blocks are sorted stably by (page, order), NOT by the global `order` alone. Some parsers
(old pymupdf_layout) store `order` restarting on every page; sorting by `order` alone then interleaves pages.
Ties keep file order (Python sort is stable). Cross-page policy: a chunk may continue over a page break
(text flows on), but the chunker never reorders pages; chunks spanning > MAX_PAGES_WARN pages are logged
as a warning (pages_span_warnings) because that signals an ordering problem, not a layout property.
"""
from __future__ import annotations

import logging
import re
import unicodedata

from ragrules.schemas import Block, Chunk

TARGET = 350
HARD_CAP = 512
MIN_FLUSH = 80
MAX_HEADING_WORDS = 15
MAX_PAGES_WARN = 2
log = logging.getLogger(__name__)
SKIP_REGIONS = {"header_footer", "picture"}
_SENT = re.compile(r"(?<=[.!?…:;])[\"'”’)\]]*\s+(?=\S)")


def sort_blocks(blocks: list[Block]) -> list[Block]:
    """Stable reading-order sort: by page, then by `order` (ties keep file order)."""
    return sorted(blocks, key=lambda b: (b.page, b.order))


def pages_span_warnings(chunks: list[Chunk], max_pages: int = MAX_PAGES_WARN) -> list[Chunk]:
    """Chunks whose page range (max-min+1) exceeds max_pages; logs a warning per document."""
    bad = [c for c in chunks if c.pages and (max(c.pages) - min(c.pages) + 1) > max_pages]
    if bad:
        log.warning("%s: %d chunk(s) span more than %d pages (first: %s) - check block order",
                    bad[0].document_id, len(bad), max_pages, bad[0].id)
    return bad


def est_tokens(text: str) -> int:
    return int(round(len(text.split()) / 0.75))


def _is_heading(b: Block) -> bool:
    return b.region == "title" and 0 < len(b.text.split()) <= MAX_HEADING_WORDS


def _split_text(text: str, target: int, hard: int) -> list[str]:
    """Split an oversized block at sentence ends; sentences longer than the hard cap at word boundaries."""
    sents = [s for s in _SENT.split(text) if s.strip()]
    pieces: list[str] = []
    for s in sents:
        if est_tokens(s) > hard:
            w = s.split()
            step = int(hard * 0.75)
            pieces += [" ".join(w[i:i + step]) for i in range(0, len(w), step)]
        else:
            pieces.append(s)
    out, cur = [], ""
    for p in pieces:
        if cur and est_tokens(cur + " " + p) > target:
            out.append(cur)
            cur = p
        else:
            cur = (cur + " " + p).strip()
    if cur:
        out.append(cur)
    return out


def clean_heading_text(s: str) -> str:
    """Remove parser noise from a heading before it enters a section_path (rule is document-independent).

    Applied only with the T3.4 flag `clean_headings`. Removes: everything after a hair space U+200A (the text
    layer appends a bullet/dingbat glyph there), symbol/private-use/unassigned characters and the replacement
    char (dingbat bullets), and a standalone capital "Y" token (the dingbat arrow glyph "Trade Y",
    "Road Y Requires") when other words remain. Newlines become spaces. Genuine single letters such as
    "Age I" or "Illustration A" are kept: only the dingbat letter Y is dropped."""
    s = s.split(" ", 1)[0]
    s = "".join(" " if unicodedata.category(ch)[0] == "Z" or ch in "\r\n\t" else
                ("" if unicodedata.category(ch) in ("So", "Co", "Cn", "Cs") or ch in "•�" else ch)
                for ch in s)
    toks = s.split()
    if len(toks) > 1:
        toks = [t for t in toks if t != "Y"] or toks
    return " ".join(toks)


def chunk_blocks(blocks: list[Block], method: str = "structural", target: int = TARGET,
                 hard_cap: int = HARD_CAP, min_flush: int = MIN_FLUSH, *,
                 heading_flush_level: int | None = None, split_on_path_change: bool = False,
                 clean_headings: bool = False, figure_chunks: bool = False,
                 geometric_break: bool = False, column_order: bool = False,
                 title_box_break: bool = False) -> list[Chunk]:
    """Defaults reproduce the original behaviour (identical chunks and ids). T3.4 flags, all off by default:

    heading_flush_level=N   a heading with header_level <= N (untyped = 1) ALWAYS starts a new chunk, even when
                            the current chunk is shorter than min_flush (no merging of tiny chunks across such
                            headings; N=1 only top-level headings, N=9 every heading).
    split_on_path_change    a non-heading block whose section path differs from the previous block's path
                            starts a new chunk (e.g. a jump to another column / section without a title block).
    clean_headings          headings are cleaned by clean_heading_text before building section_path.
    figure_chunks           blocks with region "figure" (diagram labels, see parsing/pymupdf_layout) stay out of the main
                            chunks; each becomes its own small chunk with id <doc>:<method>:fig:<k> (appended after the
                            main chunks, so main chunk ids are unchanged). Off: "figure" blocks are chunked like text.
    geometric_break         a block on the same page as the previous block that has no horizontal overlap with it and
                            starts above it (jump to another column / box) starts a new chunk.
    column_order            blocks of each page are read column by column (XY-cut, chunking/reading_order.py) instead of
                            the parser's order (zig-zag by height on some two-column pages).
    title_box_break         a layout title box too long to count as a heading (a box lead-in such as "If you have
                            upgraded X, ...") still opens a new chunk, so a box's lead-in stays with its own body."""
    blocks = sort_blocks(blocks)
    if column_order:
        from ragrules.chunking.reading_order import column_reading_order
        blocks = column_reading_order(blocks)
    if not blocks:
        return []
    doc = blocks[0].document_id
    chunks: list[Chunk] = []
    paths = block_section_paths(
        [b.model_copy(update={"region": "text"}) if b.region == "figure" else b for b in blocks] if figure_chunks
        else blocks, clean=clean_headings)
    figs: list[Chunk] = []
    prev_main: Block | None = None
    last_path: list[str] | None = None
    cur: list[tuple[str, Block]] = []
    cur_path: list[str] = []

    def cur_tokens() -> int:
        return est_tokens(" ".join(t for t, _ in cur))

    def flush():
        nonlocal cur
        if not cur:
            return
        text = "\n".join(t for t, _ in cur).strip()
        ids: list[str] = []
        pages: list[int] = []
        for _, b in cur:
            if b.id not in ids:
                ids.append(b.id)
            if b.page not in pages:
                pages.append(b.page)
        if text:
            chunks.append(Chunk(id=f"{doc}:{method}:{len(chunks)}", document_id=doc, method=method,
                                block_ids=ids, pages=sorted(pages), section_path=list(cur_path), text=text))
        cur = []

    for b in blocks:
        if b.region in SKIP_REGIONS or not b.text.strip():
            continue
        text = b.text.strip()
        if figure_chunks and b.region == "figure":
            for piece in (_split_text(text, target, hard_cap) if est_tokens(text) > target else [text]):
                figs.append(Chunk(id=f"{doc}:{method}:fig:{len(figs)}", document_id=doc, method=method,
                                  block_ids=[b.id], pages=[b.page], section_path=list(paths[b.id]), text=piece))
            continue
        if (geometric_break and cur and prev_main is not None and prev_main.page == b.page
                and _x_overlap(prev_main, b) <= 0 and b.bbox[1] < prev_main.bbox[1] - Y_TOL):
            flush()
        prev_main = b
        if title_box_break and b.region == "title" and not _is_heading(b) and cur:
            flush()
        prev_path, last_path = last_path, paths[b.id]
        if _is_heading(b):
            if cur and (cur_tokens() >= min_flush
                        or (heading_flush_level is not None and (b.header_level or 1) <= heading_flush_level)):
                flush()
            if not cur:
                cur_path = paths[b.id]
            cur.append((text, b))
            continue
        path = paths[b.id]
        if split_on_path_change and cur and prev_path is not None and path != prev_path:
            flush()
        if not cur:
            cur_path = path
        n = est_tokens(text)
        if n > target:
            if cur and cur_tokens() >= min_flush:
                flush()
                cur_path = path
            pieces = _split_text(text, target, hard_cap)
            for i, p in enumerate(pieces):
                if cur and cur_tokens() + est_tokens(p) > target:
                    flush()
                    cur_path = path
                cur.append((p, b))
                if i < len(pieces) - 1:
                    flush()
                    cur_path = path
            continue
        if cur and cur_tokens() + n > target:
            flush()
            cur_path = path
        cur.append((text, b))
    flush()
    chunks += figs
    pages_span_warnings(chunks)
    return chunks


# Geometric section_path constants, taken from prototype/chunks.py BEFORE the evaluation run (not tuned):
# a heading owns a block if it is above the block's top edge (heading y0 < block y0 - Y_TOL), or on the same line
# (|dy| <= Y_TOL, the prototype's "y0 <= block y0 + 2") and earlier in reading order (tie-break added to the prototype
# rule so that degenerate/equal boxes fall back to reading order), and, for levels >= 2, overlaps the block horizontally by more than X_OVERLAP pt. Level 1 needs no overlap.
Y_TOL = 2.0
X_OVERLAP = 10.0


def _x_overlap(a: Block, b: Block) -> float:
    return min(a.bbox[2], b.bbox[2]) - max(a.bbox[0], b.bbox[0])


def block_section_paths(blocks: list[Block], clean: bool = False) -> dict[str, list[str]]:
    """Heading path in force at every non-skipped block, by geometry (prototype/chunks.py rule).

    On the block's own page, for each header level the owner is the nearest heading of that level above the
    block (same line: earlier in reading order) that overlaps it horizontally by > X_OVERLAP pt (level 1: any column).
    A level-L owner located above the chosen level-(L-1) owner is dropped (it belongs to an earlier section).
    A two-column page therefore does not pass a left-column sub-heading to right-column blocks. Levels with no
    owner on the page are inherited from the sequential heading stack at the end of the previous pages (as long
    as no heading of a shallower level has been chosen on this page). A heading block's own path ends with itself.
    Title blocks without a level count as level 1. Used for chunk section_path and for scoring on gold blocks.
    clean=True passes heading texts through clean_heading_text (T3.4, off by default)."""
    def ht(b: Block) -> str:
        t = " ".join(b.text.split())
        return (clean_heading_text(t) or t) if clean else t

    ordered = [b for b in sort_blocks(blocks) if b.region not in SKIP_REGIONS and b.text.strip()]
    by_page: dict[int, list[Block]] = {}
    for b in ordered:
        by_page.setdefault(b.page, []).append(b)
    out: dict[str, list[str]] = {}
    carry: list[tuple[int, str]] = []          # sequential stack at the end of the previous pages
    for page in sorted(by_page):
        blks = by_page[page]
        heads = [h for h in blks if _is_heading(h)]
        for b in blks:
            own = (b.header_level or 1) if _is_heading(b) else None
            max_lvl = (own - 1) if own else max([h.header_level or 1 for h in heads] + [lv for lv, _ in carry] + [0])
            path: list[tuple[int, str]] = []
            parent: Block | None = None
            on_page = False
            for lvl in range(1, max_lvl + 1):
                cands = [h for h in heads if h is not b and (h.header_level or 1) == lvl
                         and (h.bbox[1] < b.bbox[1] - Y_TOL
                              or (abs(h.bbox[1] - b.bbox[1]) <= Y_TOL and h.order < b.order))
                         and (lvl == 1 or _x_overlap(b, h) > X_OVERLAP)
                         and (parent is None or (h.bbox[1], h.order) >= (parent.bbox[1], parent.order))]
                if cands:
                    h = max(cands, key=lambda c: (c.bbox[1], c.order))
                    path.append((lvl, ht(h)))
                    parent, on_page = h, True
                elif not on_page:
                    path += [(lv, t) for lv, t in carry if lv == lvl]
            if own:
                path.append((own, ht(b)))
            out[b.id] = [t for _, t in path] or list(b.section_path)
        for h in heads:                       # update the sequential stack with this page's headings
            lvl = h.header_level or 1
            while carry and carry[-1][0] >= lvl:
                carry.pop()
            carry.append((lvl, ht(h)))
    return out
