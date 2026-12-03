"""No-LLM clean-up of answer text: (1) internal source markers that leak into prose, (2) near-duplicate sentences.

(1) strip_internal_refs removes bracketed tokens by SHAPE, never by an answer-specific word list:
    * a doc/page label written by the context format or the inventory instruction: `[doc=x page=3]`, `(document x, page 3)`;
    * an id-like token (lowercase slug with - or _, or a plain word) followed by page numbers: `[wingspan, 4, 6]`, `[ark-nova, 3]`;
    * a bare slug with a hyphen/underscore: `[ark-nova]`;
    * the source labels the prompt templates give to background material (SOURCE_LABELS, copied from the labels in
      qa/hrag.py and generation.HRAG_* : "BoardGameGeek data", "Game notes", "Note on the next excerpt").
  Real citation markers `[1]`, `[2, 3]` and ordinary bracketed prose (`[A]`, `[sic]`) are kept.
(2) dedup_sentences drops a later sentence whose content (stems and numbers) is already contained in an earlier one."""
from __future__ import annotations

import re

from . import cite_align, coverage as cov

SOURCE_LABELS = ("boardgamegeek data", "boardgamegeek", "game notes", "note on the next excerpt", "editor's notes")

_PAGE = r"(?:p(?:age|\.)?|стор(?:інка|\.)?|с\.)?\s*\d{1,3}(?:\s*[-–]\s*\d{1,3})?"
_SLUG_PAGES = re.compile(r"^[a-z][\w-]*(?:\s*[,;:]\s*|\s+)" + _PAGE + r"(?:\s*[,;]\s*" + _PAGE + r")*$", re.I)
_SLUG_ONLY = re.compile(r"^[a-z][a-z0-9]*(?:[-_][a-z0-9]+)+$", re.I)
_DOC_LABEL = re.compile(r"^(?:doc\s*=|(?:document|doc|документ)\b.*?(?:page|p\.|стор|с\.))", re.I | re.S)
_ANY = re.compile(r"[ \t]*([\[\(])([^\[\]()\n]{1,90})([\]\)])")


def _is_internal(open_: str, body: str) -> bool:
    b = " ".join(body.split())
    if _DOC_LABEL.match(b):
        return True
    if open_ != "[":                                   # round brackets: only the explicit doc/page label
        return False
    low = b.lower().rstrip(".:")
    if any(low == s or low.startswith(s + " ") for s in SOURCE_LABELS):
        return True
    return bool(_SLUG_PAGES.match(b) or _SLUG_ONLY.match(b))


def strip_internal_refs(text: str) -> str:
    """Remove internal document-id / page / source-label markers; fix the spacing they leave behind."""
    s = text or ""

    def repl(m: re.Match) -> str:
        if not _is_internal(m.group(1), m.group(2)) or m.group(1) + m.group(3) not in ("[]", "()"):
            return m.group(0)
        before, after = m.string[:m.start()], m.string[m.end():m.end() + 1]
        if not before.strip(" \t") or before.endswith("\n") or not after or after.isspace() or after in ".,;:!?)]":
            return ""
        return " "

    return _ANY.sub(repl, s).strip()


# ---------------------------------------------------------------- near-duplicate sentences
DUP_CONTAIN = 0.85         # share of the later sentence's content stems found in an earlier sentence
DUP_COSINE = 0.85          # bge-m3 cosine of two sentences from which they count as one statement (chosen from the
                           # sentence pairs of runs/2026-11-02_hrag + demo_final_v12b/v14b: true paraphrase repeats 0.854 and
                           # 0.925; the highest non-duplicates, parallel list entries and same-topic sentences, 0.845)
                           # CLAUSE level (a later sentence restating one clause of a long earlier sentence): the same threshold;
                           # on the same sentence pairs the clause cosines of non-duplicates stay <= 0.833, true repeats are 0.865
                           # and 0.925 (scripts/cite_add_calibrate.py --dedup)
MIN_STEMS = 4              # shorter sentences are never judged duplicates
CLAUSE_MIN_STEMS = 3       # a clause is compared only when it carries this many content stems
_CLAUSE_SPLIT = re.compile(r"[,;:—–]\s+")
_MARKER = re.compile(r"\[\d{1,3}(?:\s*,\s*\d{1,3})*\]")
_TAIL = re.compile(r"(?:\s*\[\d{1,3}(?:\s*,\s*\d{1,3})*\])+")
_LISTLINE = re.compile(r"^\s*(?:\d{1,2}[.)]|[-–—•*·▪])\s+")


def _body(sentence: str) -> str:
    return _MARKER.sub("", sentence)


def is_duplicate(later: str, earlier: str, threshold: float = DUP_CONTAIN) -> bool:
    """`later` adds nothing to `earlier`: same numbers, and its content stems are (almost) all in `earlier`."""
    ls, es = cov.stems(_body(later)), cov.stems(_body(earlier))
    if len(ls) < MIN_STEMS or not es:
        return False
    return cov.nums(_body(later)) <= cov.nums(_body(earlier)) and len(ls & es) / len(ls) >= threshold


def _same(later: str, earlier: str, threshold: float, vec, i: int, j: int, cosine: float) -> bool:
    if is_duplicate(later, earlier, threshold):
        return True
    if vec is None or len(cov.stems(_body(later))) < MIN_STEMS or not cov.stems(_body(earlier)):
        return False
    return cov.nums(_body(later)) <= cov.nums(_body(earlier)) and float(vec[i] @ vec[j]) >= cosine


def _vectors(sentences: list[str], embed):
    if embed is None:
        return None
    try:
        import numpy as np
        v = np.asarray(embed([_body(x) for x in sentences]), dtype=np.float32)
        return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    except Exception:  # noqa: BLE001  (encoder unavailable: lexical check only)
        return None


def _clauses(sentence: str) -> list[str]:
    """Clauses of a multi-clause sentence (split at , ; : dashes), those with enough content; [] for a one-clause sentence."""
    parts = [p.strip() for p in _CLAUSE_SPLIT.split(_body(sentence))]
    if len(parts) < 2:
        return []
    return [p for p in parts if len(cov.stems(p)) >= CLAUSE_MIN_STEMS]


def dedup_sentences(text: str, threshold: float = DUP_CONTAIN, log: list | None = None, embed=None,
                    cosine: float = DUP_COSINE, start: int = 0) -> str:
    """Drop later prose sentences that repeat an earlier one. List entries are never dropped (they may differ only in
    a detail the stems do not see). If the dropped sentence has citation markers the first lacks, they are moved to the
    first. Removed sentences are appended to `log`. Sentences that begin before offset `start` are never dropped
    (used for the paragraph appended by the coverage step)."""
    if not text:
        return text or ""
    spans = cite_align.split_sentences(text)
    if sum(len(cov.stems(_body(text[a:b]))) >= MIN_STEMS for a, b in spans) < 2:
        return text
    vec = _vectors([text[a:b] for a, b in spans], embed)
    cl_text: list[tuple[int, str]] = [(i, c) for i, (a, b) in enumerate(spans) for c in _clauses(text[a:b])]
    cl_vec = _vectors([c for _, c in cl_text], embed) if (vec is not None and cl_text) else None

    def clause_repeat(si: int, ki: int) -> bool:
        """The sentence restates one clause of the earlier sentence ki (cosine) and adds no number."""
        if cl_vec is None or len(cov.stems(_body(text[spans[si][0]:spans[si][1]]))) < MIN_STEMS:
            return False
        need = cov.nums(_body(text[spans[si][0]:spans[si][1]]))
        return any(float(vec[si] @ cl_vec[q]) >= cosine and need <= cov.nums(c)
                   for q, (i, c) in enumerate(cl_text) if i == ki)

    kept: list[tuple[int, int]] = []
    kept_i: list[int] = []
    drop: list[tuple[int, int]] = []
    add_marks: dict[int, list[str]] = {}
    for si, (a, b) in enumerate(spans):
        sent = text[a:b]
        line_start = text.rfind("\n", 0, a) + 1
        in_list = bool(_LISTLINE.match(text[line_start:]))
        dup_of = None
        if not in_list and a >= start:
            dup_of = next((k for k, (ka, kb) in enumerate(kept)
                           if _same(sent, text[ka:kb], threshold, vec, si, kept_i[k], cosine) or clause_repeat(si, kept_i[k])), None)
        if dup_of is None:
            kept.append((a, b))
            kept_i.append(si)
            continue
        ka, kb = kept[dup_of]
        first = text[ka:kb] + (_TAIL.match(text, kb).group(0) if _TAIL.match(text, kb) else "")
        new = [mk for mk in _MARKER.findall(sent) if mk not in first]
        if new:
            add_marks.setdefault(dup_of, []).extend(new)
        drop.append((a, b))
        if log is not None:
            log.append(sent)
    if not drop:
        return text
    out, pos = [], 0
    for a, b in sorted(drop):
        out.append(text[pos:a])
        pos = b
        while pos < len(text) and text[pos] in " \t":
            pos += 1
    out.append(text[pos:])
    res = "".join(out)
    for k, marks in add_marks.items():
        anchor = text[kept[k][0]:kept[k][1]]
        if anchor in res:
            res = res.replace(anchor, anchor + " " + " ".join(dict.fromkeys(marks)), 1)
    res = re.sub(r"[ \t]+\n", "\n", res)
    res = re.sub(r"\n{3,}", "\n\n", res)
    return res.strip()
