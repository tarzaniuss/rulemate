"""Coverage check of an answer (no LLM): which facts of the excerpts that belong to the question are NOT expressed in the
answer text or its citations. Two sources of "items":
  * the model's hidden `inventory` (short strings in the answer language, see generation.COVERAGE_ADDENDUM);
  * steps of the section chunks chosen as seeds for setup / turn questions (numbered / lettered list entries and
    imperative sentences, in the language of the document).
An item is covered if (a) its numbers and enough of its content words occur in the answer text, or (b) for a step: a
citation quote contains (nearly) the whole step. Matching is on word stems (first STEM letters) and number values, so
it tolerates inflection; across languages only numbers and shared terms (originals in parentheses) match - that is why
steps are mainly judged by the citations. Pure functions, unit-tested."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Sequence

from ragrules.eval.citation_parse import loads_lenient
from ragrules.textnorm import words

from . import general, quote_translation

STEM = 5
MIN_STEP_WORDS = 3            # content words a step needs to be checked at all
MAX_STEP_CHARS = 420          # a step longer than this is cut when shown in the repair instruction
ANSWER_RATIO = 0.6            # share of an item's content stems that must occur in the answer (numbers equal)
ANSWER_RATIO_NO_NUM = 0.8     # ... when the number check cannot be passed
CITE_RATIO = 0.75             # share of a step's content stems a citation quote must contain
SEMANTIC_COVER = 0.70         # cosine of a step with an answer sentence from which the step counts as expressed
MAX_MISSING = 8               # at most this many items go into one repair instruction

_STOP = set("""
the and for with that this from into onto your you are was were will can may must not any all one each per its their his her
they them then than also but has have had been being who whom which what when where while after before during until over
under only same other another more most such these those there here very just about between both either neither out off
і та й або але що це цей ця ці як для від до по на у в з із зі при під над про між щоб чи не ні так ще вже буде бути
його її їх свій своє свої який яка які яке коли якщо поки після перед цього цей кожен кожна кожне всі усі
oraz lub ale się jest są jak dla przy pod nad
""".split())

_BRACKET = re.compile(r"\s*[\[(]\s*(?:doc\s*=|document|doc\b)[^\])]*[\])]|\s*\[[^\]]{0,60}\]\s*$", re.I)


def stems(text: str) -> set[str]:
    return {w[:STEM] for w in words(text or "") if len(w) >= 3 and not w.isdigit() and w not in _STOP}


def nums(text: str) -> set[str]:
    return quote_translation.numbers(text or "", True)


@dataclass
class Item:
    text: str                         # what to look for (answer language for inventory, document language for steps)
    kind: str                         # "inventory" | "step"
    source: str = ""                  # the excerpt text (steps) shown in the repair instruction
    doc: str | None = None
    page: int | None = None


@dataclass
class CoverageReport:
    items: list[Item] = field(default_factory=list)
    missing: list[Item] = field(default_factory=list)

    def to_dict(self, repaired: bool = False, **extra) -> dict:
        return {"inventory_n": sum(1 for i in self.items if i.kind == "inventory"),
                "steps_n": sum(1 for i in self.items if i.kind == "step"),
                "missing_n": len(self.missing), "repaired": repaired, **extra}


def parse_inventory(raw: str | None) -> list[str]:
    """The hidden `inventory` of the model's JSON: strings (or objects with item/text/fact). Tolerant: anything else -> []."""
    try:
        v = (loads_lenient(raw) or {}).get("inventory")
    except Exception:  # noqa: BLE001
        return []
    out: list[str] = []
    for x in v if isinstance(v, list) else []:
        if isinstance(x, dict):
            x = x.get("item") or x.get("text") or x.get("fact") or ""
        x = " ".join(str(x or "").split())
        if x:
            out.append(x)
    return out[:40]


def clean_item(s: str) -> str:
    """Inventory string without its trailing [doc, page] label."""
    return " ".join(_BRACKET.sub("", s).split())


# ---------------------------------------------------------------- steps of the seed chunks
_VERBS = (general._STEP_VERBS + r"|play|buy|discard|move|roll|gain|score|resolve|activate|pass|trade|build|pay|collect|"
          r"receive|perform|reveal|add|remove|use|start|begin|follow|continue|decide|determine|count|turn|swap|exchange|"
          r"look|keep|leave|stack|sort|separate|assign|pick|name|announce|refill|replenish")
_LEAD = r"(?:(?:randomly|then|next|also|finally|now|first|second|third|fourth|afterwards|simultaneously|secretly)[,\s]+)?"
_STEP_RE = re.compile(r"^(?:[A-Z]\d?|\d{1,2})?[.):]?\s*" + _LEAD + r"(?:" + _VERBS + r")\b", re.I)
_MARK_LINE = re.compile(r"(?m)^[ \t]*(?:[A-Z]\d?|\d{1,2})[.)][ \t]+(?=\S)")


def steps_of(text: str) -> list[str]:
    """Steps of one chunk: entries of a numbered / lettered list (the entry with its follow-up sentences) when the text
    has >= 2 of them, else every sentence that opens like an instruction. Text of PDFs: whitespace collapsed."""
    text = text or ""
    marks = list(_MARK_LINE.finditer(text))
    out: list[str] = []
    if len(marks) >= 2:
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            out.append(" ".join(text[m.start():end].split()))
    else:
        for part in general._SENT_SPLIT.split(text):
            part = " ".join((part or "").split())
            if part and _STEP_RE.match(part):
                out.append(part)
    return [s for s in out if len(stems(s)) >= MIN_STEP_WORDS]


def step_items(chunks: Sequence[Any], step_chunk_ids: Sequence[str]) -> list[Item]:
    want = set(step_chunk_ids or ())
    out: list[Item] = []
    seen: set[str] = set()
    for c in chunks:
        cid = c.get("id") if isinstance(c, dict) else getattr(c, "id", None)
        if cid not in want:
            continue
        pages = (c.get("pages") if isinstance(c, dict) else getattr(c, "pages", None)) or [None]
        doc = c.get("document_id") if isinstance(c, dict) else getattr(c, "document_id", None)
        for s in steps_of(c.get("text") if isinstance(c, dict) else getattr(c, "text", "")):
            key = " ".join(words(s))
            if key not in seen:
                seen.add(key)
                out.append(Item(s, "step", s, doc, pages[0]))
    return out


# ---------------------------------------------------------------- covered?
def _share(item_stems: set[str], hay: set[str]) -> float:
    return len(item_stems & hay) / len(item_stems) if item_stems else 1.0


def in_answer(item: str, answer: str, ans_stems: set[str] | None = None, ans_nums: set[str] | None = None) -> bool:
    """Numbers and content stems of `item` occur in the answer text (same language)."""
    it, inn = stems(item), nums(item)
    if not it and not inn:
        return True
    ans_stems = stems(answer) if ans_stems is None else ans_stems
    ans_nums = nums(answer) if ans_nums is None else ans_nums
    r = _share(it, ans_stems)
    nums_ok = inn <= ans_nums
    return (r >= ANSWER_RATIO and nums_ok) or r >= ANSWER_RATIO_NO_NUM


def in_citations(step: str, quotes: Sequence[str]) -> bool:
    st = stems(step)
    return bool(st) and any(_share(st, stems(q)) >= CITE_RATIO for q in quotes)


def semantic_scores(step_list: Sequence[Item], answer: str, embed=None) -> list[float]:
    """Per step: best cosine similarity with a sentence / list entry of the answer (multilingual encoder, so it works
    when the step is in the document language and the answer in another)."""
    import numpy as np
    from . import cite_align
    segs = [answer[a:b] for a, b in cite_align.split_sentences(answer or "")]
    segs = [x for x in segs if len(stems(x)) >= 2]
    if not step_list or not segs:
        return [0.0] * len(step_list)
    if embed is None:
        from ..ingest import indexer
        embed = indexer.get_encoder()
    v = np.asarray(embed([s.text for s in step_list] + segs), dtype=np.float32)
    v = v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    sim = v[:len(step_list)] @ v[len(step_list):].T
    return [float(x) for x in sim.max(axis=1)]


def check(inventory: Sequence[str], step_list: Sequence[Item], answer: str, quotes: Sequence[str],
          translations: Sequence[str] = (), embed=None, semantic: bool = True) -> CoverageReport:
    """Items = cleaned inventory strings + steps. `quotes` are the verbatim citation quotes (document language),
    `translations` their translations (answer language). Missing = not in the answer text and not cited."""
    ans_text = " ".join([answer or "", *translations])
    a_stems, a_nums = stems(answer + " " + " ".join(translations)), nums(ans_text)
    rep = CoverageReport()
    for raw in inventory:
        t = clean_item(raw)
        if not stems(t) and not nums(t):
            continue
        it = Item(t, "inventory")
        rep.items.append(it)
        if not in_answer(t, answer, stems(answer), nums(answer)):
            rep.missing.append(it)
    todo = []
    for s in step_list:
        rep.items.append(s)
        if not (in_citations(s.text, quotes) or in_answer(s.text, answer, a_stems, a_nums)):
            todo.append(s)
    if todo and semantic:
        try:
            sc = semantic_scores(todo, answer, embed)
        except Exception:  # noqa: BLE001  (encoder unavailable: lexical check only)
            sc = [0.0] * len(todo)
        todo = [s for s, x in zip(todo, sc) if x < SEMANTIC_COVER]
    rep.missing += todo
    # the same fact can be both an inventory item and an excerpt step: keep the item that has the source text
    rep.missing = _dedupe(rep.missing)
    return rep


def _dedupe(missing: list[Item]) -> list[Item]:
    out: list[Item] = []
    for it in missing:
        st = stems(it.text)
        dup = next((o for o in out if st and stems(o.text) and
                    _share(st, stems(o.text)) >= 0.8 and _share(stems(o.text), st) >= 0.8), None)
        if dup is None:
            out.append(it)
    return out


def repair_instruction(missing: Sequence[Item], lang_name: str, narrow: bool = False) -> str:
    """User message of the ONE repair call (no removal of existing content; JSON of the same shape)."""
    lines = []
    for i, it in enumerate(missing[:MAX_MISSING], 1):
        if it.kind == "step":
            src = it.source if len(it.source) <= MAX_STEP_CHARS else it.source[:MAX_STEP_CHARS].rsplit(" ", 1)[0] + " ..."
            where = f" [{it.doc}, page {it.page}]" if it.doc else ""
            lines.append(f"{i}. EXCERPT STEP{where}: {src}")
        else:
            lines.append(f"{i}. {it.text}")
    tail = (" The question is narrow: weave each added fact into the answer in natural wording (framing words are fine), "
            "keep the answer compact and add nothing else." if narrow else "")
    return ("Your answer left out the following facts that the excerpts state about the question:\n" + "\n".join(lines) +
            "\n\nReturn the COMPLETE answer as ONE JSON object of the same shape as before (the \"inventory\" field first, "
            f"if you used it): keep everything that is already in your answer and in its citations, in the same order, "
            f"and add EACH fact above at the position that matches the order of the document, in the {lang_name} answer. "
            "In a numbered list put the added step between the steps it follows and precedes in the document and number "
            "the list 1, 2, 3 ... without gaps; do not add an introduction, do not repeat the list. Every added fact needs "
            "its own verbatim citation from the excerpts (rule 3); write no document ids or page numbers in the answer. "
            "Add nothing that the excerpts do not state; do not shorten or remove anything. "
            "Reply with ONLY the JSON object." + tail)


# ---------------------------------------------------------------- non-destructive append of what is still missing
APPEND_MAX = 3                # at most this many items are appended to one answer
APPEND_COSINE = 0.70          # an inventory item must be this close to an excerpt sentence to get that sentence as its citation
EXPRESSED_COSINE = 0.75       # an item this close to a sentence of the answer counts as already stated (no padding)
APPEND_MAX_QUOTE = 400        # longest excerpt sentence used as a citation


def _clean_sentence(text: str) -> str:
    return " ".join(_MARK_LINE.sub("", text or "").split())


def _as_sentence(text: str) -> str:
    t = " ".join((text or "").split())
    t = t[:1].upper() + t[1:]
    return t if t[-1:] in ".!?" else t + "."


def append_plan(missing: Sequence[Item], chunks: Sequence[Any], answer: str, same_lang: bool, embed=None,
                limit: int = APPEND_MAX) -> list[dict]:
    """Which still-missing items can be appended to the answer as a short extra sentence with a citation. Returns
    [{text, doc, page, quote, kind}] (<= limit). An inventory item (answer language) gets the excerpt sentence with the
    best bge-m3 cosine (>= APPEND_COSINE, its significant numbers inside the sentence) as the citation; a step (document
    language) is appended as it stands, only when the documents are in the answer language (`same_lang`) and its own text
    is the citation. Items the answer already states (stems or cosine >= EXPRESSED_COSINE) are skipped."""
    import numpy as np
    from . import cite_align, cite_refine
    todo = [it for it in missing if it.kind == "inventory" or same_lang]
    if not todo:
        return []
    a_stems, a_nums = stems(answer), nums(answer)
    todo = [it for it in todo if not in_answer(it.text, answer, a_stems, a_nums)]
    if not todo:
        return []
    segs = [answer[a:b] for a, b in cite_align.split_sentences(answer or "")]
    segs = [x for x in segs if len(stems(x)) >= 2]
    cands = []                                  # (doc, page, chunk id, sentence) of the excerpts
    for c in chunks:
        g = (lambda k: c.get(k) if isinstance(c, dict) else getattr(c, k, None))
        txt = g("text") or ""
        pages = g("pages") or [1]
        for a, b, whole in cite_refine.excerpt_sentences(txt):       # whole sentences only (a PDF wraps lines mid-sentence)
            if not whole:
                continue
            sent = _clean_sentence(txt[a:b])
            if len(words(sent)) >= 4 and len(sent) <= APPEND_MAX_QUOTE:
                cands.append((g("document_id"), pages[0], sent))
    inv = [it for it in todo if it.kind == "inventory"]
    texts = [it.text for it in todo] + segs + [c[2] for c in cands if inv]
    if embed is None:
        from ..ingest import indexer
        embed = indexer.get_encoder()
    v = np.asarray(embed(texts), dtype=np.float32)
    v = v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    n, m = len(todo), len(segs)
    ev, sv = v[:n], v[n:n + m]
    cv = v[n + m:]
    out: list[dict] = []
    for i, it in enumerate(todo):
        if m and float((ev[i] @ sv.T).max()) >= EXPRESSED_COSINE:
            continue
        if it.kind == "step":
            quote = _clean_sentence(it.text)
            if len(words(quote)) < 4:
                continue
            out.append({"text": _as_sentence(quote), "doc": it.doc, "page": it.page or 1, "quote": quote, "kind": "step"})
        else:
            if not len(cv):
                continue
            sims = cv @ ev[i]
            need = nums(it.text)
            order = [int(j) for j in np.argsort(-sims) if float(sims[j]) >= APPEND_COSINE]
            j = next((j for j in order if need <= nums(cands[j][2])), None)
            if j is None:
                continue
            doc, page, sent = cands[j]
            out.append({"text": _as_sentence(it.text), "doc": doc, "page": page, "quote": sent, "kind": "inventory"})
        if len(out) >= limit:
            break
    return out
