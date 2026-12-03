"""Sentence-level support check for cached content cards (overview sections, checklist items). No LLM except ONE
optional rewrite call per card.

Every RULE-STATING sentence of a section/item (see is_framing: connective sentences without numbers, game terms or overlap with the citations are not judged) must follow from the citations attached to it (quote_translation, else the verbatim
quote; bge-m3 cosine, the same score and threshold as the chat's weak_support: qa/cite_align.support_scores). A sentence
below the threshold goes through a general repair, in this order:
  (a) retrieve the best passage for the sentence in the game's documents (bge-m3 + reranker, the chat's retrieval),
      pick the best 1-2 sentence window of it and attach it as an extra citation if its own support passes;
  (b) otherwise ONE model call per card rewrites the still-unsupported sections using only their cited passages;
  (c) sentences that are still unsupported are dropped (a section/item without sentences is removed).
The card gets a `support` summary (counts). Sections without a verified quote are not judged ("unchecked").

check_card(kind, content, ctx) -> (content, ContentSupport). `ctx` carries db, router, game_id, scope, lang, model and the
injectable embed / rerank / qdrant.  language_truncation(kind, content, lang) -> (verdict, signals) for the quality gate."""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from pydantic import BaseModel, Field

from .. import schemas_api as S
from ..qa import cite_align as ca
from ..qa import langcheck, retrieval, truncation
from . import common

log = logging.getLogger(__name__)

THRESHOLD = ca.SUPPORT_THRESHOLD     # sentence is supported if cosine(sentence, citation) >= this
RETRIEVE_CHUNKS = 3                  # reranked passages examined per unsupported sentence
RETRIEVE_BUDGET = 1200
REWRITE_COMPLETION = 2200
FRAMING_MAX_OVERLAP = 2              # >= this many content stems shared with the citations = it talks about the cited rule: judge it
ENABLED = True                       # tests of other features may switch the stage off


@dataclass
class Ctx:
    db: Any = None
    router: Any = None
    game_id: int = 0
    scope: Sequence[str] = ()
    lang: str = "uk"
    model: str | None = None
    max_wait_s: float | None = None
    embed: Callable | None = None
    rerank: Callable | None = None
    qdrant: Any = None
    threshold: float = THRESHOLD
    role: str = "content"

    def encoder(self) -> Callable:
        if self.embed is None:
            from ..ingest import indexer
            self.embed = indexer.get_encoder()
        return self.embed


# ------------------------------------------------------------------ scoring (no LLM)
def citation_dicts(quote: str | None, quote_translation: str | None, extra: Sequence[Any] = ()) -> list[dict]:
    out = []
    if quote and quote.strip():
        out.append({"quote": quote, "quote_translation": quote_translation})
    for e in extra:
        out.append({"quote": e.quote, "quote_translation": e.quote_translation})
    return out


def sentence_scores(text: str, cits: Sequence[dict], embed: Callable, threshold: float = THRESHOLD
                    ) -> list[tuple[str, float | None]]:
    """[(sentence, support or None)]; None = not judged (too short, or no citation text to compare with)."""
    spans = ca.split_sentences(text or "")
    sents = [text[a:b] for a, b in spans]
    if not sents:
        return []
    al = ca.Alignment(spans, [], [list(range(len(sents))) for _ in cits])
    sc = ca.support_scores(text, al, list(cits), embed, threshold)["scores"] if cits else {}
    cstems: set[str] = set()
    for c in cits:
        cstems |= ca._stems((c.get("quote_translation") or "") + " " + (c.get("quote") or ""))
    out: list[tuple[str, float | None]] = []
    for j, s in enumerate(sents):
        v = sc.get(j) if ca._n_content(s) >= ca.MIN_CONTENT_WORDS else None
        if v is not None and v < threshold and is_framing(s, cstems):
            v = None                     # framing / transition: not judged, never dropped
        out.append((s, v))
    return out


_TERM_TOKEN = re.compile(r"(?<=[^\W\d_]\s)[A-ZА-ЯІЇЄҐ][^\W\d_]*|[\"«“*][^\"»”*]{2,}[\"»”*]")


def is_framing(sentence: str, cit_stems: set[str]) -> bool:
    """Generic test (no word lists): a sentence is connective/framing text, not a rule statement, when it contains no
    number, no game term (a capitalised word inside the sentence, a quoted or bold phrase) and shares fewer than
    FRAMING_MAX_OVERLAP content stems with the citations of its section. Such a sentence is not judged for support."""
    if any(ch.isdigit() for ch in sentence) or _TERM_TOKEN.search(sentence):
        return False
    return len(ca._stems(sentence) & cit_stems) < FRAMING_MAX_OVERLAP


def best_window(sentence: str, passage: str, embed: Callable) -> tuple[str, float] | None:
    """The 1-2 sentence window of `passage` (verbatim slice) closest to `sentence` in bge-m3 space."""
    spans = ca.split_sentences(passage)
    if not spans:
        return None
    wins = [(a, b) for a, b in spans] + [(spans[i][0], spans[i + 1][1]) for i in range(len(spans) - 1)]
    texts = [passage[a:b] for a, b in wins]
    v = ca._unit(embed([sentence] + texts))
    sims = v[1:] @ v[0]
    i = int(sims.argmax())
    return texts[i], float(sims[i])


def find_passage(ctx: Ctx, sentence: str) -> tuple[str, int, str, float] | None:
    """(document_id, page, verbatim quote, support) of the best passage for the sentence, or None if none passes."""
    try:
        res = retrieval.retrieve(ctx.db, ctx.game_id, [], sentence, embed=ctx.embed, rerank=ctx.rerank,
                                 qdrant=ctx.qdrant, budget_tokens=RETRIEVE_BUDGET, scope=list(ctx.scope))
    except Exception as e:  # noqa: BLE001 - a retrieval problem must not lose the card
        log.warning("support retrieval failed: %s", e)
        return None
    best = None
    for c in (res.candidates or res.chunks)[:RETRIEVE_CHUNKS]:
        w = best_window(sentence, c.text, ctx.encoder())
        if w and (best is None or w[1] > best[3]):
            best = (c.document_id, min(c.pages or [1]), w[0], w[1])
    return best if best and best[3] >= ctx.threshold else None


# ------------------------------------------------------------------ the rewrite call (b)
class _RwSection(BaseModel):
    index: int
    text: str


class _RwOut(BaseModel):
    sections: list[_RwSection] = Field(min_length=1)


REWRITE_SYSTEM = (
    "You fix sections of a board game rules summary. Each section has a draft text and the rule passage (the citation) "
    "it is based on. Rewrite every draft so that EVERY sentence follows from its passage.\n"
    "Reply with ONE JSON object and nothing else: "
    '{{"sections": [{{"index": integer, "text": string}}]}} (plain UTF-8 characters, no \\uXXXX escapes).\n'
    "Rules:\n"
    "1. Write in {lang}, in plain everyday words and short sentences, as an experienced player explaining to a newcomer. "
    "Retell the meaning in your own words; do not copy the rulebook wording. Keep game terms as in the draft.\n"
    "2. You may add one short clarification (what it means in practice, why) only if a reader who sees ONLY the passage "
    "would agree that it says the same thing or an obvious consequence of it.\n"
    "3. Never add a rule, number, name, exception or condition that the passage does not state. Keep the facts of the "
    "draft that the passage supports; leave out everything it does not support.\n"
    "4. Keep the same index for every section. No markdown, no lists. Keep a checklist step as an imperative action."
)


def rewrite_sections(ctx: Ctx, units: list["Unit"]) -> dict[int, str]:
    """ONE model call: {unit position -> new text} for the units that still have unsupported sentences."""
    if not units or ctx.router is None:
        return {}
    from ragrules.llm.router import estimate_tokens
    from .. import budget as caps
    cap = caps.model_cap(ctx.router, ctx.model, ctx.role)
    system = REWRITE_SYSTEM.format(lang=_lang_name(ctx.lang))
    use = list(units)
    while use:
        body = "\n\n".join(
            f"[{i}] heading: {u.heading or '-'}\ndraft: {u.text}\npassage: {u.cits[0]['quote']}"
            + (f"\npassage translation: {u.cits[0]['quote_translation']}" if u.cits[0].get("quote_translation") else "")
            for i, u in enumerate(use))
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": body + "\n\nRewrite the sections."}]
        if estimate_tokens(msgs) + REWRITE_COMPLETION + common.REQUEST_SAFETY <= cap:
            break
        use.pop()
    if not use:
        return {}
    try:
        g = common.generate_json(ctx.router, ctx.role, msgs, _RwOut, "app_content_rewrite", REWRITE_COMPLETION,
                                 model=ctx.model, max_wait_s=ctx.max_wait_s, cap=cap)
    except Exception as e:  # noqa: BLE001 - no rewrite: the sentences fall through to "drop"
        log.warning("support rewrite failed: %s", e)
        return {}
    out = {}
    for s in g.obj.sections:
        if 0 <= s.index < len(use) and s.text.strip():
            out[use[s.index].pos] = s.text.strip()
    return out


def _lang_name(lang: str) -> str:
    from ..qa import generation
    return generation.lang_name(lang)


# ------------------------------------------------------------------ units
@dataclass
class Unit:
    pos: int                         # index in the card's list
    text: str
    heading: str | None
    cits: list[dict]
    sentences: list[tuple[str, float | None]] = field(default_factory=list)
    extra: list[S.ExtraQuote] = field(default_factory=list)


def _units(kind: str, content) -> list[Unit]:
    items = content.paragraphs if kind == "overview" else content.items
    return [Unit(i, it.text, getattr(it, "heading", None),
                 citation_dicts(it.quote, it.quote_translation, it.extra_quotes), [], [])
            for i, it in enumerate(items)]


def _join(parts: list[str]) -> str:
    return " ".join(p.strip() for p in parts if p.strip())


def check_card(kind: str, content, ctx: Ctx):
    """Check/repair an overview or checklist content model. Returns (content, ContentSupport); content.support is set."""
    if kind not in ("overview", "checklist"):
        return content, None
    embed = ctx.encoder()
    thr = ctx.threshold
    units = _units(kind, content)
    stat = dict(sentences=0, unchecked=0, unsupported_before=0, repaired_retrieval=0, repaired_rewrite=0, dropped=0,
                rewrite_calls=0)
    for u in units:
        u.sentences = sentence_scores(u.text, u.cits, embed, thr) if u.cits else [(u.text, None)]
        stat["sentences"] += len(u.sentences)
        stat["unchecked"] += sum(1 for _, s in u.sentences if s is None)
    stat["unsupported_before"] = sum(1 for u in units for _, s in u.sentences if s is not None and s < thr)

    def bad_count(us):
        return sum(1 for u in us for _, sc in u.sentences if sc is not None and sc < thr)

    # (a) retrieval: an extra citation for a sentence the section's own citations do not cover
    for u in units:
        if not u.cits:
            continue
        for sent, sc in list(u.sentences):
            if sc is None or sc >= thr:
                continue
            hit = find_passage(ctx, sent)
            if hit is None:
                continue
            doc, page, quote, _ = hit
            u.extra.append(S.ExtraQuote(document_id=doc, page=page, quote=quote))
            u.cits.append({"quote": quote, "quote_translation": None})
    for u in units:
        if u.extra:      # re-judge with the enlarged citation set (a sentence counts as repaired if it now passes)
            u.sentences = sentence_scores(u.text, u.cits, embed, thr)
    after_a = bad_count(units)
    stat["repaired_retrieval"] = stat["unsupported_before"] - after_a
    still = [u for u in units if bad_count([u])]

    # (b) ONE model call for the sections that are still unsupported
    if still:
        stat["rewrite_calls"] = 1
        new = rewrite_sections(ctx, still)
        for u in still:
            if u.pos in new:
                u.text = new[u.pos]
                u.sentences = sentence_scores(u.text, u.cits, embed, thr)

    # (c) drop what is still unsupported
    keep_pos: list[int] = []
    for u in units:
        bad = [s for s, sc in u.sentences if sc is not None and sc < thr]
        if bad:
            u.text = _join([s for s, sc in u.sentences if sc is None or sc >= thr])
            stat["dropped"] += len(bad)
        if u.text.strip():
            keep_pos.append(u.pos)
    stat["dropped"] = min(stat["dropped"], after_a)
    stat["repaired_rewrite"] = after_a - stat["dropped"]
    summary = S.ContentSupport(
        threshold=thr, sentences=stat["sentences"], unchecked=stat["unchecked"],
        unsupported_before=stat["unsupported_before"], repaired_retrieval=stat["repaired_retrieval"],
        repaired_rewrite=stat["repaired_rewrite"], dropped=stat["dropped"],
        unsupported_share_before=round(stat["unsupported_before"] / stat["sentences"], 4) if stat["sentences"] else 0.0,
        dropped_share=round(stat["dropped"] / stat["sentences"], 4) if stat["sentences"] else 0.0,
        rewrite_calls=stat["rewrite_calls"])

    items = content.paragraphs if kind == "overview" else content.items
    new_items = []
    for u in units:
        if u.pos not in keep_pos:
            continue
        it = items[u.pos]
        it.text = u.text
        if u.extra:
            it.extra_quotes = list(it.extra_quotes) + u.extra
            if kind == "overview":
                have = {(s.document_id, s.page) for s in it.sources}
                it.sources = list(it.sources) + [S.SourceRef(document_id=e.document_id, page=e.page)
                                                 for e in u.extra if (e.document_id, e.page) not in have]
        new_items.append(it)
    if kind == "overview":
        content.paragraphs = new_items
    else:
        content.items = new_items
    content.support = summary
    return content, summary


# ------------------------------------------------------------------ quiz: does the answer follow from its quote?
ANSWER_THRESHOLD = ca.SUPPORT_THRESHOLD   # cosine(question + correct option, quote) must reach this. From reports/system/
#   quiz_robustness.md (366 stored questions): correct claims p5 = 0.587, p10 = 0.620, so 0.60 removes the weakest ~7%
AMBIGUITY_MARGIN = 0.05                   # a wrong option that matches the quote better than the correct one by more than
#   this makes the question ambiguous or wrong (same data: only 1.4% of stored questions have such a distractor)


def check_quiz(questions: Sequence[Any], embed: Callable, threshold: float = ANSWER_THRESHOLD,
               margin: float = AMBIGUITY_MARGIN) -> tuple[list[Any], S.ContentSupport, list[dict]]:
    """Per-question support check, no LLM. Claims are judged against the question's own quote (quote_translation, else the
    verbatim quote; bge-m3 cosine, as in the chat and in the cards):
      - the answer claim "question + correct option" must reach `threshold`, otherwise the question is dropped;
      - no wrong option may match the quote better than the correct one by more than `margin` (else dropped: ambiguous);
      - every explanation sentence that is judged (see sentence_scores) must reach `threshold`; failing sentences are
        removed (no explanation is better than an unsupported one; the question stays).
    Returns (kept questions, summary, per-question report [{question, answer, best_wrong, explanation, verdict}])."""
    kept: list[Any] = []
    report: list[dict] = []
    stat = dict(sentences=0, unchecked=0, bad=0, dropped=0)
    for q in questions:
        cit = (q.quote_translation or "").strip() or (q.quote or "").strip()
        claims = [f"{q.question} {o}" for o in q.options]
        v = ca._unit(embed([cit] + claims))
        sims = [float(x) for x in v[1:] @ v[0]]
        ans = sims[q.correct_index]
        wrong = [x for i, x in enumerate(sims) if i != q.correct_index]
        best_wrong = max(wrong) if wrong else 0.0
        stat["sentences"] += 1
        verdict = "ok"
        if ans < threshold - 1e-9:
            verdict = "answer_unsupported"
        elif best_wrong > ans + margin + 1e-9:
            verdict = "ambiguous"
        rep = dict(question=q.question, answer=round(ans, 4), best_wrong=round(best_wrong, 4), verdict=verdict,
                   explanation=None)
        if verdict != "ok":
            stat["bad"] += 1
            stat["dropped"] += 1
            report.append(rep)
            continue
        if q.explanation and q.explanation.strip():
            sents = sentence_scores(q.explanation, citation_dicts(q.quote, q.quote_translation), embed, threshold)
            stat["sentences"] += len(sents)
            stat["unchecked"] += sum(1 for _, s in sents if s is None)
            bad = [s for s, sc in sents if sc is not None and sc < threshold - 1e-9]
            if bad:
                stat["bad"] += len(bad)
                stat["dropped"] += len(bad)
                q.explanation = _join([s for s, sc in sents if sc is None or sc >= threshold - 1e-9]) or None
            rep["explanation"] = "dropped" if bad else "ok"
        kept.append(q)
        report.append(rep)
    n = stat["sentences"]
    summary = S.ContentSupport(
        threshold=threshold, sentences=n, unchecked=stat["unchecked"], unsupported_before=stat["bad"],
        dropped=stat["dropped"], unsupported_share_before=round(stat["bad"] / n, 4) if n else 0.0,
        dropped_share=round(stat["dropped"] / n, 4) if n else 0.0)
    return kept, summary, report


# ------------------------------------------------------------------ language / truncation for the quality gate
def coerce(kind: str, content):
    """A stored card (dict from the DB) -> its content model; models pass through."""
    if isinstance(content, dict):
        cls = {"checklist": S.ChecklistContent, "quiz": S.QuizContent}.get(kind, S.OverviewContent)
        return cls.model_validate(content)
    return content


def card_text(kind: str, content) -> str:
    content = coerce(kind, content)
    if kind == "checklist":
        return "\n".join(f"- {i.text}" for i in content.items)
    if kind == "quiz":
        return "\n".join(f"{q.question} " + " ".join(q.options) for q in content.questions)
    return "\n".join(p.text for p in content.paragraphs)


def card_mixed_script(kind: str, content) -> list[str]:
    """Words mixing Latin and Cyrillic letters in the visible texts of a card (headings included)."""
    content = coerce(kind, content)
    texts = [card_text(kind, content)]
    if kind == "overview":
        texts += [p.heading or "" for p in content.paragraphs]
    elif kind == "quiz":
        texts += [q.explanation or "" for q in content.questions]
    return sorted({w for t in texts for w in langcheck.mixed_script_words(t)})


_OPTION_SIGNALS = {"ends_open", "unbalanced_brackets", "unbalanced_bold", "open_item"}   # options are phrases: no final stop needed


def quiz_truncation(q) -> list[str]:
    """Cut-off signals of one question: the question text, every option (only the signals that apply to a phrase) and the
    explanation (a sentence)."""
    sig: list[str] = []
    sig += truncation.signals(q.question)
    for o in q.options:
        sig += [x for x in truncation.signals(o) if x in _OPTION_SIGNALS]
    if q.explanation:
        sig += truncation.signals(q.explanation)
    return sig


def language_truncation(kind: str, content, lang: str | None) -> tuple[str, list[str]]:
    """(langcheck verdict, truncation signals). Overview: per paragraph (each is prose); checklist: as a list."""
    content = coerce(kind, content)
    verdict = langcheck.check(card_text(kind, content), lang) if lang else "skip"
    sig: list[str] = []
    if kind == "overview":
        for p in content.paragraphs:
            sig += truncation.signals(p.text)
    elif kind == "checklist":
        sig += truncation.signals(card_text(kind, content))
    else:
        for q in content.questions:
            sig += quiz_truncation(q)
    return verdict, sorted(set(sig))
