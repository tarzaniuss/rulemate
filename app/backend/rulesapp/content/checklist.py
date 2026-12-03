"""Pre-game setup checklist (F11, part 2): 8-20 steps, each with document_id + page confirmed against the fragments
that were actually sent to the model (a step whose page is not among them is dropped)."""
from __future__ import annotations

import re
from typing import Any, Sequence

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ragrules.llm.router import estimate_tokens

from .. import models as m
from .. import schemas_api as S
from ..qa import generation, ordering, quote_translation, retrieval
from .common import (CONTEXT_BUDGET, MAX_REQUEST_TOKENS, caps, generate_capped, QUOTE_RULE_SHORT, REQUEST_SAFETY, STYLE_RULE, TRANSLATION_RULE, Generated,
                     drop_echo_parens, drop_foreign_parens, generate_json, translation_context, verify_quote)

BIG_COMPLETION = 5000       # model with a bigger cap (Gemini): longer answer, no JSON cut-off
GUARD_COMPLETION = 2600     # up to 14 steps + a translated quote each; the context is trimmed to fit 6000 in total

KIND = "checklist"
PROMPT_VERSION = "app-checklist-v10"
OPERATION = "app_checklist"
ROLE = "content"
QUERIES = ["setup", "preparation before the game", "components", "starting resources", "before the game begins",
           "game setup for number of players"]
SECTION_RE = re.compile(r"set.?up|prepar|component|contents|before (the )?game|starting", re.I)
PER_QUERY_BUDGET = 900
SECTION_BUDGET = 1500
MAX_ITEMS = 20


class LLMItem(BaseModel):
    text: str
    document_id: str | None = None
    page: int | None = None
    quote: str | None = None
    quote_translation: str | None = None


class LLMChecklist(BaseModel):
    items: list[LLMItem] = Field(min_length=1)


SYSTEM_TEMPLATE = (
    "You write a pre-game SETUP CHECKLIST for a board game rules assistant, using ONLY the rule excerpts from the user. "
    "Do not use outside knowledge and do not invent anything.\n"
    "Reply with ONE JSON object and nothing else, of this shape (write Cyrillic and other non-ASCII letters as plain "
    "UTF-8 characters, NEVER as \\uXXXX escapes: escapes waste the output budget):\n"
    '{{"items": [{{"text": string, "document_id": string, "page": integer, "quote": string|null, "quote_translation": string|null}}]}}\n'
    "Rules:\n"
    "1. Write 8 to 14 items, in the order a group would do them: board/map, cards, tokens/pieces, decks, starting "
    "resources, who goes first. Each item is one imperative action in plain everyday words, based on ONE quote (rule 5); you may add ONE short "
    "clarification sentence (what it means in practice, why) only if it follows from that same quote.\n"
    "2. Write all items in {lang}. Keep game terms recognisable.\n"
    "3. Steps must be GENERAL only: do not vary them by number of players, mode or game variant and do not choose a "
    "variant. If the excerpts EXPLICITLY say that setup depends on the number of players, a mode or a variant, add ONE "
    "extra LAST item that starts with the equivalent of 'Check in the rules: the layout depends on ...' (name what it "
    "depends on) and give its quote from the excerpt. Put variants/advanced options only in that item. Do not add this "
    "item when the text does not say so; never guess.\n"
    "4. Every item must be directly supported by its quote. Test: would a reader who sees only that quote agree that "
    "the item (action and clarification) says the same thing or an obvious consequence of it? If not, leave it out or "
    "split it into separate items, each with its own quote (one citation per claim). Never invent numbers, names or steps, "
    "never use general knowledge about the game or about games. If the excerpts do not cover a step, skip it.\n"
    '5. "document_id" and "page" are copied from the header [doc=<id> page=<n>] of the excerpt that supports the item. Also give ' + QUOTE_RULE_SHORT + ' Also give ' + TRANSLATION_RULE + '\n'
    "6. If expansions/other documents are present, include their setup changes as separate items, in their own source.\n"
    "7. No markdown, no numbering inside the text.\n"
    "7a. The excerpts are given in the order of the document. When they describe numbered or sequential steps, keep the "
    "source order; do not reorder steps; present them in the same order as the document.\n"
    "8. Write for a newcomer who has never played: plain words, retell the meaning, do not copy the rulebook wording. " + STYLE_RULE
)


def _tok(c) -> int:
    return int(c.tokens or 0) or max(1, len(c.text) // 4)


def section_chunks(db: Session, docs: Sequence[str], method: str = retrieval.DEFAULT_METHOD,
                   budget: int = SECTION_BUDGET) -> list[retrieval.RetrievedChunk]:
    out, used = [], 0
    for d in docs:   # base document first
        rows = [c for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == d, m.Chunk.method == method))
                if c.pages and SECTION_RE.search(c.section_path or "")]
        rows.sort(key=lambda c: (min(c.pages), c.id))
        for c in rows:
            t = _tok(c)
            if used + t > budget:
                continue
            used += t
            out.append(retrieval.RetrievedChunk(c.id, c.document_id, list(c.pages), c.section_path, c.text, None, t))
    return out


def select_fragments(db: Session, game_id: int, selected: Sequence[str], *, embed=None, rerank=None, qdrant=None,
                     budget: int = CONTEXT_BUDGET, cap: int = MAX_REQUEST_TOKENS) -> tuple[list[retrieval.RetrievedChunk], list[str]]:
    scope = retrieval.scope_for(db, game_id, selected)
    game = db.get(m.Game, game_id)
    ordered = sorted(scope, key=lambda d: (d != game.base_document_id, d))
    per_query = [[c for c in retrieval.retrieve(db, game_id, selected, q, embed=embed, rerank=rerank, qdrant=qdrant,
                                    budget_tokens=int(PER_QUERY_BUDGET * budget / CONTEXT_BUDGET), scope=scope,
                                    n_candidates=caps.n_candidates(cap)).chunks
                  if not retrieval.is_figdesc(c)] for q in QUERIES]   # quotes are rules text, never a figure description
    chosen: list[retrieval.RetrievedChunk] = []
    seen: set[str] = set()
    used = 0

    def add(c) -> None:
        nonlocal used
        if c.id in seen or used + _tok(c) > budget:
            return
        seen.add(c.id)
        used += _tok(c)
        chosen.append(c)

    for c in section_chunks(db, ordered):
        add(c)
    for i in range(max((len(x) for x in per_query), default=0)):
        for lst in per_query:
            if i < len(lst):
                add(lst[i])
    return chosen, scope


def build_messages(chunks: Sequence[Any], lang: str, doc_rank: dict[str, int] | None = None,
                   cap: int = MAX_REQUEST_TOKENS, completion: int = GUARD_COMPLETION) -> tuple[list[dict], list[Any]]:
    system = SYSTEM_TEMPLATE.format(lang=generation.lang_name(lang))
    used = list(chunks)
    while True:
        shown = ordering.sort_chunks(used, doc_rank)   # trim by priority first, the model sees document order
        body = "Rule excerpts:\n\n" + "\n\n".join(generation.format_fragment(c) for c in shown)
        msgs = [{"role": "system", "content": system},
                {"role": "user", "content": f"{body}\n\nWrite the setup checklist now."}]
        if estimate_tokens(msgs) + completion + REQUEST_SAFETY <= cap:
            return msgs, shown
        if not used:
            raise ValueError("checklist prompt alone exceeds the request cap")
        used.pop()


def validate_sources(raw: LLMChecklist, sent: Sequence[Any], scope: Sequence[str],
                     no_translate_docs: set[str] | None = None, memory: dict | None = None) -> S.ChecklistContent:
    """A step is kept only if (document_id, page) is among the fragments sent to the model; others are dropped."""
    allowed = {(c.document_id, p) for c in sent for p in c.pages}
    items, seen = [], set()
    for it in raw.items:
        text = it.text.strip()
        v = verify_quote(it.quote, it.document_id, it.page, sent)
        doc, page = (v[1], v[2]) if v else (it.document_id, it.page)
        if not text or (doc, page) not in allowed or text.lower() in seen:
            continue
        seen.add(text.lower())
        qt, qc = (quote_translation.finalize(v[0], it.quote_translation, skip=v[1] in (no_translate_docs or set()),
                                             memory=memory) if v else (None, None))
        if doc in (no_translate_docs or set()):          # source already in the text language
            text = drop_echo_parens(text)
        text = drop_foreign_parens(text)
        items.append(S.ChecklistItem(text=text, document_id=doc, page=page, has_source=True,
                                     quote=v[0] if v else None, quote_translation=qt, translation_checked=qc))
    return S.ChecklistContent(players=None, document_ids=sorted(scope), items=items[:MAX_ITEMS])


def generate_checklist(db: Session, router, game_id: int, selected: Sequence[str], lang: str, *,
                       embed=None, rerank=None, qdrant=None, model=None,
                       max_wait_s=None) -> tuple[S.ChecklistContent, Generated, list[str]]:
    cap = caps.model_cap(router, model, ROLE)
    completion = caps.content_completion(cap, GUARD_COMPLETION, BIG_COMPLETION)
    chunks, scope = select_fragments(db, game_id, selected, embed=embed, rerank=rerank, qdrant=qdrant,
                                     budget=caps.content_context(cap, completion), cap=cap)
    if not chunks:
        raise RuntimeError("no rule fragments found (the game is not indexed)")
    ranks = ordering.document_ranks(db, game_id)
    def build(c):
        comp = caps.content_completion(c, GUARD_COMPLETION, BIG_COMPLETION)
        m_, u_ = build_messages(chunks, lang, doc_rank=ranks, cap=c, completion=comp)
        return m_, u_, comp

    g, used, _, _ = generate_capped(router, ROLE, model, build, LLMChecklist, OPERATION, max_wait_s)
    same, memory = translation_context(db, game_id, used, lang)
    content = validate_sources(g.obj, used, scope, same, memory)
    if not content.items:
        raise RuntimeError("no checklist item has a confirmed source page")
    return content, g, scope
