"""Which sentence of the answer is supported by which quote (no LLM).

The answer is split into sentences / list items with exact character offsets; every citation is attached to the 1-2
sentences it supports best. Score = EMB_W * cosine(sentence, quote_translation | quote) (bge-m3, cross-lingual) +
STEM_W * share of the sentence's content-word stems found in translation/quote + NUM_W * share of the sentence's numbers
found in the quote. Attached only above THRESHOLD. The text of the answer is never changed: the frontend puts
superscript markers after `Span.end`.

API:  align(text, citations, lang, embed=None) -> list[Span]          (spans that carry >= 1 marker)
      align_full(...) -> Alignment(sentences, spans, citation_sentences)
      split_sentences(text) -> list[(start, end)]   with text[start:end] == the sentence (stripped, no list marker)
`citations` = list of dicts or objects with `quote` and optional `quote_translation`.
`embed(list[str]) -> array[n, d]` (default: the app's bge-m3 encoder; injectable for tests)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

import numpy as np

THRESHOLD = 0.45          # calibrated on real answers, see reports/system/cite_align_check.md
EMB_W, STEM_W, NUM_W = 0.60, 0.30, 0.10
MAX_SENT_PER_CITATION = 2
GROUP_MAX = 5             # a citation whose quote holds several sentences may back up to this many answer sentences
GROUP_RATIO = 0.80        # ... each scoring at least this share of the best one
SECOND_RATIO = 0.90       # the 2nd sentence only if its score >= SECOND_RATIO * best
MIN_CONTENT_WORDS = 3     # shorter sentences ("Ось кроки:") never get a marker
TERM_BIGRAM_W = 0.12      # "(zoo map)" in the sentence and "zoo map" in the original quote
TERM_WORD_W = 0.04        # share of single parenthetical Latin words found in the original quote (max)
BIGRAM_W = 0.07           # stem-bigram overlap sentence <-> quote translation / original
COMPETE_RATIO = 0.95      # an unmarked runner-up sentence within this share of the best wins a contested best
COMPETE_MARGIN = 0.08     # ... when the best is taken by another citation that scores this much higher there


@dataclass
class Span:
    start: int
    end: int
    citation_indexes: list[int] = field(default_factory=list)
    sentence_index: int = 0

    def to_dict(self) -> dict:
        return {"start": self.start, "end": self.end, "citation_indexes": list(self.citation_indexes)}


@dataclass
class Alignment:
    sentences: list[tuple[int, int]]
    spans: list[Span]
    citation_sentences: list[list[int]]       # per citation: indexes into `sentences` (empty = unattached)
    scores: Any = None                        # [n_citations, n_sentences] score matrix the alignment was made from


# ------------------------------------------------------------------ sentence splitting
_ABBR = {"с", "ст", "p", "pp", "s", "str", "рис", "напр", "т", "д", "п", "пор", "ін", "no", "nr", "fig", "e", "g", "i",
         "vs", "etc", "tj", "np", "itd", "itp", "тощо", "див", "мал", "табл", "пр", "mr", "dr", "ok"}
_LIST_MARK = re.compile(r"^(\s*)((?:\d{1,2}|[a-zA-Zа-яА-ЯіїєґІЇЄҐ])[.)]|[-–—•*·▪])\s+")
_END = re.compile(r"([.!?…]+[\"'»”)\]]*|:)(?=\s)")
_STARTS = re.compile(r"[\s\"'«“(\[*]*[A-ZА-ЯІЇЄҐĄĆĘŁŃÓŚŹŻ0-9]")


def _is_abbrev(chunk: str) -> bool:
    m = re.search(r"([^\W\d_]+|\d+)\.[\"'»”)\]]*$", chunk, re.U)
    if not m:
        return False
    w = m.group(1)
    return w.lower() in _ABBR or (len(w) == 1 and w.isalpha())


def split_sentences(text: str) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    pos = 0
    for line in text.split("\n"):
        ls, le = pos, pos + len(line)
        pos = le + 1
        if not line.strip():
            continue
        body_s = ls
        m = _LIST_MARK.match(line)
        if m:
            body_s = ls + m.end()
        seg_start = body_s
        for em in _END.finditer(text, body_s, le):
            end = em.end(1)
            if em.group(1) == ":":                       # a colon closes a sentence only at the end of the line
                if text[end:le].strip():
                    continue
            else:
                rest = text[em.end():le]
                if rest.strip() and not _STARTS.match(rest):
                    continue
                if _is_abbrev(text[seg_start:end]) and rest.strip():
                    continue
            _push(out, text, seg_start, end)
            seg_start = end
        _push(out, text, seg_start, le)
    return out


def _push(out: list, text: str, s: int, e: int) -> None:
    while s < e and text[s].isspace():
        s += 1
    while e > s and text[e - 1].isspace():
        e -= 1
    if e > s:
        out.append((s, e))


# ------------------------------------------------------------------ lexical features
_STOP = set("""the and for are that with this from have has not but you your can may will its their they them then than
into onto each any all one two when what which who whom whose where while also only more most such per via
що які який яка яке якщо або але для від при про між під над щоб цей ця це ці його її їх вони вона воно має мають
може можуть буде будуть також лише тільки коли після перед через без так але том тих них
jest są nie się dla lub oraz przez albo który która które gdy jeśli może mogą także tylko oraz przed po""".split())


def _words(s: str) -> list[str]:
    return re.findall(r"[^\W\d_]+", s.lower(), re.U)


def _stems(s: str) -> set[str]:
    return {w[:5] for w in _words(s) if len(w) >= 4 and w not in _STOP}


def _lat_stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def _latin_words(s: str) -> list[str]:
    return [_lat_stem(w) for w in re.findall(r"[a-z]+", s.lower())]


def _paren_terms(s: str) -> list[list[str]]:
    """Latin terms the answer puts in parentheses next to the translated term: '(zoo map)' -> [['zoo', 'map']]."""
    out = []
    for m in re.finditer(r"\(([^()]{2,60})\)", s):
        inner = m.group(1)
        if re.search(r"[^\W\d_]", re.sub(r"[A-Za-z\s\-'’,./]", "", inner)):   # non-Latin letters: not an original term
            continue
        for part in re.split(r"[,;/]", inner):
            ws = [w for w in _latin_words(part) if len(w) >= 3 and w not in _STOP]
            if ws:
                out.append(ws)
    return out


def _bigrams(s: str) -> set[tuple[str, str]]:
    ws = [w[:5] for w in _words(s) if len(w) >= 4 and w not in _STOP]
    return set(zip(ws, ws[1:]))


def _term_bonus(terms: list[list[str]], qwords: list[str], qbig: set[tuple[str, str]]) -> float:
    if not terms:
        return 0.0
    if any(len(t) >= 2 and any((a, b) in qbig for a, b in zip(t, t[1:])) for t in terms):
        return TERM_BIGRAM_W
    qset = set(qwords)
    ws = [w for t in terms for w in t]
    return TERM_WORD_W * sum(w in qset for w in ws) / len(ws)


def _nums(s: str) -> set[str]:
    return set(re.findall(r"\d+(?:[.,]\d+)?", s))


def _n_content(s: str) -> int:
    return sum(1 for w in _words(s) if len(w) >= 3 and w not in _STOP)


def _get(c: Any, k: str) -> str | None:
    return c.get(k) if isinstance(c, dict) else getattr(c, k, None)


def _unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32)
    n = np.linalg.norm(v, axis=1, keepdims=True)
    return v / np.maximum(n, 1e-9)


def score_matrix(text: str, sents: Sequence[tuple[int, int]], citations: Sequence[Any],
                 embed: Callable | None = None) -> np.ndarray:
    """[n_citations, n_sentences] scores in 0..1 (0 for sentences that are too short)."""
    stext = [text[a:b] for a, b in sents]
    n, k = len(citations), len(stext)
    sc = np.zeros((n, k), dtype=np.float32)
    if not n or not k:
        return sc
    if embed is None:
        from ..ingest import indexer
        embed = indexer.get_encoder()
    ctexts: list[list[str]] = []
    for c in citations:
        ts = [t for t in (_get(c, "quote_translation"), _get(c, "quote")) if t and t.strip()]
        ctexts.append(ts)
    flat = [t for ts in ctexts for t in ts]
    vecs = _unit(embed(stext + flat)) if flat else _unit(embed(stext))
    sv, cv = vecs[:k], vecs[k:]
    off = 0
    for i, ts in enumerate(ctexts):
        idx = list(range(off, off + len(ts)))
        off += len(ts)
        if not ts:
            continue
        cos = (sv @ cv[idx].T).max(axis=1)                       # best of translation / original
        cstems = set().union(*[_stems(t) for t in ts])
        cnums = set().union(*[_nums(t) for t in ts])
        cbig = set().union(*[_bigrams(t) for t in ts])
        qwords = _latin_words(_get(citations[i], "quote") or "")
        qbig = set(zip(qwords, qwords[1:]))
        for j, s in enumerate(stext):
            if _n_content(s) < MIN_CONTENT_WORDS:
                continue
            ss, sn = _stems(s), _nums(s)
            stem = len(ss & cstems) / len(ss) if ss else 0.0
            num = len(sn & cnums) / len(sn) if sn else 0.0
            sb = _bigrams(s)
            big = len(sb & cbig) / len(sb) if sb else 0.0
            term = _term_bonus(_paren_terms(s), qwords, qbig)
            sc[i, j] = EMB_W * max(0.0, float(cos[j])) + STEM_W * stem + NUM_W * num + BIGRAM_W * big + term
    return sc


def _group_limit(citation: Any) -> int:
    """How many answer sentences one citation may carry a marker on: 2, or more when its quote (translation) is itself
    several sentences long (one citation then backs a group of related sentences)."""
    t = _get(citation, "quote_translation") or _get(citation, "quote") or ""
    n = len(split_sentences(t))
    return max(MAX_SENT_PER_CITATION, min(GROUP_MAX, n))


def _compete(sc: np.ndarray, i: int, order: list[int], best: list[int], taken: set[int], thr: float) -> list[int]:
    """Prefer an unmarked sentence over a best sentence that another citation claims clearly more strongly."""
    if not order:
        return order
    b = int(order[0])
    others = [k for k in range(len(best)) if k != i and best[k] == b and sc[k, b] >= thr]
    if not others or max(sc[k, b] for k in others) < sc[i, b] + COMPETE_MARGIN:
        return order
    for j in np.argsort(-sc[i], kind="stable")[1:4]:
        j = int(j)
        if sc[i, j] < max(thr, COMPETE_RATIO * sc[i, b]):
            break
        if j not in taken:
            return [j]
    return order


def align_full(text: str, citations: Sequence[Any], lang: str | None = None, embed: Callable | None = None,
               threshold: float = THRESHOLD) -> Alignment:
    sents = split_sentences(text or "")
    sc = score_matrix(text or "", sents, citations, embed)
    cit_sents: list[list[int]] = []
    marks: dict[int, list[int]] = {}
    best = [int(np.argmax(sc[i])) if sc.shape[1] else -1 for i in range(len(citations))]
    taken = {b for i, b in enumerate(best) if b >= 0 and sc[i, b] >= threshold}
    for i in range(len(citations)):
        limit = _group_limit(citations[i])
        order = [j for j in np.argsort(-sc[i], kind="stable")[:limit] if sc[i, j] >= threshold]
        order = _compete(sc, i, order, best, taken, threshold)
        if len(order) >= 2 and sc[i, order[1]] < SECOND_RATIO * sc[i, order[0]] and limit == MAX_SENT_PER_CITATION:
            order = order[:1]
        elif len(order) >= 2 and limit > MAX_SENT_PER_CITATION:      # a long quote backs a group of sentences
            order = [order[0]] + [j for j in order[1:] if sc[i, j] >= GROUP_RATIO * sc[i, order[0]]]
        order = sorted(int(j) for j in order)
        cit_sents.append(order)
        for j in order:
            marks.setdefault(j, []).append(i)
    spans = [Span(sents[j][0], sents[j][1], sorted(ci), j) for j, ci in sorted(marks.items())]
    return Alignment(sents, spans, cit_sents, sc)


def align(answer_text: str, citations: Sequence[Any], lang: str | None = None,
          embed: Callable | None = None) -> list[Span]:
    return align_full(answer_text, citations, lang, embed).spans


SUPPORT_THRESHOLD = 0.60   # weak_support below this; chosen from reports/system/support_score_check.md


def support_scores(text: str, al: Alignment, citations: Sequence[Any], embed: Callable | None = None,
                  threshold: float | None = None) -> dict:
    """Approximate MEANING check (no LLM): for every sentence that carries a marker, support = max cosine (bge-m3) between
    the sentence and the quote_translation (else the verbatim quote, cross-lingual) of the citations attached to it.
    Returns {"scores": {sentence_index: float}, "weak_support": [sentence indexes below threshold], "threshold": t}.
    Sentences WITHOUT a marker (opening, transitions, plain-word explanations) are never judged or flagged.
    Diagnostic only: it does not change the answer or the API response."""
    thr = SUPPORT_THRESHOLD if threshold is None else threshold
    pairs: dict[int, list[int]] = {}
    for ci, js in enumerate(al.citation_sentences):
        for j in js:
            pairs.setdefault(j, []).append(ci)
    if not pairs:
        return {"scores": {}, "weak_support": [], "threshold": thr}
    if embed is None:
        from ..ingest import indexer
        embed = indexer.get_encoder()
    stext = {j: text[al.sentences[j][0]:al.sentences[j][1]] for j in pairs}
    ctext: dict[int, str] = {}
    for cis in pairs.values():
        for ci in cis:
            c = citations[ci]
            t = (_get(c, "quote_translation") or "").strip() or (_get(c, "quote") or "").strip()
            if t:
                ctext[ci] = t
    sj, ck = sorted(stext), sorted(ctext)
    if not ck:
        return {"scores": {}, "weak_support": [], "threshold": thr}
    v = _unit(embed([stext[j] for j in sj] + [ctext[i] for i in ck]))
    sv, cv = v[:len(sj)], v[len(sj):]
    out: dict[int, float] = {}
    for a, j in enumerate(sj):
        vals = [float(sv[a] @ cv[ck.index(ci)]) for ci in pairs[j] if ci in ctext]
        if vals:
            out[j] = round(max(vals), 4)
    return {"scores": out, "weak_support": sorted(j for j, x in out.items() if x < thr), "threshold": thr}


def insert_markers(text: str, spans: Sequence[Span]) -> str:
    """For reports: text with superscript-like markers [1][2] (1-based) after each marked sentence."""
    out, last = [], 0
    for sp in sorted(spans, key=lambda s: s.end):
        out.append(text[last:sp.end])
        out.append("".join(f"[{i + 1}]" for i in sp.citation_indexes))
        last = sp.end
    out.append(text[last:])
    return "".join(out)
