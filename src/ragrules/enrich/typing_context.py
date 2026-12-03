"""P6: block typing (rules first, LLM for the rest) and chunk contextualization (none / path / llm).

BLOCK TYPES: rule, exception, example, sidebar, setup, scoring, end_game, reference.
Only content blocks are typed (region text/sidebar/caption/table). title, picture and header_footer blocks
are NOT typed (headings only carry the section; they do not enter the result or the statistics).

RULES (fixed a priori, applied in this order, first match wins; no tuning on any gold set):
  sidebar_region   region == "sidebar"                                   -> sidebar
  sidebar_fill     the block lies fully inside a filled rectangle (fill not white, rectangle < 60% of the
                   page, fill not "common": a colour that encloses > 40% of the document's typable blocks, or ALL fills when
                   together they enclose > 40% of them, is page design, not a sidebar; this second clause was
                   added after the first dry run on Carcassonne, where coloured step panels covered 65% of the blocks),
                   region text, >= 6 words                              -> sidebar
  example_prefix   text starts with Example(s) / For example / For instance / E.g. / Eg.   -> example
  reference_only   <= 15 words, contains "see|refer to ... page|p.|appendix|section|chapter" and <= 3 words
                   remain after removing that phrase                    -> reference
  section_end_game some heading of section_path matches: end of (the) game | game end | end game |
                   final scoring | ending the game                      -> end_game
  section_scoring  heading matches: scoring | score                      -> scoring
  section_setup    heading matches: setup | set-up | set up | preparation | preparing  -> setup
  (a heading is only considered if it has <= 8 words; the DEEPEST matching heading wins, so a block under
   "Scoring" inside "Setup" is scoring.)
Everything else -> None (goes to the LLM). `exception_hint(text)` marks blocks that START a sentence with
Exception / However / Unless / Instead / Note: ... ; this is only a hint in the LLM prompt, never final.

Style features come from the PDF text layer (PyMuPDF): the Block schema has no font/fill fields, so
block_style_features() reads spans inside the block bbox and the drawings (filled rectangles) around it.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable

from ragrules.schemas import Block, Chunk, Document

BLOCK_TYPES = ("rule", "exception", "example", "sidebar", "setup", "scoring", "end_game", "reference")
TYPABLE_REGIONS = {"text", "sidebar", "caption", "table"}
MAX_REQUEST = 6000
MARGIN = 200                 # safety margin below 6000 on top of estimate_tokens' own 5%
TYPING_MCT = 1200            # block_typing medium needs >= 1200 (reports/limits.md)
CTX_MCT = 1500
BLOCK_WORDS = 60             # blocks are cut to N words in the typing prompt
CHUNK_WORDS = 150            # chunks are cut to N words in the contextualize prompt
OP_TYPING = "p6_block_typing"
OP_CTX = "p6_ctx_llm"


# --------------------------------------------------------------------------- style features
def _rgb(c: int) -> tuple[int, int, int]:
    return ((c >> 16) & 255, (c >> 8) & 255, c & 255)


class PdfStyle:
    """Opens a PDF once; caches spans and filled rectangles per page."""

    def __init__(self, pdf_path):
        import pymupdf

        self.doc = pymupdf.open(str(pdf_path))
        self._spans: dict[int, list] = {}
        self._fills: dict[int, list] = {}

    def close(self):
        self.doc.close()

    def spans(self, page_no: int) -> list:
        if page_no not in self._spans:
            out = []
            d = self.doc[page_no - 1].get_text("dict")
            for b in d["blocks"]:
                for ln in b.get("lines", []):
                    for s in ln["spans"]:
                        if s["text"].strip():
                            out.append(s)
            self._spans[page_no] = out
        return self._spans[page_no]

    def fills(self, page_no: int) -> list:
        """[(area, (x0,y0,x1,y1), rgb)] of filled, non-white rectangles smaller than 60% of the page."""
        if page_no not in self._fills:
            page = self.doc[page_no - 1]
            pa = page.rect.width * page.rect.height
            out = []
            for d in page.get_drawings():
                f = d.get("fill")
                r = d.get("rect")
                if f is None or r is None or len(f) < 3:
                    continue
                rgb = tuple(int(round(x * 255)) for x in f[:3])
                if min(rgb) >= 248:           # white
                    continue
                a = r.width * r.height
                if a <= 0 or a >= 0.6 * pa:
                    continue
                out.append((a, (r.x0, r.y0, r.x1, r.y1), rgb))
            self._fills[page_no] = out
        return self._fills[page_no]

    def features(self, block: Block, tol: float = 2.0) -> dict:
        x0, y0, x1, y1 = block.bbox
        tot = ital = bold = 0
        size_w = 0.0
        colors: Counter = Counter()
        for s in self.spans(block.page):
            cx, cy = (s["bbox"][0] + s["bbox"][2]) / 2, (s["bbox"][1] + s["bbox"][3]) / 2
            if not (x0 - tol <= cx <= x1 + tol and y0 - tol <= cy <= y1 + tol):
                continue
            n = len(s["text"].strip())
            tot += n
            fl, fn = s.get("flags", 0), s.get("font", "").lower()
            if fl & 2 or "italic" in fn or "oblique" in fn:
                ital += n
            if fl & 16 or "bold" in fn or "black" in fn or "heavy" in fn:
                bold += n
            size_w += s["size"] * n
            colors[s["color"]] += n
        enclosing = [f for f in self.fills(block.page)
                     if f[1][0] <= x0 + tol and f[1][1] <= y0 + tol and f[1][2] >= x1 - tol and f[1][3] >= y1 - tol]
        fill = min(enclosing, key=lambda f: f[0])[2] if enclosing else None
        return {
            "italic_share": round(ital / tot, 3) if tot else 0.0,
            "bold_share": round(bold / tot, 3) if tot else 0.0,
            "font_size": round(size_w / tot, 2) if tot else None,
            "text_color": _rgb(colors.most_common(1)[0][0]) if colors else None,
            "fill_color": fill,
            "fill_common": False,
        }


def block_style_features(pdf_path, block: Block) -> dict:
    """{italic_share, bold_share, font_size, text_color, fill_color (enclosing rect) | None, fill_common}."""
    ps = PdfStyle(pdf_path)
    try:
        return ps.features(block)
    finally:
        ps.close()


def doc_style_features(pdf_path, blocks: list[Block], common_share: float = 0.4) -> dict[str, dict]:
    """Features of all typable blocks of a document. fill_common=True when that fill colour encloses more than
    `common_share` of the document's typable blocks (design background, not a sidebar frame)."""
    ps = PdfStyle(pdf_path)
    try:
        feats = {b.id: ps.features(b) for b in blocks if b.region in TYPABLE_REGIONS}
    finally:
        ps.close()
    cnt = Counter(f["fill_color"] for f in feats.values() if f["fill_color"] is not None)
    n = max(len(feats), 1)
    common = {c for c, k in cnt.items() if k / n > common_share}
    if sum(cnt.values()) / n > common_share:      # most text sits in coloured boxes -> boxes are the page design
        common = set(cnt)
    for f in feats.values():
        f["fill_common"] = f["fill_color"] in common
    return feats


# --------------------------------------------------------------------------- rules
_EXAMPLE = re.compile(r"^\W*(examples?|for example|for instance|e\.g\.|eg\.?)(?=\W|$)", re.I)
_REF = re.compile(r'\b(see|refer to)\b(?:\s+(?:the|also))*\s+(?:pages?|pp?\.|appendix|section|chapter)(?!\w)(?:\s+[\w\-–]+){0,2}', re.I)
_EXC = re.compile(r"(^|[.!?]\s+|\n)\W*(exception|exceptions|however|unless|instead|note\s*:)(?=\W|$)", re.I)
_END = re.compile(r"\b(end of (the )?game|game end|end game|final scoring|ending the game)\b", re.I)
_SCORE = re.compile(r"\b(scoring|score)\b", re.I)
_SETUP = re.compile(r"\b(set[- ]?up|preparation|preparing)\b", re.I)
SECTION_RULES = (("section_end_game", _END, "end_game"), ("section_scoring", _SCORE, "scoring"),
                 ("section_setup", _SETUP, "setup"))
MAX_SECTION_WORDS = 8


def exception_hint(text: str) -> bool:
    return bool(_EXC.search(text.strip()))


def section_type(section_path: list[str]) -> tuple[str, str] | None:
    """(type, rule_id) from the DEEPEST heading that matches; within one heading end_game > scoring > setup."""
    for h in reversed(section_path):
        h = " ".join(h.split())
        if not h or len(h.split()) > MAX_SECTION_WORDS:
            continue
        for rid, rx, t in SECTION_RULES:
            if rx.search(h):
                return t, rid
    return None


def rule_type_block(block: Block, features: dict | None = None,
                    section_path: list[str] | None = None) -> tuple[str, str] | None:
    """(type, rule_id) or None. section_path defaults to block.section_path."""
    f = features or {}
    text = " ".join(block.text.split())
    words = len(text.split())
    if block.region == "sidebar":
        return "sidebar", "sidebar_region"
    if block.region == "text" and f.get("fill_color") is not None and not f.get("fill_common") and words >= 6:
        return "sidebar", "sidebar_fill"
    if _EXAMPLE.match(text):
        return "example", "example_prefix"
    if words <= 15:
        m = _REF.search(text)
        if m and len((text[:m.start()] + " " + text[m.end():]).split()) <= 3:
            return "reference", "reference_only"
    return section_type(block.section_path if section_path is None else section_path)


# --------------------------------------------------------------------------- LLM helpers
def parse_json_obj(text: str) -> dict:
    """JSON object from a model answer, tolerating ```json fences and surrounding prose. {} if unparseable."""
    t = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S | re.I)
    if m:
        t = m.group(1).strip()
    try:
        d = json.loads(t)
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001
        pass
    i, j = t.find("{"), t.rfind("}")
    if 0 <= i < j:
        try:
            d = json.loads(t[i:j + 1])
            return d if isinstance(d, dict) else {}
        except Exception:  # noqa: BLE001
            return {}
    return {}


def _cut(text: str, n: int) -> str:
    w = text.split()
    return " ".join(w[:n]) + (" ..." if len(w) > n else "")


def _est(messages) -> int:
    from ragrules.llm.router import estimate_tokens

    return estimate_tokens(messages)


def pack_batches(items: list[dict], make_messages: Callable[[list[dict]], list[dict]], mct: int,
                 limit: int = MAX_REQUEST - MARGIN) -> list[list[dict]]:
    """Greedy packing: add items while estimate(prompt) + mct <= limit. A single item that alone does not fit
    is still sent alone (its text is already cut; the router guard would raise RequestTooLarge)."""
    batches: list[list[dict]] = []
    cur: list[dict] = []
    for it in items:
        trial = cur + [it]
        if cur and _est(make_messages(trial)) + mct > limit:
            batches.append(cur)
            cur = [it]
        else:
            cur = trial
    if cur:
        batches.append(cur)
    return batches


class _Store:
    """Tiny JSON file {request_hash: parsed answer}; a re-run skips finished batches without any call."""

    def __init__(self, path):
        self.path = Path(path) if path else None
        self.d: dict[str, Any] = {}
        if self.path and self.path.exists():
            self.d = json.loads(self.path.read_text(encoding="utf-8"))

    def get(self, k):
        return self.d.get(k)

    def put(self, k, v):
        self.d[k] = v
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.d, ensure_ascii=False), encoding="utf-8")


def _key(messages) -> str:
    return hashlib.sha256(json.dumps(messages, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


# --------------------------------------------------------------------------- typing
TYPING_SYSTEM = (
    "You label blocks of a board-game rulebook. Types: "
    "rule (normal rule text), exception (an exception, special case or override of another rule), "
    "example (an example of play), sidebar (side note, tip, designer note, variant box), "
    "setup (preparing the game), scoring (how points are counted), end_game (when/how the game ends), "
    "reference (only points to another page/section/appendix). "
    'Answer ONLY a JSON object {"<id>": "<type>", ...} with one entry per id. Blocks marked [hint=exception?] '
    "often, but not always, are exceptions."
)


def _typing_messages(section: str, items: list[dict]) -> list[dict]:
    lines = []
    for it in items:
        h = " [hint=exception?]" if it["hint"] else ""
        lines.append(f'{it["sid"]}{h}: {it["text"]}')
    user = f"Section: {section}\nBlocks:\n" + "\n".join(lines)
    return [{"role": "system", "content": TYPING_SYSTEM}, {"role": "user", "content": user}]


def plan_typing(blocks: list[Block], section_paths: dict[str, list[str]],
                features: dict[str, dict] | None = None, block_words: int = BLOCK_WORDS):
    """Split blocks into rule-typed and LLM-pending. Returns (typed, batches):
    typed = {id: (type, 'rule', rule_id)}, batches = [(section_str, [item, ...]), ...] (one request each)."""
    features = features or {}
    typed: dict[str, tuple] = {}
    by_sec: dict[tuple, list[Block]] = defaultdict(list)
    for b in sorted(blocks, key=lambda b: (b.page, b.order)):
        if b.region not in TYPABLE_REGIONS or not b.text.strip():
            continue
        sp = section_paths.get(b.id, b.section_path)
        r = rule_type_block(b, features.get(b.id), sp)
        if r:
            typed[b.id] = (r[0], "rule", r[1])
        else:
            by_sec[tuple(sp)].append(b)
    batches = []
    for sp, bl in by_sec.items():
        sec = " > ".join(sp) if sp else "(no heading)"
        items = [{"id": b.id, "sid": f"b{i}", "text": _cut(" ".join(b.text.split()), block_words),
                  "hint": exception_hint(b.text)} for i, b in enumerate(bl)]
        for part in pack_batches(items, lambda its, s=sec: _typing_messages(s, its), TYPING_MCT):
            batches.append((sec, part))
    return typed, batches


def type_blocks(blocks: list[Block], router, section_paths: dict[str, list[str]] | None = None,
                features: dict[str, dict] | None = None, store_path=None, model: str | None = None,
                block_words: int = BLOCK_WORDS, complete_kwargs: dict | None = None) -> dict[str, tuple[str, str, str | None]]:
    """{block_id: (type, source, rule_id)}; source 'rule' | 'llm' | 'default' ('default' = the model gave no
    valid type for that block; typed "rule" and counted separately in the statistics).
    Resumable: finished batches are read from store_path (and from the router's own cache)."""
    from ragrules.chunking.structural import block_section_paths

    section_paths = section_paths or block_section_paths(blocks, clean=True)
    typed, batches = plan_typing(blocks, section_paths, features, block_words)
    out: dict[str, tuple] = dict(typed)
    store = _Store(store_path)
    model = model or router.model_for("service")
    for sec, part in batches:
        msgs = _typing_messages(sec, part)
        k = _key([model, msgs])
        ans = store.get(k)
        if ans is None:
            resp = router.complete(model, msgs, TYPING_MCT, OP_TYPING, reasoning_effort="low",
                                   response_format={"type": "json_object"}, **(complete_kwargs or {}))
            ans = parse_json_obj(resp.text)
            store.put(k, ans)
        for it in part:
            t = ans.get(it["sid"])
            t = t.strip().lower() if isinstance(t, str) else None
            out[it["id"]] = (t, "llm", None) if t in BLOCK_TYPES else ("rule", "default", None)
    return out


# --------------------------------------------------------------------------- contextualization
VARIANTS = ("none", "path", "llm")
_LABELS = {"en": ("Game", "Document", "Section"), "uk": ("Гра", "Документ", "Розділ")}


def path_context(chunk: Chunk, doc: Document | None, lang: str = "en") -> str:
    g, d, s = _LABELS[lang]
    parts = []
    if doc is not None:
        parts += [f"{g}: {doc.game}.", f"{d}: {doc.title}."]
    parts.append(f"{s}: {' › '.join(chunk.section_path) if chunk.section_path else '-'}")
    return " ".join(parts)


CTX_SYSTEM = (
    "You help a retrieval system. For every chunk of a board-game rulebook section write 1-2 short sentences "
    "that situate the chunk inside its section (what topic, what rule area it belongs to, what it refers to), "
    "so that the chunk can be found by a search query. Do not repeat the chunk. "
    'Answer ONLY a JSON object {"<id>": "<context>", ...} with one entry per id.'
)


def _ctx_messages(header: str, items: list[dict]) -> list[dict]:
    body = "\n".join(f'{it["sid"]}: {it["text"]}' for it in items)
    return [{"role": "system", "content": CTX_SYSTEM}, {"role": "user", "content": f"{header}\nChunks:\n{body}"}]


def plan_context(chunks: list[Chunk], doc: Document | None, chunk_words: int = CHUNK_WORDS):
    """Requests of the 'llm' variant: one per section (several if the section does not fit in 6K)."""
    by_sec: dict[tuple, list[Chunk]] = defaultdict(list)
    for c in chunks:
        by_sec[tuple(c.section_path)].append(c)
    plans = []
    for sp, cl in by_sec.items():
        header = (f"Game: {doc.game}. Document: {doc.title}. " if doc else "") + \
                 f"Section: {' > '.join(sp) if sp else '(no heading)'}"
        items = [{"id": c.id, "sid": f"c{i}", "text": _cut(" ".join(c.text.split()), chunk_words)}
                 for i, c in enumerate(cl)]
        for part in pack_batches(items, lambda its, h=header: _ctx_messages(h, its), CTX_MCT):
            plans.append((header, part))
    return plans


def contextualize(chunks: list[Chunk], variant: str, router=None, doc: Document | None = None,
                  store_path=None, model: str | None = None, lang: str = "en",
                  chunk_words: int = CHUNK_WORDS, complete_kwargs: dict | None = None) -> list[Chunk]:
    """Fills Chunk.context in place (and returns the list). 'none' -> None; 'path' -> no LLM;
    'llm' -> one request per section (<= 6K tokens), 1-2 sentences per chunk."""
    if variant not in VARIANTS:
        raise ValueError(f"variant must be one of {VARIANTS}")
    if variant == "none":
        for c in chunks:
            c.context = None
    elif variant == "path":
        for c in chunks:
            c.context = path_context(c, doc, lang)
    else:
        store = _Store(store_path)
        model = model or router.model_for("service")
        by_id = {c.id: c for c in chunks}
        for c in chunks:
            c.context = None
        for header, part in plan_context(chunks, doc, chunk_words):
            msgs = _ctx_messages(header, part)
            k = _key([model, msgs])
            ans = store.get(k)
            if ans is None:
                resp = router.complete(model, msgs, CTX_MCT, OP_CTX, reasoning_effort="low",
                                       response_format={"type": "json_object"}, **(complete_kwargs or {}))
                ans = parse_json_obj(resp.text)
                store.put(k, ans)
            for it in part:
                v = ans.get(it["sid"])
                if isinstance(v, str) and v.strip():
                    by_id[it["id"]].context = v.strip()
    return chunks


def embed_text(chunk: Chunk) -> str:
    """Text to embed/index: context + newline + text (just the text when there is no context)."""
    return f"{chunk.context}\n{chunk.text}" if chunk.context else chunk.text


# --------------------------------------------------------------------------- statistics
def ledger_tokens(ledger_path, operation: str, since_iso: str | None = None) -> dict:
    """Tokens of ledger records of one operation: fresh calls, cache hits and errors separately."""
    out = {"requests": 0, "prompt": 0, "completion": 0, "reasoning": 0, "latency_s": 0.0,
           "cached_requests": 0, "cached_tokens_total": 0, "errors": 0}
    p = Path(ledger_path)
    if p.exists():
        for ln in p.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
            except Exception:  # noqa: BLE001
                continue
            if r.get("operation") != operation or (since_iso and r.get("ts", "") < since_iso):
                continue
            if r.get("error"):
                out["errors"] += 1
                continue
            pt, ct = r.get("prompt_tokens") or 0, r.get("completion_tokens") or 0
            if r.get("from_cache"):
                out["cached_requests"] += 1
                out["cached_tokens_total"] += pt + ct
                continue
            out["requests"] += 1
            out["prompt"] += pt
            out["completion"] += ct
            out["reasoning"] += r.get("reasoning_tokens") or 0
            out["latency_s"] += r.get("latency_s") or 0.0
    out["latency_s"] = round(out["latency_s"], 2)
    out["total"] = out["prompt"] + out["completion"]
    return out


def enrich_stats(types: dict[str, tuple], ledger_path=None, since_iso: str | None = None,
                 elapsed_s: float | None = None, planned: dict | None = None) -> dict:
    """Share of blocks closed by rules (by rule_id and in total), LLM tokens from the ledger per operation, time.
    `types` as returned by type_blocks (or, for a dry run, the rule-typed part plus pending placeholders)."""
    n = len(types)
    by_rule = Counter(v[2] for v in types.values() if v[1] == "rule")
    src = Counter(v[1] for v in types.values())
    by_type = Counter(v[0] for v in types.values())
    st: dict[str, Any] = {"blocks_typed": n, "by_source": dict(src), "by_rule_id": dict(by_rule),
                          "by_type": dict(by_type),
                          "rule_share": round(src["rule"] / n, 4) if n else None,
                          "rule_share_by_id": {k: round(v / n, 4) for k, v in by_rule.items()} if n else {}}
    if ledger_path:
        st["tokens_typing"] = ledger_tokens(ledger_path, OP_TYPING, since_iso)
        st["tokens_ctx_llm"] = ledger_tokens(ledger_path, OP_CTX, since_iso)
        st["tokens_ctx_path"] = {"total": 0}
        st["tokens_ctx_none"] = {"total": 0}
    if elapsed_s is not None:
        st["elapsed_s"] = round(elapsed_s, 2)
    if planned:
        st["planned"] = planned
    return st
