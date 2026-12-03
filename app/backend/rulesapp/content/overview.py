"""'About the game' (F11, part 1): 5-7 paragraphs (goal, how to win, turn structure, essentials) from fragments selected
FOR THIS TASK (several retrieval queries + anchor fragments from the start of the base document)."""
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
GUARD_COMPLETION = 2600     # gpt-oss spends ~1500 of it on reasoning; the context is trimmed to fit 6000 in total

KIND = "overview"
PROMPT_VERSION = "app-overview-v9"
OPERATION = "app_overview"
ROLE = "content"
QUERIES = ["objective / how to win / goal of the game", "overview introduction", "turn structure / phases",
           "components", "game end"]
ANCHOR_RE = re.compile(r"intro|overview|object|goal|winning|\bwin\b", re.I)
ANCHOR_PAGES = 2
ANCHOR_BUDGET = 900
PER_QUERY_BUDGET = 900


class LLMParagraph(BaseModel):
    heading: str | None = None
    text: str
    document_id: str | None = None
    page: int | None = None
    quote: str | None = None
    quote_translation: str | None = None


class LLMOverview(BaseModel):
    paragraphs: list[LLMParagraph] = Field(min_length=1)
    players: str | None = None
    duration: str | None = None
    age: str | None = None


SYSTEM_TEMPLATE = (
    "You write the 'About the game' section of a board game rules assistant, using ONLY the rule excerpts from the user. "
    "Do not use outside knowledge and do not invent anything.\n"
    "Reply with ONE JSON object and nothing else, of this shape (write Cyrillic and other non-ASCII letters as plain "
    "UTF-8 characters, NEVER as \\uXXXX escapes: escapes waste the output budget):\n"
    '{{"paragraphs": [{{"heading": string, "text": string, "document_id": string, "page": integer, "quote": string|null, "quote_translation": string|null}}], '
    '"players": string|null, "duration": string|null, "age": string|null}}\n'
    "Rules:\n"
    "1. Write 5 to 8 sections, in this order: the goal of the game; how to win / how the game "
    "ends; the structure of a turn; the main things a new player must know (components, key actions); then other "
    "essentials the excerpts support. Each has a short heading. A section is 1-3 short sentences that ALL rest on its ONE "
    "quote (rule 4). If a statement needs another passage, make it a separate section with its own quote instead of "
    "adding it to this one: one citation per claim.\n"
    "2. Write all texts and headings in {lang}.\n"
    "3. FACTS and EXPLANATION. Every fact must come from the excerpts. You may (a) say a rule in your own words and "
    "(b) add a short clarification that FOLLOWS from the quoted passage: what it means in practice, why, or its obvious "
    "consequence. Test: would a reader who sees only the quote of that section agree that your sentence says the same "
    "thing or an obvious consequence of it? If not, leave the sentence out. Never add a rule, number, exception or "
    "condition that the quote does not state, never generalise or extrapolate, never use general knowledge about the "
    "game or about games. If the excerpts do not cover a topic, skip it instead of guessing.\n"
    '4. For each paragraph, "document_id" and "page" are copied from the header [doc=<id> page=<n>] of the excerpt that '
    "best supports it. If no excerpt supports it, set both to null (better: do not write that paragraph). "
    "For each paragraph also give " + QUOTE_RULE_SHORT + " Also give " + TRANSLATION_RULE + "\n"
    '5. "players", "duration", "age": fill ONLY if the excerpts state it LITERALLY (for example "2-4 players"); copy it '
    "as stated. Otherwise null.\n"
    "6. No markdown, no lists, no quotes of long passages in the text.\n"
    "7. Write for a newcomer who has never played: plain everyday words, retell the meaning, do not copy the rulebook wording. " + STYLE_RULE
)


def _tok(c) -> int:
    return int(c.tokens or 0) or max(1, len(c.text) // 4)


def anchor_chunks(db: Session, docs: Sequence[str], method: str = retrieval.DEFAULT_METHOD,
                  budget: int = ANCHOR_BUDGET) -> list[retrieval.RetrievedChunk]:
    """First pages of the base document + chunks whose section_path looks like intro/overview/objective/goal/winning."""
    base = docs[0] if docs else None
    if base is None:
        return []
    rows = list(db.scalars(select(m.Chunk).where(m.Chunk.document_id == base, m.Chunk.method == method)))
    rows = [c for c in rows if c.pages]
    rows.sort(key=lambda c: (min(c.pages), c.id))
    pick = [c for c in rows if min(c.pages) <= ANCHOR_PAGES]
    pick += [c for c in rows if c not in pick and ANCHOR_RE.search(c.section_path or "")]
    out, used = [], 0
    for c in pick:
        t = _tok(c)
        if used + t > budget:
            continue
        used += t
        out.append(retrieval.RetrievedChunk(c.id, c.document_id, list(c.pages), c.section_path, c.text, None, t))
    return out


def select_fragments(db: Session, game_id: int, selected: Sequence[str], *, embed=None, rerank=None, qdrant=None,
                     budget: int = CONTEXT_BUDGET, cap: int = MAX_REQUEST_TOKENS) -> tuple[list[retrieval.RetrievedChunk], list[str]]:
    """Anchors first, then the retrieval results of all queries interleaved by rank; dedup; total <= budget tokens."""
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

    for c in anchor_chunks(db, ordered):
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
                {"role": "user", "content": f"{body}\n\nWrite the 'About the game' section now."}]
        if estimate_tokens(msgs) + completion + REQUEST_SAFETY <= cap:
            return msgs, shown
        if not used:
            raise ValueError("overview prompt alone exceeds the request cap")
        used.pop()


def validate_sources(db: Session, raw: LLMOverview, scope: Sequence[str], sent: Sequence[Any] = (),
                     no_translate_docs: set[str] | None = None, memory: dict | None = None) -> S.OverviewContent:
    """SPEC 7: a page must exist in a document of the game scope; paragraphs without a valid source get sources=[]."""
    pages = {d: db.get(m.Document, d).pages for d in scope}
    paras = []
    for p in raw.paragraphs:
        ok = (p.document_id in pages and p.page is not None and p.page >= 1
              and (not pages[p.document_id] or p.page <= pages[p.document_id]))
        v = verify_quote(p.quote, p.document_id, p.page, sent) if sent else None
        if v:   # verified quote: its fragment decides document and page
            src = [S.SourceRef(document_id=v[1], page=v[2])]
        else:
            src = [S.SourceRef(document_id=p.document_id, page=p.page)] if ok else []
        qt, qc = (quote_translation.finalize(v[0], p.quote_translation, skip=v[1] in (no_translate_docs or set()),
                                             memory=memory) if v else (None, None))
        same = bool(src) and src[0].document_id in (no_translate_docs or set())     # source already in the text language
        text = drop_foreign_parens(drop_echo_parens(p.text.strip()) if same else p.text.strip())
        paras.append(S.OverviewParagraph(heading=drop_foreign_parens(p.heading) if p.heading else p.heading, text=text, sources=src,
                                         quote=v[0] if v else None, quote_translation=qt, translation_checked=qc))
    return S.OverviewContent(paragraphs=paras, players=raw.players, duration=raw.duration, age=raw.age)


def generate_overview(db: Session, router, game_id: int, selected: Sequence[str], lang: str, *, embed=None,
                      rerank=None, qdrant=None, model=None, max_wait_s=None) -> tuple[S.OverviewContent, Generated, list[str]]:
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

    g, used, _, _ = generate_capped(router, ROLE, model, build, LLMOverview, OPERATION, max_wait_s)
    same, memory = translation_context(db, game_id, used, lang)
    return validate_sources(db, g.obj, scope, used, same, memory), g, scope
