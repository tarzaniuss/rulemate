"""Post-processing of the sentence -> citation alignment (no LLM), applied after cite_align.align_full:

  1. strict second marker: a sentence keeps a 2nd (3rd ...) marker only if that citation scores near the best one for the
     sentence AND brings content (stems / numbers) that the better-scoring citations do not cover. A citation never loses ALL
     its markers (its best-scoring original attachment stays), so a citation does not vanish from the answer.
  2. missing citations: a sentence that states a rule (not framing, see content.support.is_framing; or a list item) and has no
     marker gets a supporting passage: first an existing citation, else a window of a context excerpt (verified quote span,
     cosine >= SUPPORT_THRESHOLD). New citations are appended to the list.
  3. renumber: citations are ordered by the first appearance of their marker in the text; unreferenced ones go last.

The text of the answer is never changed. Thresholds: the project's SUPPORT_THRESHOLD, NEAR_RATIO read off stored answers
(chosen on the stored answers of runs/2026-11-02_hrag, 2026-10-22_demo_final_v14b, 2026-10-21_demo_final_v12b)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

import numpy as np

from . import cite_align as ca

NEAR_RATIO = 0.80          # 2nd+ marker: score >= this share of the best citation's score for the sentence
MIN_GAIN = 1               # ... and it covers at least this many sentence stems/numbers the better citations miss
ADD_THRESHOLD_CROSS = 0.70  # best passage must score this much (bge-m3 cosine, sentence vs passage in another language); random
                            # same-game pairs: p99 0.674 (cross-lingual), 0.693 (same language); true pairs' median 0.78 / 0.86
ADD_THRESHOLD_SAME = 0.70   # ... and this much for a passage in the answer language / a translation (calibrated: scripts/cite_add_calibrate.py)
ADD_MARGIN = 0.08           # ... and lead the best passage from a DIFFERENT place of the rules by this much (top-1 hits the cited
                            # place in 98.9% of cases at 0.08 vs 96.4% at 0.05, 86.3% without a margin; reports/system/cite_add_calibration_thresholds.md)
TWIN = 0.85                # ... unless the two passages say the same thing (the rule is written twice, e.g. rulebook + almanac):
                           # window-window cosine; runs/2026-12-01_cite_margin (experiments/cite_margin.yaml): +5 of 256, correct share kept
TIE = 0.02                  # an existing citation of the same place within this score wins over a new passage
RESTATE_RATIO = 0.75        # a sentence whose content stems are this much covered by the other sentences only restates them
MIN_REST = 2                # the lead-in rule needs at least this many sentences after the first
MAX_ADD = 8                # safety cap on citations added to one answer


@dataclass
class Refined:
    alignment: ca.Alignment              # in the NEW citation order
    citations: list[Any]                 # original citations + added ones, in the NEW order
    added: list[dict] = field(default_factory=list)       # [{citation_index, sentence_index, support, chunk_id}] (pre-order idx)
    attached: list[dict] = field(default_factory=list)    # existing citation attached to a rule sentence
    dropped: list[dict] = field(default_factory=list)     # second markers removed
    order: list[int] = field(default_factory=list)        # new position -> old citation index


def _ctext(c: Any) -> str:
    return " ".join(t for t in (ca._get(c, "quote_translation"), ca._get(c, "quote")) if t)


def _content(t: str) -> set[str]:
    return ca._stems(t) | {"#" + n for n in ca._nums(t)}


def _marks_of(al: ca.Alignment) -> dict[int, list[int]]:
    marks: dict[int, list[int]] = {}
    for ci, js in enumerate(al.citation_sentences):
        for j in js:
            marks.setdefault(j, []).append(ci)
    return marks


def _build(sents: list[tuple[int, int]], marks: dict[int, list[int]], n: int, scores=None) -> ca.Alignment:
    cs: list[list[int]] = [[] for _ in range(n)]
    for j, cis in marks.items():
        for ci in cis:
            cs[ci].append(j)
    spans = [ca.Span(sents[j][0], sents[j][1], sorted(set(cis)), j) for j, cis in sorted(marks.items()) if cis]
    return ca.Alignment(sents, spans, [sorted(x) for x in cs], scores)


# ------------------------------------------------------------------ 1. strict second marker
def strict_markers(text: str, citations: Sequence[Any], al: ca.Alignment, sc: np.ndarray,
                   near_ratio: float = NEAR_RATIO, min_gain: int = MIN_GAIN) -> tuple[ca.Alignment, list[dict]]:
    marks = {j: list(cs) for j, cs in _marks_of(al).items()}
    dropped: list[dict] = []
    for j, cs in list(marks.items()):
        if len(cs) < 2:
            continue
        cs = sorted(cs, key=lambda c: (-float(sc[c, j]), c))
        s = text[al.sentences[j][0]:al.sentences[j][1]]
        need = _content(s)
        have = _content(_ctext(citations[cs[0]]))
        kept = [cs[0]]
        for c in cs[1:]:
            cc = _content(_ctext(citations[c]))
            if sc[c, j] >= near_ratio * sc[cs[0], j] and len((need - have) & cc) >= min_gain:
                kept.append(c)
                have |= cc
            else:
                dropped.append({"citation_index": c, "sentence_index": j})
        marks[j] = kept
    # a citation never disappears: give back its best original attachment
    now = {c for cs in marks.values() for c in cs}
    for c in sorted({d["citation_index"] for d in dropped} - now):
        j = max(al.citation_sentences[c], key=lambda x: float(sc[c, x]))
        marks[j].append(c)
        dropped = [d for d in dropped if not (d["citation_index"] == c and d["sentence_index"] == j)]
    return _build(al.sentences, marks, len(citations), sc), dropped


# ------------------------------------------------------------------ 2. add missing citations
def _is_list_item(text: str, a: int) -> bool:
    ls = text.rfind("\n", 0, a) + 1
    le = text.find("\n", a)
    m = ca._LIST_MARK.match(text[ls:le if le >= 0 else len(text)])
    return bool(m) and a >= ls + m.end() and not text[ls + m.end():a].strip()


def _has_term(s: str) -> bool:
    """A number or a game term (capitalised word inside the sentence, quoted / bold phrase): the sentence is not mere framing."""
    from ..content import support as sup
    return bool(re.search(r"\d", s)) or bool(sup._TERM_TOKEN.search(s))


def _stem_containment(s: str, others: Sequence[str]) -> float:
    """Share of the content stems of `s` found in the union of `others` (1.0 = everything it says is said elsewhere)."""
    st = ca._stems(s)
    if not st:
        return 0.0
    pool: set[str] = set()
    for o in others:
        pool |= ca._stems(o)
    return len(st & pool) / len(st)


def is_lead_in(text: str, al: ca.Alignment, j: int) -> bool:
    """Opening sentence of the answer that only announces what follows: the first sentence, not a list item, no number and no
    game term, and at least MIN_REST sentences follow. Such a sentence frames the answer; it is not a rule."""
    if j != 0 or len(al.sentences) <= MIN_REST or _is_list_item(text, al.sentences[0][0]):
        return False
    return not _has_term(text[al.sentences[0][0]:al.sentences[0][1]])


def restates_others(text: str, al: ca.Alignment, j: int, ratio: float = RESTATE_RATIO) -> bool:
    """The sentence says nothing its neighbours do not say: >= `ratio` of its content stems occur in the other sentences and it
    has neither number nor game term. It is a summary / repetition and gets no marker of its own."""
    a, b = al.sentences[j]
    s = text[a:b]
    if _has_term(s) or _is_list_item(text, a):
        return False
    return _stem_containment(s, [text[x:y] for k, (x, y) in enumerate(al.sentences) if k != j]) >= ratio


def rule_sentences(text: str, al: ca.Alignment, citations: Sequence[Any]) -> list[int]:
    """Unmarked sentences that look like rule statements: enough content words, not framing (content.support.is_framing), not
    an opening lead-in, not a restatement of other sentences; or a numbered / bulleted list item."""
    from ..content import support as sup
    cstems: set[str] = set()
    for c in citations:
        cstems |= ca._stems(_ctext(c))
    marked = {j for j, cs in _marks_of(al).items() if cs}
    out = []
    for j, (a, b) in enumerate(al.sentences):
        s = text[a:b]
        if j in marked or ca._n_content(s) < ca.MIN_CONTENT_WORDS:
            continue
        if _is_list_item(text, a):
            out.append(j)
        elif not (sup.is_framing(s, cstems) or is_lead_in(text, al, j) or restates_others(text, al, j)):
            out.append(j)
    return out


# --- whole sentences of an excerpt (PDF text wraps lines in the middle of a sentence)
_TERMINAL = re.compile(r"[.!?…][\"'»”)\]]*$")
_SENT_END = re.compile(r"([.!?…]+[\"'»”)\]]*)(?=\s)")
MIN_WINDOW_WORDS = 5


def _units(text: str) -> list[tuple[int, int]]:
    """Runs of lines that belong together: a line break inside a sentence does not split; a blank line, a list mark, a line
    that ends with sentence punctuation / a colon, or a heading-like line (<= 3 words, next line starts a sentence) does."""
    lines, pos = [], 0
    for ln in text.split("\n"):
        lines.append((pos, pos + len(ln)))
        pos += len(ln) + 1
    out: list[tuple[int, int]] = []
    cur: tuple[int, int] | None = None
    prev = ""
    for a, b in lines:
        ln = text[a:b]
        if not ln.strip():
            if cur:
                out.append(cur)
            cur, prev = None, ""
            continue
        if cur is not None and (ca._LIST_MARK.match(ln) or _TERMINAL.search(prev.rstrip()) is not None
                                or prev.rstrip().endswith(":")
                                or (len(prev.split()) <= 3 and ca._STARTS.match(ln))):
            out.append(cur)
            cur = None
        cur = (a, b) if cur is None else (cur[0], b)
        prev = ln
    if cur:
        out.append(cur)
    return out


def excerpt_sentences(text: str) -> list[tuple[int, int, bool]]:
    """(start, end, complete) for every sentence of an excerpt. complete = it starts like a sentence (capital letter, digit,
    opening quote) and ends with sentence punctuation, i.e. it is not cut by the excerpt boundary or a heading."""
    raw: list[tuple[int, int]] = []
    for ua, ub in _units(text):
        m = ca._LIST_MARK.match(text[ua:ub])
        s0 = ua + (m.end() if m else 0)
        seg = s0
        for em in _SENT_END.finditer(text, s0, ub):
            rest = text[em.end():ub]
            if rest.strip() and not ca._STARTS.match(rest):
                continue
            if ca._is_abbrev(text[seg:em.end(1)]) and rest.strip():
                continue
            raw.append((seg, em.end(1)))
            seg = em.end()
        if text[seg:ub].strip():
            raw.append((seg, ub))
    res = []
    for a, b in raw:
        while a < b and text[a].isspace():
            a += 1
        while b > a and text[b - 1].isspace():
            b -= 1
        if b > a:
            sent = text[a:b]
            res.append((a, b, bool(ca._STARTS.match(sent)) and _TERMINAL.search(sent) is not None))
    return res


def _windows(passage: str) -> list[str]:
    """Verbatim slices of the passage made of 1-2 consecutive COMPLETE sentences."""
    sp = excerpt_sentences(passage)
    wins = [passage[a:b] for a, b, ok in sp if ok]
    wins += [passage[sp[i][0]:sp[i + 1][1]] for i in range(len(sp) - 1) if sp[i][2] and sp[i + 1][2]]
    return [w for w in wins if len(ca._words(w)) >= MIN_WINDOW_WORDS]


@dataclass
class Cand:
    text: str
    kind: str                  # "cit" (existing citation) | "chunk" (new passage of a context excerpt)
    ref: Any                   # citation index | chunk
    cross: bool                # the excerpt is in another language than the answer


def _same_place(a: str, b: str, ratio: float = 0.5) -> bool:
    """Two windows cover the same part of the rules: >= ratio of the shorter one's words occur in the other."""
    wa, wb = set(ca._words(a)), set(ca._words(b))
    if not wa or not wb:
        return False
    return len(wa & wb) / min(len(wa), len(wb)) >= ratio


def pick(row: Sequence[float], cands: Sequence[Cand], thr_cross: float, thr_same: float, margin: float,
         twin: Callable[[int, int], float] | None = None) -> tuple[int, float, float] | None:
    """The one candidate that supports a sentence: best score >= its threshold (cross-lingual pairs have their own one) AND
    ahead of the best candidate from a DIFFERENT place of the rules by >= `margin`, unless twin(best, rival) >= TWIN (the two places
    say the same thing, so either is right). Among windows of the same place an
    existing citation wins a near tie. -> (candidate index, score, margin) or None."""
    if not len(cands):
        return None
    order = np.argsort(-np.asarray(row))
    best = int(order[0])
    top = float(row[best])
    if top < (thr_cross if cands[best].cross else thr_same):
        return None
    rk = next((int(k) for k in order[1:] if not _same_place(cands[int(k)].text, cands[best].text)), None)
    rival = float(row[rk]) if rk is not None else 0.0
    if top - rival < margin and not (twin is not None and rk is not None and twin(best, rk) >= TWIN):
        return None
    for k in order:
        k = int(k)
        if top - float(row[k]) > TIE:
            break
        if cands[k].kind == "cit" and _same_place(cands[k].text, cands[best].text):
            best = k
            break
    return best, float(row[best]), top - rival


def add_missing(text: str, citations: list[Any], al: ca.Alignment, chunks: Sequence[Any], embed: Callable,
                make_citation: Callable[[Any, str], Any] | None, skip: set[int] = frozenset(),
                same_docs: set[str] | frozenset = frozenset(), translate: Callable[[list[Any]], list[Any]] | None = None,
                thr_cross: float = ADD_THRESHOLD_CROSS, thr_same: float = ADD_THRESHOLD_SAME, margin: float = ADD_MARGIN
                ) -> tuple[ca.Alignment, list[Any], list[dict], list[dict]]:
    """(alignment, citations + added, added, attached). A rule sentence without a marker gets the single best supporting
    passage (see pick): an existing citation, or a new one made of whole sentences of a context excerpt
    (make_citation(chunk, window) -> verified citation | None). A new citation from a document that is not in `same_docs`
    (another language than the answer) must be translated: translate(new citations) -> list of the same length, None for a
    failed translation; without `translate` such passages are not added. The translation must itself support the sentence
    (>= thr_same). Anything uncertain leaves the sentence unmarked."""
    todo = [j for j in rule_sentences(text, al, citations) if j not in skip]
    if not todo or not chunks:
        return al, list(citations), [], []
    cits = list(citations)
    marks = {j: list(cs) for j, cs in _marks_of(al).items()}
    cand: list[Cand] = []
    for i, c in enumerate(cits):
        cross = ca._get(c, "document_id") not in same_docs
        cand += [Cand(w, "cit", i, cross) for w in _windows(ca._get(c, "quote") or "")]
    for ch in chunks:
        cross = ca._get(ch, "document_id") not in same_docs
        cand += [Cand(w, "chunk", ch, cross) for w in _windows(ca._get(ch, "text") or "")]
    if not cand:
        return al, cits, [], []
    stext = {j: text[al.sentences[j][0]:al.sentences[j][1]] for j in todo}
    v = ca._unit(embed([stext[j] for j in todo] + [c.text for c in cand]))
    sim = v[:len(todo)] @ v[len(todo):].T
    cv = v[len(todo):]
    plan: list[tuple[int, Cand, float, float]] = []
    for a, j in enumerate(todo):
        got = pick(sim[a], cand, thr_cross, thr_same, margin, twin=lambda x, y: float(cv[x] @ cv[y]))
        if got:
            plan.append((j, cand[got[0]], got[1], got[2]))
    # new citations: verified once per passage, cross-lingual ones translated in one batch
    fresh: dict[tuple, Any] = {}
    if make_citation is not None:
        for j, c, _, _ in plan:
            key = (ca._get(c.ref, "id"), c.text) if c.kind == "chunk" else None
            if key and key not in fresh and len(fresh) < MAX_ADD:
                nc = make_citation(c.ref, c.text)
                if nc is not None:
                    fresh[key] = nc
    need = [k for k, nc in fresh.items() if ca._get(nc, "document_id") not in same_docs]
    if need and translate is None:
        for k in need:
            fresh.pop(k)
    elif need:
        for k, tc in zip(need, translate([fresh[k] for k in need])):
            if tc is not None and (ca._get(tc, "quote_translation") or "").strip():
                fresh[k] = tc
            else:
                fresh.pop(k)
    # the translation (the sentence's language) must support the sentence by itself
    bad: set[tuple] = set()
    chk = [(j, c) for j, c, _, _ in plan if c.kind == "chunk" and (ca._get(c.ref, "id"), c.text) in fresh
           and (ca._get(fresh[(ca._get(c.ref, "id"), c.text)], "quote_translation") or "").strip()]
    if chk:
        tv = ca._unit(embed([stext[j] for j, _ in chk]
                            + [ca._get(fresh[(ca._get(c.ref, "id"), c.text)], "quote_translation") for _, c in chk]))
        for q, (j, c) in enumerate(chk):
            if float(tv[q] @ tv[len(chk) + q]) < thr_same:
                bad.add((j, ca._get(c.ref, "id"), c.text))
    added: list[dict] = []
    attached: list[dict] = []
    made: dict[tuple, int] = {}
    for j, c, sc, mg in plan:
        info = {"sentence_index": j, "support": round(sc, 4), "margin": round(mg, 4)}
        if c.kind == "cit":
            marks.setdefault(j, []).append(c.ref)
            attached.append({"citation_index": c.ref, **info})
            continue
        key = (ca._get(c.ref, "id"), c.text)
        if key not in fresh or (j, *key) in bad:
            continue
        if key not in made:
            cits.append(fresh[key])
            made[key] = len(cits) - 1
        marks.setdefault(j, []).append(made[key])
        added.append({"citation_index": made[key], "chunk_id": key[0], **info})
    return _build(al.sentences, marks, len(cits), al.scores), cits, added, attached


# ------------------------------------------------------------------ 3. renumber
BLANK_LINE = chr(10) * 2
VERBATIM_COVER = 0.8   # an unmarked sentence whose stems are this much inside a neighbour's quote gets that citation


def _block_ids(text: str, sents: Sequence[tuple[int, int]]) -> list[int]:
    """Paragraph / list block of every sentence: blocks are separated by a blank line."""
    return [text.count(BLANK_LINE, 0, a) for a, _ in sents]


def fill_from_block(text: str, citations: Sequence[Any], al: ca.Alignment, skip: set[int] = frozenset()) -> ca.Alignment:
    """An answer that copies a list or a passage from ONE quote: every sentence of the block that the quote contains
    (stems >= VERBATIM_COVER, its numbers among the quote's) carries that quote's marker, also the short items that the
    similarity rule leaves out ("7. Маніяк (вбиває)"). Only unmarked sentences, only citations already used in the same
    block (nearest first), no LLM."""
    marks = {j: list(cs) for j, cs in _marks_of(al).items()}
    blk = _block_ids(text, al.sentences)
    qstems = [ca._stems(" ".join(x for x in (ca._get(c, "quote"), ca._get(c, "quote_translation")) if x)) for c in citations]
    qnums = [ca._nums(" ".join(x for x in (ca._get(c, "quote"), ca._get(c, "quote_translation")) if x)) for c in citations]
    changed = True
    while changed:
        changed = False
        for j, (a, b) in enumerate(al.sentences):
            if marks.get(j) or j in skip:
                continue
            s = text[a:b]
            m = ca._LIST_MARK.match(s)
            s = s[m.end():] if m else s
            st, nums = ca._stems(s), ca._nums(s)
            if not st:
                continue
            near = sorted((k for k in marks if marks[k] and blk[k] == blk[j]), key=lambda k: abs(k - j))
            for ci in dict.fromkeys(c for k in near for c in marks[k]):
                if len(st & qstems[ci]) >= VERBATIM_COVER * len(st) and nums <= qnums[ci]:
                    marks[j] = [ci]
                    changed = True
                    break
    return _build(al.sentences, marks, len(citations), al.scores)


def renumber(al: ca.Alignment, n: int) -> list[int]:
    """new position -> old citation index: by first appearance of the marker in the text; never-marked citations last."""
    order: list[int] = []
    for sp in sorted(al.spans, key=lambda s: s.start):
        for ci in sp.citation_indexes:
            if ci not in order:
                order.append(ci)
    return order + [i for i in range(n) if i not in order]


def apply_order(al: ca.Alignment, order: list[int]) -> ca.Alignment:
    new_of = {old: new for new, old in enumerate(order)}
    spans = [ca.Span(s.start, s.end, sorted(new_of[c] for c in s.citation_indexes), s.sentence_index) for s in al.spans]
    return ca.Alignment(al.sentences, spans, [list(al.citation_sentences[old]) for old in order], al.scores)


def refine(text: str, citations: Sequence[Any], lang: str | None, embed: Callable | None, chunks: Sequence[Any] = (),
           make_citation: Callable[[Any, str], Any] | None = None, *, strict: bool = True,
           exclude: Callable[[str], bool] | None = None, same_docs: set[str] | frozenset = frozenset(),
           translate: Callable[[list[Any]], list[Any]] | None = None) -> Refined:
    """align_full + strict markers + missing citations + renumbering. `added`/`attached`/`dropped` use the indexes of the order
    BEFORE renumbering; `order` maps new -> old (see info()). exclude(sentence) -> True: the sentence is not backed by the rules
    (it names an outside source such as BoardGameGeek): it gets no marker and no citation is added to it. same_docs = ids of
    documents in the answer language; a new passage from any other document is added only with a translation (`translate`)."""
    if embed is None:
        from ..ingest import indexer
        embed = indexer.get_encoder()
    al = ca.align_full(text, citations, lang, embed=embed)
    dropped: list[dict] = []
    skip = {j for j, (a, b) in enumerate(al.sentences) if exclude and exclude(text[a:b])}
    if skip:
        al = _build(al.sentences, {j: cs for j, cs in _marks_of(al).items() if j not in skip}, len(citations), al.scores)
    if strict and al.scores is not None:
        al, dropped = strict_markers(text, citations, al, al.scores)
    cits = list(citations)
    added: list[dict] = []
    attached: list[dict] = []
    if chunks and make_citation is not None:
        try:
            al, cits, added, attached = add_missing(text, cits, al, chunks, embed, make_citation, skip, same_docs, translate)
        except Exception:  # noqa: BLE001  (encoder trouble: keep what we have)
            added, attached = [], []
    al = fill_from_block(text, cits, al, skip)
    order = renumber(al, len(cits))
    return Refined(apply_order(al, order), [cits[i] for i in order], added, attached, dropped, order)


def info(r: Refined) -> dict:
    """Diagnostics for answer_json; citation indexes are the FINAL numbering."""
    new_of = {old: new for new, old in enumerate(r.order)}
    fix = lambda xs: [{**x, "citation_index": new_of[x["citation_index"]]} for x in xs]  # noqa: E731
    return {"citations_added": fix(r.added), "citations_attached": fix(r.attached), "markers_dropped": fix(r.dropped),
            "citation_order": list(r.order)}
