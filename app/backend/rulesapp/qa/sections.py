"""Section completion for sequence / general questions (no LLM).
A question about a sequence ("how to start", "setup", "my turn", "steps") needs the WHOLE section, not only the best
scored fragments. After the normal selection (2500 tokens) the fragments of the same top-level section (first part of
`section_path`) that are neighbours in document order are added up to EXPANDED_BUDGET tokens (priority: selected first,
then neighbours nearest to a selected fragment). After the answer the code (not the model) warns when the section goes
on beyond what the model saw: `continuation()` + `warning()`."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from . import ordering, retrieval, toc

EXPANDED_BUDGET = 3800
EXTRA_TOP = 4               # general questions: best not-selected reranked candidates tried before neighbours
MAX_SEQ_WORDS = 22          # cap for ordinary sequence patterns
MAX_SEQ_WORDS_STRONG = 40   # cap when a strong setup / turn pattern matches ("як почати гру", "set up", "підготов...")

_SEQ = [
    # uk
    r"як\s+(мені\s+|нам\s+)?(почати|починати|починається|розпочати|підготува\w*|розставити|налаштувати)",
    r"підготов\w*", r"розстановк\w*", r"початков\w*\s+(розстановк|налаштуван|крок)", r"\bпочаток\s+гри",
    r"що\s+(мені\s+|нам\s+)?(робити|роблю|можна\s+робити)\s+(в|у|на|під\s+час)\s+(свій|мій|наш|свого|мого|час)\s*\w*\s*хід",
    r"що\s+(відбувається|робити)\s+(під\s+час|протягом)\s+ходу", r"порядок\s+(ходу|ходів|дій|гри)", r"послідовність",
    r"\bкрок(и|ів)?\b", r"по\s+крока[хм]", r"\bетап(и|ів)\s+(ходу|гри)", r"\bфаз(и|а|ах)\s+ходу",
    r"структура\s+ходу", r"як\s+(проходить|виглядає|влаштований)\s+(хід|гра)",
    # en
    r"how\s+(do\s+(i|you|we)\s+|to\s+|can\s+i\s+|should\s+i\s+)(start|begin|set\s*up|prepare|get\s+started)",
    r"\bset\s*-?\s*up\b", r"getting\s+started", r"\bturn\s+(order|structure|sequence)\b", r"\border\s+of\s+play\b",
    r"\bsteps?\b", r"what\s+(do\s+i|can\s+i|should\s+i)\s+do\s+(on|in|during)\s+(my|a|the)\s+turn",
    r"phases?\s+of\s+(a|the|each)\s+turn", r"how\s+does\s+(a|the)\s+turn\s+work", r"walk\s+me\s+through",
    # pl
    r"jak\s+(zacząć|rozpocząć|przygotować|ustawić)", r"przygotowani\w*", r"kolejność", r"\bkrok(i|ów)?\b",
    r"co\s+(robić|mogę\s+robić)\s+w\s+(swojej|mojej)\s+turze", r"przebieg\s+tury", r"fazy\s+tury",
]
_SEQ_RE = re.compile("|".join(f"(?:{p})" for p in _SEQ), re.I)


_STRONG_RE = re.compile(
    r"як\s+(мені\s+|нам\s+)?(почати|починати|розпочати)\s+гр\w*|підготов\w*|розстановк\w*|\bset\s*-?\s*up\b|"
    r"how\s+(do\s+(i|you|we)\s+|to\s+|can\s+i\s+|should\s+i\s+)(start|begin|set\s*up|get\s+started)\b.*\bgame|"
    r"jak\s+(zacząć|rozpocząć|przygotować)|przygotowani\w*|"
    r"що\s+(мені\s+|нам\s+)?(робити|роблю)\s+(в|у|на)\s+(свій|мій|наш)\s*\w*\s*хід", re.I)


def is_sequence_question(q: str) -> bool:
    """Rules only: a question about a sequence (start / setup / turn order / steps). Length cap: MAX_SEQ_WORDS words,
    MAX_SEQ_WORDS_STRONG when a strong setup / turn pattern matches."""
    q = (q or "").strip()
    if not q or not _SEQ_RE.search(q):
        return False
    cap = MAX_SEQ_WORDS_STRONG if _STRONG_RE.search(q) else MAX_SEQ_WORDS
    return len(re.findall(r"\w+", q, re.U)) <= cap


def section_key(path: str | None) -> str | None:
    """Top-level part of section_path ('SETUP > Step 2' -> 'setup'); None if the fragment has no section."""
    top = (path or "").split(">")[0]
    top = " ".join(top.split()).lower()
    return top or None


_SETUP_RE = re.compile(r"set\s*-?\s*up|setting\s+up|getting started|підготов|розстановк|przygotow", re.I)
_TITLE_RE = re.compile(r"intro|overview|start|turn|play|вступ|початок|хід|гра|wstęp|tura", re.I)


def pick_main(counts: dict, question: str | None = None):
    """Main section. With a setup / turn `question`: sections whose title has that kind come first (most selected
    fragments wins). Otherwise (and as a fallback): setup-like titles first, then intro / turn titles, then the most
    selected fragments."""
    if not counts:
        return None
    qk = question_kind(question) if question else KIND_OTHER
    if qk != KIND_OTHER:
        pref = {k: v for k, v in counts.items() if title_kind(k[1]) == qk}
        if pref:
            return max(pref, key=lambda k: pref[k])      # max keeps the first on ties
    return max(counts, key=lambda k: (2 if _SETUP_RE.search(k[1] or "") else int(bool(_TITLE_RE.search(k[1] or ""))),
                                       counts[k]))


def _tok(c) -> int:
    return int(c.tokens or 0) or max(1, len(c.text) // 4)


def _section_rows(db: Session, document_id: str, key: str, method: str) -> list[m.Chunk]:
    rows = [c for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == document_id, m.Chunk.method == method))
            if c.pages and section_key(c.section_path) == key]
    rows.sort(key=lambda c: (ordering.chunk_pos(c), c.id))
    return rows


def expand(db: Session, chunks: Sequence[retrieval.RetrievedChunk], budget: int = EXPANDED_BUDGET,
           method: str = retrieval.DEFAULT_METHOD, question: str | None = None, cost=None,
           selected_first: bool = False, ranked_extra: Sequence[retrieval.RetrievedChunk] = (),
           kind: str | None = None, prefer: Sequence[retrieval.RetrievedChunk] = (),
           guaranteed: Sequence[str] = ()) -> list[retrieval.RetrievedChunk]:
    """Fill the REAL available context (`budget` = tokens left for fragments in this request; `cost(chunk)` = tokens a
    fragment takes in the request, default chunk.tokens) in priority order: selected chunks of the main section, its
    neighbours (nearest first), other selected chunks, neighbours of their sections. `selected_first`: all selected
    chunks before any neighbour (general questions). Nothing is cut afterwards; the request builder shows the result in
    document order. `ranked_extra`: reranked candidates that were not selected (general questions); the best
    EXTRA_TOP of them come right after the selected chunks, ahead of neighbours. At least one chunk is always kept. The main section follows the question topic (`pick_main`).
    `kind` (setup / turn): topic of the question when the planner or the routing knows it better than the words do.
    `prefer`: seed chunks (general.sequence_seeds); their sections ARE the main sections.
    `guaranteed`: ids of deliberately selected documents; their best selected chunks (retrieval.slot_first) come first."""
    cost = cost or (lambda c: c.tokens)
    cnt: dict = {}
    for c in chunks:
        k = (c.document_id, section_key(c.section_path))
        if k[1] is not None:
            cnt[k] = cnt.get(k, 0) + 1
    main = pick_main(cnt, question)
    qk = question_kind(question) if question else KIND_OTHER
    if qk == KIND_OTHER and kind in (KIND_SETUP, KIND_TURN):
        qk = kind
        if main is None or title_kind(main[1]) != kind:
            pref_k = {k: v for k, v in cnt.items() if title_kind(k[1]) == kind}
            main = max(pref_k, key=lambda k: pref_k[k]) if pref_k else main
    seed_keys = {(c.document_id, section_key(c.section_path)) for c in prefer if section_key(c.section_path)}
    # a heading mis-parsed as top level ("the Supply > TURN OVERVIEW") hides the topic: look at EVERY level of the path
    topic_keys = {(c.document_id, section_key(c.section_path)) for c in chunks
                  if qk != KIND_OTHER and any(title_kind(lv) == qk for lv in (c.section_path or "").split(">"))}
    mains = {k for k in cnt if k in topic_keys}
    if seed_keys & set(cnt):
        mains = seed_keys & set(cnt)                    # the sections the seeds sit in, whatever their titles say
    elif not mains and main:
        mains = {main}                                  # topic sections (all of the asked kind) or the single main one

    def is_main(c):
        return (c.document_id, section_key(c.section_path)) in mains

    sel_main = [c for c in chunks if is_main(c)]
    sel_other = [c for c in chunks if not is_main(c)]
    topical = qk != KIND_OTHER
    seen = {c.id for c in chunks}
    cands: list[tuple[int, int, retrieval.RetrievedChunk]] = []
    for doc, key in dict.fromkeys((c.document_id, section_key(c.section_path)) for c in chunks):
        if key is None:
            continue
        rows = _section_rows(db, doc, key, method)
        sel_idx = [i for i, r in enumerate(rows) if r.id in seen]
        for i, r in enumerate(rows):
            if r.id in seen or toc.is_toc_chunk(r.text):
                continue
            dist = min((abs(i - j) for j in sel_idx), default=10 ** 6)
            if topical and (doc, key) in mains and sel_idx and i < min(sel_idx):
                dist = -10 ** 6 + i          # setup / turn question: the part before the selected chunks, from the start
            cands.append((dist, ordering.chunk_pos(r), retrieval.RetrievedChunk(
                r.id, r.document_id, list(r.pages), r.section_path, r.text, None, _tok(r))))
    cands.sort(key=lambda x: (x[0], x[1]))
    nb_main = [c for _, _, c in cands if is_main(c)]
    nb_other = [c for _, _, c in cands if not is_main(c)]
    extra = sorted((c for c in ranked_extra if c.id not in seen), key=lambda c: -(c.rerank_score or 0))[:EXTRA_TOP]
    order = ((sel_main + sel_other + extra + nb_main + nb_other) if selected_first
             else (sel_main + nb_main + sel_other + nb_other))
    order = retrieval.slot_first(order, guaranteed, budget, cost)
    out: list[retrieval.RetrievedChunk] = []
    used = 0
    for c in order:
        w = cost(c)
        if used + w <= budget or not out:
            out.append(c)
            used += w
    return out


@dataclass
class Continuation:
    document_id: str
    page: int
    last_page: int
    section_title: str = ""        # continuation_v2 only
    kind: str = "other"            # 'setup' | 'turn' | 'other' (continuation_v2 only)

    @property
    def pages(self) -> str:
        return str(self.page) if self.page == self.last_page else f"{self.page}–{self.last_page}"


def continuation(db: Session, used: Sequence, method: str = retrieval.DEFAULT_METHOD,
                 window: int = EXPANDED_BUDGET) -> Continuation | None:
    """The main section (most used fragments; tie: first in document order) continues if, after the shown block
    that starts at its first used fragment, it has fragments that were not shown. Pages = the next `window` tokens of the unshown part."""
    groups: dict[tuple[str, str], list] = {}
    for c in ordering.sort_chunks(used):
        k = section_key(_g(c, "section_path"))
        if k is not None:
            groups.setdefault((_g(c, "document_id"), k), []).append(c)
    if not groups:
        return None
    doc, key = pick_main({k: len(v) for k, v in groups.items()})      # max keeps the first on ties
    shown = {_g(c, "id") for c in used}
    rows = _section_rows(db, doc, key, method)
    first = next((i for i, r in enumerate(rows) if r.id in shown), None)
    if first is None:
        return None
    i = first                                        # the shown block that starts the section ...
    while i < len(rows) and rows[i].id in shown:
        i += 1
    rest = [r for r in rows[i:] if r.id not in shown]    # ... and what follows it (stray later fragments ignored)
    if not rest:
        return None
    take, tot = [], 0
    for r in rest:
        if take and tot + _tok(r) > window:
            break
        take.append(r)
        tot += _tok(r)
    pages = [p for r in take for p in r.pages]
    return Continuation(doc, min(pages), max(pages))


def _g(o, k):
    return o.get(k) if isinstance(o, dict) else getattr(o, k, None)


_WARN = {
    "uk": "Це лише перші кроки; підготовка продовжується в правилах (с. {p}).",
    "pl": "To tylko pierwsze kroki; przygotowanie jest opisane dalej w zasadach (s. {p}).",
    "en": "This covers only the first steps; the setup continues in the rules (p. {p}).",
}


def warning(lang: str | None, pages: str) -> str:
    return _WARN.get((lang or "").lower(), _WARN["en"]).format(p=pages)


# ---------------------------------------------------------------- continuation_v2: structured "read more" link
_TURN_RE = re.compile(r"\bturns?\b|\brounds?\b|phase|gameplay|game\s*play|how to play|\bхід|\bходу|\bходи|раунд|фаз|"
                      r"ігровий процес|przebieg|\btur[ayęie]\b|runda|faza|rozgrywk", re.I)
_Q_SETUP_RE = re.compile(r"set\s*-?\s*up|getting started|\b(how|jak|як)\b.*\b(start|begin|zacząć|rozpocząć|почати|починати|розпочати)|"
                         r"підготов|підготув|розстановк|початков|початок\s+гри|przygotow|ustawi|розставит|налаштув", re.I)
_Q_TURN_RE = re.compile(r"\bturns?\b|\bхід\b|\bходу\b|\bходів\b|\btur[zeay]\b|\btury\b|"
                        r"phases?\s+of|фаз|order of play|порядок\s+(ходу|дій)|kolejność|przebieg", re.I)
MIN_REST_TOKENS = 120
MAX_PAGES_AWAY = 4
NOISY_SHARE = 0.6
KIND_SETUP, KIND_TURN, KIND_OTHER = "setup", "turn", "other"


def title_kind(title: str | None) -> str:
    t = title or ""
    if _SETUP_RE.search(t):
        return KIND_SETUP
    return KIND_TURN if _TURN_RE.search(t) else KIND_OTHER


def question_kind(q: str | None) -> str:
    """Topic of a sequence question: setup / turn / other. Setup wins when both are present ('set up ... turn order')."""
    q = q or ""
    if _Q_SETUP_RE.search(q):
        return KIND_SETUP
    return KIND_TURN if _Q_TURN_RE.search(q) else KIND_OTHER


def section_title(path: str | None) -> str:
    """Human title: top level of section_path with the original casing."""
    return " ".join((path or "").split(">")[0].split())


def _norm_words(s: str) -> str:
    return " ".join(re.findall(r"\w+", (s or "").lower(), re.U))


def is_noisy_key(db: Session, document_id: str, key: str, rows_all: Sequence, doc_title: str | None = None) -> bool:
    """Top-level key shared by > 60% of the document's chunks, or looks like a running header / the game title."""
    n = len(rows_all)
    if n >= 5 and sum(1 for r in rows_all if section_key(r.section_path) == key) / n > NOISY_SHARE:
        return True
    k, dt = _norm_words(key), _norm_words(doc_title or "")
    if len(key) > 70 or not k:
        return True
    if dt and len(k) >= 4 and (k == dt or (len(k) >= 8 and k in dt) or (len(dt) >= 8 and dt in k)):
        return True
    if re.fullmatch(r"[\W\d_]*(page|стор\w*|strona|s\.)?[\W\d_]*", key, re.I):
        return True
    return False


def continuation_v2(db: Session, used: Sequence, question: str, method: str = retrieval.DEFAULT_METHOD,
                    window: int = EXPANDED_BUDGET) -> Continuation | None:
    """Quiet 'read more' pointer (structured data, never text of the answer). None unless: the question topic matches
    the kind of the main section title; the unshown remainder starts within 1 page after the shown block, is
    >= MIN_REST_TOKENS tokens, and lies <= MAX_PAGES_AWAY pages from the shown block; section_path is not noisy."""
    groups: dict[tuple[str, str], list] = {}
    for c in ordering.sort_chunks(used):
        k = section_key(_g(c, "section_path"))
        if k is not None:
            groups.setdefault((_g(c, "document_id"), k), []).append(c)
    if not groups:
        return None
    doc, key = pick_main({k: len(v) for k, v in groups.items()}, question)
    title = section_title(_g(groups[(doc, key)][0], "section_path"))
    kind, qk = title_kind(title), question_kind(question)
    if kind != qk:
        return None
    all_rows = list(db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc, m.Chunk.method == method)))
    d = db.get(m.Document, doc)
    if is_noisy_key(db, doc, key, all_rows, d.title if d else None):
        return None
    shown = {_g(c, "id") for c in used}
    rows = _section_rows(db, doc, key, method)
    first = next((i for i, r in enumerate(rows) if r.id in shown), None)
    if first is None:
        return None
    i = first
    while i < len(rows) and rows[i].id in shown:
        i += 1
    shown_pages = [p for r in rows[first:i] for p in r.pages]
    if not shown_pages:
        return None
    last_shown = max(shown_pages)
    take, tot, prev = [], 0, last_shown
    for r in rows[i:]:
        if r.id in shown:
            continue
        lo, hi = min(r.pages), max(r.pages)
        if lo > prev + 1 or lo > last_shown + MAX_PAGES_AWAY:       # contiguity, distance
            break
        if take and tot + _tok(r) > window:
            break
        take.append(r)
        tot += _tok(r)
        prev = max(prev, hi)
    if not take or tot < MIN_REST_TOKENS:
        return None
    pages = [p for r in take for p in r.pages if p <= last_shown + MAX_PAGES_AWAY]
    if not pages:
        return None
    return Continuation(doc, min(pages), max(pages), title, kind)


_MORE = {
    "uk": "Далі в правилах: «{title}», с. {p}",
    "pl": "Dalej w zasadach: „{title}”, s. {p}",
    "en": "More in the rules: “{title}”, p. {p}",
}


def more_label(lang: str | None, section_title: str, pages: str) -> str:
    """Neutral link label (never says the answer is incomplete). Empty title -> only the pages."""
    t = _MORE.get((lang or "").lower(), _MORE["en"])
    if not (section_title or "").strip():
        t = t.split(":")[0] + ": {p}"
    return t.format(title=section_title, p=pages)
