"""P6: graph edges between chunks (parent, explicit_ref, term_def, exception_of, expansion_modifies).

Parameters are FIXED A PRIORI (no gold set exists yet; nothing here is tuned):
  EXC_CANDIDATES = 5   exception_of: lexical (BM25) nearest chunks that contain a block typed rule
  FANOUT = 3           term_def: at most 3 term_def edges per source chunk (ranked by mentions, then term length)
  EXPANSION_MIN_SIM = 0.6   expansion_modifies: Jaccard of content words of the section headings
  MIN_TERM_LEN = 4     single-word glossary terms shorter than 4 characters are ignored
  EXC_MCT = 1200, EXC_WORDS = 150 (shrunk to 100 / 60 / 30 if the request would exceed 6000 tokens)

NODES. An edge connects Chunk ids. A "section node" is the SECTION HEAD CHUNK: the first chunk (document order)
whose section_path equals that path. No extra node type is created.

parent (rule)       chunk -> head chunk of its section. A chunk that is not the head of its own path points to
                    that head; a head points to the head of the longest proper prefix of its path that has a
                    head chunk (headings with no chunk of their own are skipped). Top-level heads have no
                    parent. evidence = " > ".join(path). P9 "expand to the parent section" = follow this edge.
explicit_ref (rule) phrases "see page 12", "(p. 12)", "see Appendix [B]", "see 'Section name'" / "see the X
                    section", "see Almanac" / "Almanac entry". Page numbers are PDF page indexes (printed page
                    numbers can differ; no offset is guessed): target = first chunk containing that page.
                    Names are matched to the LAST heading of some section path, by normalised text (lower case,
                    letters/digits only); target = that section's head chunk. Self-links are dropped.
                    Unresolved references are only counted. evidence = the matched phrase (<= 200 chars).
                    CROSS-DOCUMENT (T6.2c). Reference kinds also: "<Game> Appendix" (game name from the Document),
                    "rules of the base game" / "base game rules" / "see the rulebook" (not "see the rules": too generic). A reference with no target
                    inside its own document is resolved against the SIBLINGS = documents of the same game
                    (scope = root game document + all documents whose base_document_id is that root; separate
                    standalone products such as Catan Starfarers are not siblings):
                      appendix: siblings whose id/title contains "appendix"; if none, siblings of kind appendix.
                                Target = head chunk of the heading "Appendix <key>" if a key letter/number is
                                given and found, else the first chunk of that sibling.
                      almanac:  siblings whose id/title contains "almanac" (target = first chunk).
                      name:     sibling heading with the same normalised last heading (head chunk).
                      base/rulebook: only from a document with base_document_id; target = first chunk of the
                                base document. In a base document these phrases are ignored (not counted).
                    Several candidate siblings -> an edge to each, marked "; ambiguous" in evidence. Evidence
                    ends with "[-> <target document id>]". No LLM. Edge.dst_chunk_id may be a chunk of another
                    document (schema: any string); forward links only, no reverse edges.
term_def (rule)     glossary = chunks under a heading with glossary/terms/definitions/terminology/keywords/almanac.
                    (a) lines "Term: definition" / "Term - definition" / "Term. Definition" (term: letters
                    only, <= 5 words, >= 4 chars or multi-word; label words such as Note/Hint/Example ignored);
                    (b) ENTRY HEADINGS: a heading directly below a glossary heading (or below a one-letter alphabetical heading A, B, ...) is a term (Catan Almanac:
                    "build (buildinG)" gives terms "build" and "buildinG", defined by that heading's head chunk;
                    one-letter headings A, B, ... ignored). Edge: chunk that mentions the term
                    (whole word, case-insensitive, optional plural s) -> the chunk holding the definition.
                    Bold-term detection NOT used: on the 5 pilot games bold-led blocks are run-in headings or
                    labels, not terms (reports/p6_term_def.md).
exception_of (llm) source = chunk with a block typed 'exception' (or, if untyped, with exception_hint).
                    Candidates = <= 5 chunks with a block typed 'rule' (or '?' pending in a dry run) closest to
                    the exception text by BM25. One LLM request (role service, JSON
                    {"exception_of": "<c1..c5>|null", "evidence": "<quote>"}); the edge is kept only if
                    quote_coverage(evidence, exception chunk text OR candidate text) >= 0.8.
expansion_modifies  for documents of kind expansion/appendix: each SECTION HEAD chunk of the add-on -> the base
(rule)              game's section head chunk with the most similar heading (Jaccard >= EXPANSION_MIN_SIM).
                    Needs `base_chunks`.
All edges are unique per (src, dst, type), output sorted -> deterministic.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any

from ragrules.enrich import typing_context as tc
from ragrules.eval.evidence_check import quote_coverage
from ragrules.schemas import Block, Chunk, Edge

EXC_CANDIDATES = 5
FANOUT = 3
EXPANSION_MIN_SIM = 0.6
MIN_TERM_LEN = 4
EXC_MCT = 1200
EXC_WORDS = 150
EVIDENCE_MIN = 0.8
OP_EXC = "p6_edge_exception"
MAX_EVIDENCE = 200

_STOP = set("a an the of and or to in on for with is are be by at as it its this that from your you each".split())


def _norm(s: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", s.lower()))


def _content_words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in _STOP}


def _ev(s: str) -> str:
    return " ".join(s.split())[:MAX_EVIDENCE]


def _btype(v) -> str | None:
    if isinstance(v, (tuple, list)):
        v = v[0]
    return v if isinstance(v, str) else None


def section_heads(chunks: list[Chunk]) -> dict[tuple, Chunk]:
    heads: dict[tuple, Chunk] = {}
    for c in chunks:
        heads.setdefault(tuple(c.section_path), c)
    return heads


# --------------------------------------------------------------------------- parent
def parent_edges(chunks: list[Chunk]) -> list[Edge]:
    heads = section_heads(chunks)
    out = []
    for c in chunks:
        p = tuple(c.section_path)
        if not p:
            continue
        h = heads[p]
        if h.id != c.id:
            out.append(Edge(src_chunk_id=c.id, dst_chunk_id=h.id, type="parent", source="rule", evidence=_ev(" > ".join(p))))
            continue
        for k in range(len(p) - 1, 0, -1):
            if p[:k] in heads:
                out.append(Edge(src_chunk_id=c.id, dst_chunk_id=heads[p[:k]].id, type="parent", source="rule",
                                evidence=_ev(" > ".join(p[:k]))))
                break
    return out


# --------------------------------------------------------------------------- explicit_ref
_PAGE = re.compile(r"(?:\b(?:see|refer to|cf\.?)\b[^.;()\n]{0,30}?\b(?:pages?|pp?\.)\s*(\d{1,3})\b|"
                   r"\(\s*(?:see\s+)?(?:pages?|pp?\.)\s*(\d{1,3})\s*\))", re.I)
_APPX = re.compile(r"\b(?:see|refer to)\b[^.;\n]{0,20}?\bappendix(?:\s+([A-Z0-9])\b)?", re.I)
_ALM = re.compile(r"\b(?:see\s+(?:the\s+)?almanac|almanac\s+entr(?:y|ies))\b", re.I)
_BASE = re.compile(r"\b(?:(?:rules?|rulebook)\s+of\s+the\s+(?:base|core|original|main)\s+game|"
                   r"(?:base|core|original)\s+game(?:['’]s)?\s+(?:rules?|rulebook)|"
                   r"(?:see|refer\s+to)\s+the\s+rulebook)\b", re.I)
_QNAME = re.compile(r"\b(?:see|refer to)\b(?:\s+(?:the|also|section|chapter))*\s*[\"“‘']([^\"”’'\n]{3,60})[\"”’']", re.I)
_SECNAME = re.compile(r"\b(?:see|refer to)\s+(?:the\s+)?([A-Z][\w'’\- ]{2,40}?)\s+(?:section|chapter)\b")


def find_references(text: str, game: str | None = None) -> list[tuple[str, str, str]]:
    """[(kind, key, phrase)] kind in page/appendix/almanac/name/base."""
    out = []
    if game and len(game.strip()) >= 3:
        for m in re.finditer(r"\b" + re.escape(game.strip()) + r"\s+appendix\b", text, re.I):
            out.append(("appendix", "", m.group(0)))
    for m in _BASE.finditer(text):
        out.append(("base", "", m.group(0)))
    for m in _PAGE.finditer(text):
        out.append(("page", m.group(1) or m.group(2), m.group(0)))
    for m in _APPX.finditer(text):
        out.append(("appendix", (m.group(1) or "").upper(), m.group(0)))
    for m in _ALM.finditer(text):
        out.append(("almanac", "", m.group(0)))
    for m in _QNAME.finditer(text):
        out.append(("name", m.group(1), m.group(0)))
    for m in _SECNAME.finditer(text):
        out.append(("name", m.group(1), m.group(0)))
    return out


def _meta(m, k, default=None):
    return m.get(k, default) if isinstance(m, dict) else getattr(m, k, default)


def _sibling_targets(kind: str, key: str, siblings) -> list[tuple[str, Chunk]]:
    """[(document id, target chunk)] among sibling documents; len > 1 means ambiguous."""
    sibs = [(m, cs) for m, cs in siblings if cs]
    if kind == "name":
        out = []
        for m, cs in sibs:
            h = {_norm(p[-1]): c for p, c in section_heads(cs).items() if p}
            if _norm(key) in h:
                out.append((_meta(m, "id"), h[_norm(key)]))
        return out
    label = lambda m: (str(_meta(m, "id")) + " " + str(_meta(m, "title", ""))).lower()
    if kind == "appendix":
        cand = [(m, cs) for m, cs in sibs if "appendix" in label(m)]
        if not cand:
            cand = [(m, cs) for m, cs in sibs if _meta(m, "kind") == "appendix"]
    elif kind == "almanac":
        cand = [(m, cs) for m, cs in sibs if "almanac" in label(m)]
    else:
        return []
    out = []
    for m, cs in cand:
        tgt = cs[0]
        if kind == "appendix" and key:
            for p, h in section_heads(cs).items():
                n = _norm(p[-1]) if p else ""
                if n == f"appendix {key.lower()}" or n.startswith(f"appendix {key.lower()} "):
                    tgt = h
                    break
        out.append((_meta(m, "id"), tgt))
    return out


def explicit_ref_edges(chunks: list[Chunk], siblings=None, doc_meta=None) -> tuple[list[Edge], dict]:
    """siblings: [(doc meta with id/title/kind, chunks)] of the other documents of the same game (module doc)."""
    siblings = siblings or []
    game = _meta(doc_meta, "game") if doc_meta is not None else None
    base_id = _meta(doc_meta, "base_document_id") if doc_meta is not None else None
    heads = section_heads(chunks)
    last_to_head: dict[str, Chunk] = {}
    for p, h in heads.items():
        if p:
            last_to_head.setdefault(_norm(p[-1]), h)
    first_on_page: dict[int, Chunk] = {}
    for c in chunks:
        for pg in c.pages:
            first_on_page.setdefault(pg, c)
    edges, found, unresolved, cross, amb = [], 0, 0, 0, 0
    for c in chunks:
        for kind, key, phrase in find_references(c.text, game):
            dsts: list[tuple[str | None, Chunk]] = []
            if kind == "base":
                if not base_id:
                    continue                      # in a base document the phrase points at itself: ignored
                found += 1
                bc = [x for m, x in siblings if _meta(m, "id") == base_id and x]
                dsts = [(base_id, bc[0][0])] if bc else []
            else:
                found += 1
                dst = None
                if kind == "page":
                    dst = first_on_page.get(int(key))
                elif kind == "name":
                    dst = last_to_head.get(_norm(key))
                else:
                    word = "appendix" if kind == "appendix" else "almanac"
                    for n, h in last_to_head.items():          # insertion order = document order
                        if n.startswith(word) or (kind == "almanac" and word in n.split()):
                            if kind == "appendix" and key and not (n == f"appendix {key.lower()}"
                                                                   or n.startswith(f"appendix {key.lower()} ")):
                                continue
                            dst = h
                            break
                if dst is not None:
                    if dst.id == c.id:
                        continue                                  # self-link dropped, not unresolved
                    dsts = [(None, dst)]
                elif kind != "page":
                    dsts = _sibling_targets(kind, key, siblings)
            if not dsts:
                unresolved += 1
                continue
            multi = len(dsts) > 1
            for did, dst in dsts:
                ev = _ev(phrase)
                if did is not None:
                    ev = " ".join(phrase.split())[:110] + f" [-> {did}" + ("; ambiguous" if multi else "") + "]"
                    cross += 1
                    amb += 1 if multi else 0
                edges.append(Edge(src_chunk_id=c.id, dst_chunk_id=dst.id, type="explicit_ref", source="rule",
                                  evidence=ev))
    return edges, {"refs_found": found, "refs_unresolved": unresolved, "refs_cross_doc": cross,
                   "refs_cross_ambiguous": amb}


# --------------------------------------------------------------------------- term_def
_GLOSS = re.compile(r"\b(glossary|terms|definitions?|terminology|keywords?|almanac)\b", re.I)
LABELS = {"note", "notes", "hint", "tip", "tips", "example", "examples", "important", "exception", "remember",
          "attention", "see", "caution", "reminder", "variant"}
_TERM_A = re.compile(r"^([A-Z][A-Za-z'’\- ]{1,40}?)(?::\s+|\s+[-–—]\s+|[–—]\s+)\S")
_TERM_B = re.compile(r"^([A-Z][A-Za-z'’\-]*(?: [A-Za-z'’\-]+){0,3})\.\s+[A-Z]")


def _term_ok(t: str, c: Chunk, own_heading_ok: bool = False) -> bool:
    nw = len(t.split())
    if nw == 0 or nw > 5 or (nw == 1 and len(t) < MIN_TERM_LEN) or t.lower() in LABELS:
        return False
    return own_heading_ok or _norm(t) not in {_norm(h) for h in c.section_path}


def glossary_terms(chunks: list[Chunk]) -> dict[str, Chunk]:
    """{term (original case): chunk with the definition}."""
    terms: dict[str, Chunk] = {}
    seen = set()
    heads = section_heads(chunks)

    def add(t, dc):
        if t.lower() not in seen:
            seen.add(t.lower())
            terms[t] = dc

    for c in chunks:
        gi = next((i for i, h in enumerate(c.section_path) if (_GLOSS.search(h) and len(h.split()) <= 8) or re.fullmatch(r"[A-Za-z]", h.strip())), None)
        if gi is None:
            continue
        for ln in c.text.split("\n"):
            m = _TERM_A.match(ln.strip()) or _TERM_B.match(ln.strip())
            if m and _term_ok(m.group(1).strip(), c):
                add(m.group(1).strip(), c)
        if len(c.section_path) > gi + 1:                          # entry heading directly below the glossary heading
            entry = c.section_path[gi + 1]
            dc = heads.get(tuple(c.section_path[:gi + 2]), c)
            m = re.fullmatch(r"([A-Za-z][A-Za-z'\u2019\- ]*?)\s*(?:\(([A-Za-z][A-Za-z'\u2019\- ]*)\))?", entry.strip())
            if m:
                for t in (m.group(1), m.group(2)):
                    if t and _term_ok(t.strip(), dc, True) and len(t.strip()) > 1:
                        add(t.strip(), dc)
    return terms


def term_def_edges(chunks: list[Chunk], fanout: int = FANOUT) -> list[Edge]:
    terms = glossary_terms(chunks)
    if not terms:
        return []
    rx = {t: re.compile(r"(?<![A-Za-z0-9])" + re.escape(t) + r"s?(?![A-Za-z0-9])", re.I) for t in terms}
    edges = []
    for c in chunks:
        cands = []
        for t, dc in terms.items():
            if dc.id == c.id:
                continue
            ms = list(rx[t].finditer(c.text))
            if ms:
                cands.append((-len(ms), -len(t), t, dc, ms[0]))
        cands.sort(key=lambda x: (x[0], x[1], x[2].lower()))
        used = set()
        n = 0
        for _, _, t, dc, m in cands:
            if dc.id in used:
                continue
            used.add(dc.id)
            a, b = max(0, m.start() - 60), min(len(c.text), m.end() + 60)
            edges.append(Edge(src_chunk_id=c.id, dst_chunk_id=dc.id, type="term_def", source="rule",
                              evidence=_ev(f"{t}: ...{c.text[a:b]}...")))
            n += 1
            if n >= fanout:
                break
    return edges


# --------------------------------------------------------------------------- expansion_modifies
def expansion_edges(chunks: list[Chunk], base_chunks: list[Chunk], min_sim: float = EXPANSION_MIN_SIM) -> list[Edge]:
    base = [(p, _content_words(p[-1]), h) for p, h in section_heads(base_chunks).items() if p]
    out = []
    for p, h in section_heads(chunks).items():
        if not p:
            continue
        w = _content_words(p[-1])
        if not w:
            continue
        best = None
        for bp, bw, bh in base:
            if not bw:
                continue
            s = len(w & bw) / len(w | bw)
            if s >= min_sim and (best is None or s > best[0]):
                best = (s, bh, bp)
        if best:
            out.append(Edge(src_chunk_id=h.id, dst_chunk_id=best[1].id, type="expansion_modifies", source="rule",
                            evidence=_ev(f"{p[-1]} -> {best[2][-1]} (sim {best[0]:.2f})")))
    return out


# --------------------------------------------------------------------------- exception_of
EXC_SYSTEM = (
    "You link an EXCEPTION in a board-game rulebook to the RULE it modifies. You get the exception text and up "
    "to 5 candidate rule chunks (c1..c5). Decide whether the exception overrides, limits or adds a special case "
    "to one of the candidates. Answer ONLY a JSON object "
    '{"exception_of": "<c1..c5 or null>", "evidence": "<short exact quote (<= 25 words) copied from the exception '
    'or from the chosen candidate that shows the link>"}. Use null if no candidate fits.'
)


def _bm25_rank(query: str, docs: list[tuple[str, str]], k1: float = 1.5, b: float = 0.75) -> list[tuple[float, str]]:
    toks = {i: [w for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in _STOP] for i, t in docs}
    n = len(docs)
    avg = sum(len(v) for v in toks.values()) / max(n, 1) or 1.0
    df = Counter(w for v in toks.values() for w in set(v))
    q = set(w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in _STOP)
    res = []
    for i, _ in docs:
        tf = Counter(toks[i])
        s = 0.0
        for w in q:
            if tf[w]:
                idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
                s += idf * tf[w] * (k1 + 1) / (tf[w] + k1 * (1 - b + b * len(toks[i]) / avg))
        res.append((s, i))
    res.sort(key=lambda x: (-x[0], x[1]))
    return res


def exception_messages(exc_text: str, cands: list[Chunk], words: int) -> list[dict]:
    body = "\n".join(f"c{i + 1}: {tc._cut(' '.join(c.text.split()), words)}" for i, c in enumerate(cands))
    user = f"Exception:\n{tc._cut(' '.join(exc_text.split()), words)}\n\nCandidates:\n{body}"
    return [{"role": "system", "content": EXC_SYSTEM}, {"role": "user", "content": user}]


def plan_exception_requests(chunks: list[Chunk], blocks: list[Block], block_types: dict,
                            n_cand: int = EXC_CANDIDATES) -> list[dict]:
    """[{src: Chunk, exc_text, cands: [Chunk], messages}] one per chunk that holds an exception block."""
    bmap = {b.id: b for b in blocks}
    cand_pool = [c for c in chunks if any(_btype(block_types.get(i)) in ("rule", "?") for i in c.block_ids)]
    reqs = []
    for c in chunks:
        ex = []
        for i in c.block_ids:
            b = bmap.get(i)
            if b is None:
                continue
            t = _btype(block_types.get(i))
            if t == "exception" or (t in (None, "?") and tc.exception_hint(b.text)):
                ex.append(b.text)
        if not ex:
            continue
        exc_text = " ".join(" ".join(ex).split())
        pool = [(x.id, x.text) for x in cand_pool if x.id != c.id]
        ranked = [i for s, i in _bm25_rank(exc_text, pool)[:n_cand] if s > 0]
        if not ranked:
            continue
        byid = {x.id: x for x in cand_pool}
        cands = [byid[i] for i in ranked]
        w = EXC_WORDS
        msgs = exception_messages(exc_text, cands, w)
        while tc._est(msgs) + EXC_MCT > tc.MAX_REQUEST - tc.MARGIN and w > 10:
            w = max(10, int(w * 0.67))
            msgs = exception_messages(exc_text, cands, w)
        reqs.append({"src": c, "exc_text": exc_text, "cands": cands, "messages": msgs})
    return reqs


def parse_exception_answer(req: dict, text: str) -> Edge | None:
    """Edge or None (null answer, unknown candidate, empty or non-verbatim evidence)."""
    d = tc.parse_json_obj(text)
    ans = d.get("exception_of")
    ev = d.get("evidence")
    if not isinstance(ans, str) or not isinstance(ev, str) or not ev.strip():
        return None
    ans = ans.strip()
    dst = None
    m = re.fullmatch(r"c(\d+)", ans.lower())
    if m and 1 <= int(m.group(1)) <= len(req["cands"]):
        dst = req["cands"][int(m.group(1)) - 1]
    else:
        dst = next((c for c in req["cands"] if c.id == ans), None)
    if dst is None:
        return None
    try:
        ok = max(quote_coverage(ev, req["src"].text), quote_coverage(ev, dst.text)) >= EVIDENCE_MIN
    except ValueError:
        return None
    if not ok:
        return None
    return Edge(src_chunk_id=req["src"].id, dst_chunk_id=dst.id, type="exception_of", source="llm", evidence=_ev(ev))


# --------------------------------------------------------------------------- main entry
def build_edges(chunks: list[Chunk], blocks: list[Block], block_types: dict, doc_meta=None, router=None, *,
                base_chunks: list[Chunk] | None = None, siblings=None, fanout: int = FANOUT, store_path=None,
                complete_kwargs: dict | None = None, stats: dict | None = None) -> list[Edge]:
    """All edges of one document. siblings = [(meta, chunks)] of the other documents of the same game (cross-document
    explicit_ref). router=None -> exception_of is only planned (stats['exception_requests']).
    stats (optional dict) is filled with counts by type/source, unresolved references and request numbers."""
    st: dict[str, Any] = stats if stats is not None else {}
    edges: list[Edge] = parent_edges(chunks)
    ref, rs = explicit_ref_edges(chunks, siblings, doc_meta)
    edges += ref
    edges += term_def_edges(chunks, fanout)
    kind = getattr(doc_meta, "kind", None) if not isinstance(doc_meta, dict) else doc_meta.get("kind")
    if kind in ("expansion", "appendix") and base_chunks:
        edges += expansion_edges(chunks, base_chunks)
    reqs = plan_exception_requests(chunks, blocks, block_types)
    st["exception_requests"] = len(reqs)
    st["exception_prompt_tokens_est"] = sum(tc._est(r["messages"]) for r in reqs)
    st["exception_max_request_tokens"] = max([tc._est(r["messages"]) + EXC_MCT for r in reqs], default=0)
    rejected = 0
    if router is not None:
        store = tc._Store(store_path)
        model = router.model_for("service")
        for r in reqs:
            k = tc._key([model, r["messages"]])
            raw = store.get(k)
            if raw is None:
                resp = router.complete(model, r["messages"], EXC_MCT, OP_EXC, reasoning_effort="low",
                                       response_format={"type": "json_object"}, **(complete_kwargs or {}))
                raw = resp.text
                store.put(k, raw)
            e = parse_exception_answer(r, raw)
            if e:
                edges.append(e)
            else:
                rejected += 1
    st["exception_rejected_or_null"] = rejected
    uniq: dict[tuple, Edge] = {}
    for e in edges:
        uniq.setdefault((e.type, e.src_chunk_id, e.dst_chunk_id), e)
    out = [uniq[k] for k in sorted(uniq)]
    st.update(rs)
    st["by_type"] = dict(Counter(e.type for e in out))
    st["by_source"] = dict(Counter(e.source for e in out))
    st["unresolved_share"] = round(rs["refs_unresolved"] / rs["refs_found"], 4) if rs["refs_found"] else None
    st["edges_total"] = len(out)
    return out
