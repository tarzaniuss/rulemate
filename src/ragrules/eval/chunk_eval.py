"""P3 chunking metrics (method-independent reference built from the parser blocks).

Reference sentences: chunking.sentences.block_sentences over the document (reading order by (page, order)).
NOTE: the same splitter is used inside recursive/semantic chunking, so those two methods are slightly
favoured; fixed/structural do not use it.

- sentence_cut_rate (PRIMARY): chunk ends that fall in the middle of a reference sentence, per reference
  sentence (>= 3 words) = share of sentences cut by a chunk boundary (each mid-sentence chunk end cuts exactly
  one sentence). It does not credit overlap: fixed 500/50 repeats the tail in the next chunk, but the boundary
  still cuts the sentence. Clause splits at ':' or ';' inside structural.py's own block splitting count as cuts.
- sentence_lost_rate (secondary): share of sentences not intact inside any single chunk (overlap rescues most
  of them for fixed, so it is uninformative for overlapping chunks).
- end_mid_rate / start_mid_rate: share of chunks whose last (first) <=6 words are not the end (start) of the
  word stream at any reference sentence boundary, i.e. the chunk ends (starts) in the middle of a sentence.
- Token size: structural.est_tokens (0.75 words per token).

section_path correctness (only for the 14 gold pages; gold gives, per block, the text of the nearest governing
heading `section`, not the whole chain). For every gold block that is not ambiguous, not section_continued, not
picture/header_footer and has a `section`: the gold block is matched to a parser block (layout_gold.match_block,
coverage >= 0.5). Two granularities:
  block_*  path in force at that parser block (structural.block_section_paths)       -> P3 criterion
  chunk_*  section_path of the chunk containing the block (path at the START of the chunk, what retrieval sees)
  *_strict = normalised leaf of the path == normalised gold section
  *_fuzzy  = some path element passes heading_match (all words of one inside the other, <= 3 extra words)
  *_leaf_fuzzy = only the leaf passes heading_match; *_cause = see _cause (ok/wording/stray_glyphs/ancestor/wrong_path/unmatched)
A gold block with no matching parser block (or in no chunk) is wrong and reported as unmatched.
"""
from __future__ import annotations

import statistics

from ragrules.chunking.sentences import block_sentences
from ragrules.chunking.structural import block_section_paths, est_tokens
from ragrules.eval.layout_gold import clean_heading, match_block
from ragrules.schemas import Block, Chunk
from ragrules.textnorm import normalize

MIN_WORDS = 3
TAIL = 6


def ref_sentences(blocks: list[Block]) -> list[tuple[str, list[int]]]:
    """(normalised text, pages) of ALL reference sentences in reading order (short ones too: they are needed
    for chunk-edge detection; sentences with < MIN_WORDS words are not counted as cut candidates)."""
    out = []
    for s in block_sentences(blocks):
        n = normalize(s.text)
        if n:
            out.append((n, sorted({b.page for b in s.blocks})))
    return out


def _edges(refs):
    """Sentence starts/ends: first/last TAIL words of the word stream beginning at (ending at) each sentence,
    so a chunk that starts with a short heading followed by body text is still recognised."""
    wp = [n.split() for n, _ in refs]
    tails, heads = set(), set()
    for i in range(len(wp)):
        ahead = [w for ws in wp[i:i + 3] for w in ws]
        heads.add(" ".join(ahead[:TAIL]))
        back = [w for ws in wp[max(0, i - 2):i + 1] for w in ws]
        tails.add(" ".join(back[-TAIL:]))
    return tails, heads


def chunk_boundary_metrics(chunks: list[Chunk], refs: list[tuple[str, list[int]]],
                           pages: set[int] | None = None) -> dict:
    """Metrics restricted to sentences/chunks touching `pages` (None = all)."""
    cn = [normalize(c.text) for c in chunks]
    sel_c = [i for i, c in enumerate(chunks) if pages is None or set(c.pages) & pages]
    sel_s = [(n, p) for n, p in refs
             if (pages is None or set(p) & pages) and len(n.split()) >= MIN_WORDS]
    tails, heads = _edges(refs)
    joined = [" " + c + " " for c in cn]
    lost = sum(not any((" " + n + " ") in j for j in joined) for n, _ in sel_s)
    end_mid = start_mid = 0
    for i in sel_c:
        w = cn[i].split()
        if not w:
            continue
        end_mid += " ".join(w[-TAIL:]) not in tails
        start_mid += " ".join(w[:TAIL]) not in heads
    toks = sorted(est_tokens(chunks[i].text) for i in sel_c)
    n_s, n_c = len(sel_s), len(sel_c)
    return {
        "n_chunks": n_c, "n_sentences": n_s, "sentences_lost": lost, "chunk_ends_mid": end_mid,
        "sentence_cut_rate": end_mid / n_s if n_s else None,
        "sentence_lost_rate": lost / n_s if n_s else None,
        "end_mid_rate": end_mid / n_c if n_c else None,
        "start_mid_rate": start_mid / n_c if n_c else None,
        "tokens_median": statistics.median(toks) if toks else None,
        "tokens_p95": _pct(toks, 95), "tokens_max": toks[-1] if toks else None,
    }


def _pct(sorted_vals: list[float], q: float):
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * q / 100
    lo = int(k)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def heading_match(gold: str, pred: str, max_extra: int = 3) -> bool:
    """Fuzzy equality of normalised headings: all words of one are contained in the other, <= max_extra extra
    words (covers 'bird powers' vs 'bird powers food related', stray glyphs like '2 trade y')."""
    g, p = set(gold.split()), set(pred.split())
    if not g or not p:
        return False
    return (g <= p and len(p - g) <= max_extra) or (p <= g and len(g - p) <= max_extra)


def _cause(gold: str, path: list[str], matched: bool) -> str:
    """Why a gold block's section is (not) reproduced. Looks at the LEAF (nearest heading) of the path:
    ok            leaf equals the gold section
    wording       leaf is a longer/shorter wording of the gold heading (heading_match passes; extra words are real
                  words, e.g. 'bird powers' vs 'bird powers food related') -> matching problem, not a path error
    stray_glyphs  heading_match passes and all differing tokens are single characters/digits (parser noise in the
                  heading text, e.g. '2 trade y') -> parser text noise, not a path error
    ancestor      the gold heading is in the path but not as the leaf (path too deep: a wrong sub-heading in force)
    wrong_path    no path element matches the gold section (wrong heading in force / no heading)
    unmatched     no parser block (or no chunk) for the gold block"""
    if not matched:
        return "unmatched"
    if not path:
        return "wrong_path"
    leaf = path[-1]
    if leaf == gold:
        return "ok"
    if heading_match(gold, leaf):
        diff = set(gold.split()) ^ set(leaf.split())
        return "stray_glyphs" if all(len(t) <= 1 or t.isdigit() for t in diff) else "wording"
    if any(heading_match(gold, x) for x in path[:-1]):
        return "ancestor"
    return "wrong_path"


def section_correctness(gold: dict, blocks: list[Block], chunks: list[Chunk]) -> list[dict]:
    """Per scored gold block: dict(gold_block, gold, matched, block_/chunk_ leaf|strict|fuzzy)."""
    page_blocks = [b for b in blocks if b.page == gold["page"]]
    first_chunk: dict[str, Chunk] = {}
    for c in chunks:
        for bid in c.block_ids:
            first_chunk.setdefault(bid, c)
    bpaths = block_section_paths(blocks)
    rows = []
    for g in gold["blocks"]:
        if g.get("ambiguous") or g.get("section_continued") or not g.get("section"):
            continue
        if g["region"] in ("picture", "header_footer"):
            continue
        gs = normalize(clean_heading(g["section"]))
        pb = match_block(g["bbox"], page_blocks)
        row = {"gold_block": g["block_id"], "gold": gs}
        for tag, raw in (("block", bpaths.get(pb.id) if pb else None),
                         ("chunk", first_chunk[pb.id].section_path if pb and pb.id in first_chunk else None)):
            path = [normalize(clean_heading(x)) for x in raw] if raw else []
            row[f"{tag}_leaf"] = path[-1] if path else None
            row[f"{tag}_strict"] = bool(path) and path[-1] == gs
            row[f"{tag}_fuzzy"] = any(heading_match(gs, x) for x in path)
            row[f"{tag}_leaf_fuzzy"] = bool(path) and heading_match(gs, path[-1])
            row[f"{tag}_cause"] = _cause(gs, path, raw is not None)
        row["matched"] = pb is not None and pb.id in first_chunk
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------------------------------------------
# T3.4  "nearest heading" metric (criterion and definitions fixed BEFORE the numbers were seen; do not tune).
#
# Question answered: does the chunk that holds a gold block carry the right NEAREST heading (last element of its
# section_path)? This is what a graph / retrieval context would use. Population: the same 243 gold blocks as above
# (gold block with a non-empty `section`, not ambiguous, not section_continued, not picture/header_footer); the
# denominator is ALL of them, a gold block with no parser block or no chunk counts as wrong ("unmatched").
# Chunk containing the block = first chunk whose block_ids has the matched parser block.
# pred variants (all take the LAST element of a path):
#   chunk_start  path of the chunk (= path of its first block; what the real system stores)          PRIMARY
#   chunk_end    path in force at the chunk's LAST block (block_section_paths)
#   block        path in force at the matched block itself (parser quality without chunking effects)
# Comparison (canon): gold -> clean_heading (drops the bullet glyph after a hair space) -> NFKC, lowercase, no
# punctuation, collapsed spaces. Pred is normalised the same way, then trailing junk is removed: trailing 1-letter
# tokens (not digits) are dropped from pred when the gold does not end with the same token ("3 build y" -> "3 build").
#   strict = equal token lists, OR equal after removing all spaces ("dra w cards" == "draw cards")
#   soft   = strict OR one word set is a subset of the other with <= 2 extra words
#            ("bird powers: food related" vs "bird powers" is soft, NOT strict)
# Ancestors of the path are never accepted. leaf_fuzzy (old metric, heading_match with <= 3 extra words on the
# leaf) is reported for comparison.
# Causes of a failure (first that applies): unmatched | multi_section (block's own path is right but the chunk's
# is not: chunk spans several sections) | wording (soft only) | heading_not_title (a parser block on that page whose
# text equals the gold heading exists but is not a title) | ancestor | wrong_path.
# ---------------------------------------------------------------------------------------------------------------
def canon_heading(s: str) -> str:
    return normalize(clean_heading(s))


def _strip_junk(tokens: list[str], gold_tokens: list[str]) -> list[str]:
    t = list(tokens)
    while len(t) > 1 and len(t[-1]) == 1 and t[-1].isalpha() and not (gold_tokens and gold_tokens[-1] == t[-1]):
        t.pop()
    return t


def heading_equal(gold: str, pred: str) -> tuple[bool, bool]:
    """(strict, soft) for raw heading strings, see the block comment above."""
    g = canon_heading(gold).split()
    p = _strip_junk(canon_heading(pred).split(), g)
    if not g or not p:
        return False, False
    strict = g == p or "".join(g) == "".join(p)
    if strict:
        return True, True
    gs, ps = set(g), set(p)
    soft = (gs <= ps and len(ps - gs) <= 2) or (ps <= gs and len(gs - ps) <= 2)
    return False, soft


def nearest_heading_rows(gold: dict, blocks: list[Block], chunks: list[Chunk]) -> list[dict]:
    page_blocks = [b for b in blocks if b.page == gold["page"]]
    first_chunk: dict[str, Chunk] = {}
    for c in chunks:
        for bid in c.block_ids:
            first_chunk.setdefault(bid, c)
    bpaths = block_section_paths(blocks)
    rows = []
    for g in gold["blocks"]:
        if g.get("ambiguous") or g.get("section_continued") or not g.get("section"):
            continue
        if g["region"] in ("picture", "header_footer"):
            continue
        gs = clean_heading(g["section"])
        pb = match_block(g["bbox"], page_blocks)
        ch = first_chunk.get(pb.id) if pb else None
        row = {"gold_block": g["block_id"], "gold": canon_heading(gs), "matched": ch is not None}
        paths = {"block": bpaths.get(pb.id) if pb else None,
                 "chunk_start": ch.section_path if ch else None,
                 "chunk_end": bpaths.get(ch.block_ids[-1]) if ch else None}
        for tag, path in paths.items():
            leaf = path[-1] if path else None
            st, so = heading_equal(gs, leaf) if leaf else (False, False)
            row[f"{tag}_leaf"] = canon_heading(leaf) if leaf else None
            row[f"{tag}_strict"], row[f"{tag}_soft"] = st, so
            row[f"{tag}_leaf_fuzzy"] = bool(leaf) and heading_match(canon_heading(gs), canon_heading(leaf))
            row[f"{tag}_ancestor"] = bool(path) and not so and any(heading_equal(gs, x)[1] for x in path[:-1])
        row["cause"] = _nearest_cause(row, gs, page_blocks)
        rows.append(row)
    return rows


def _nearest_cause(row: dict, gold_raw: str, page_blocks: list[Block]) -> str:
    if not row["matched"]:
        return "unmatched"
    if row["chunk_start_strict"]:
        return "ok"
    if row["block_soft"] and not row["chunk_start_soft"]:
        return "multi_section"
    if row["chunk_start_soft"]:
        return "wording"
    if any(b.region != "title" and heading_equal(gold_raw, b.text)[0] for b in page_blocks):
        return "heading_not_title"
    if row["chunk_start_ancestor"]:
        return "ancestor"
    return "wrong_path"
