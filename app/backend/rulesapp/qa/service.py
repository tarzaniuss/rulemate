"""Ask service (SPEC 6.1, 6.2a): conversation, follow-up rewriting, retrieval, generation, persistence.
Pure functions over a Session + injected router/embed/rerank/qdrant; the HTTP layer is qa/api.py."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from dataclasses import dataclass, field
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from ragrules.llm.router import estimate_tokens

from .. import budget as caps
from .. import models as m
from .. import schemas_api as S
from ..config import get_settings
from .hyphen import dehyphenate
from ..understanding import store as understanding_store
from . import autodocs, cite_align, cite_refine, general, generation, quote_translation, hrag as hrag_mod, ordering, planner, retrieval, routing, sections, simplify, terms

REWRITE_OPERATION = "app_rewrite"
REWRITE_ROLE = "service"
REWRITE_MAX_COMPLETION = 200
MIN_REWRITE_S = 1.0                # less of the understanding budget left after the planner: skip the rewrite call
REWRITE_MAX_REQUEST = 700          # SPEC 6.2a: request + completion <= 0.7k tokens
HISTORY_PAIRS = 3
ANSWER_CLIP = 300
TITLE_CHARS = 60

REWRITE_SYSTEM = (
    "Board game rules chat. Rewrite the LAST question into a self-contained question only if it is NOT "
    "self-contained: elliptical (\"what if...\", \"and...\", \"what about...\") or using pronouns (it, that, "
    "they, це, цей). Then copy the subject, game terms and every number it depends on from the previous "
    "question/answer, and change only what the new question changes. If the last question already makes sense "
    "alone, return it unchanged. Output language = language of the last question. No answers, no explanations. "
    'Reply with ONE JSON object: {"standalone_question": string}.\n'
    "Examples:\n"
    "Q: I have 9 resource cards and a 7 is rolled. How many do I discard? A: Half, rounded down: 4.\n"
    "Last: what if I have 12? -> {\"standalone_question\": \"I have 12 resource cards and a 7 is rolled. How many "
    "do I discard?\"}\n"
    "Q: Скільки карт беру на початку ходу в Dominion? A: П'ять. \n"
    "Last: а якщо це перший хід? -> {\"standalone_question\": \"Скільки карт беру на початку ходу в Dominion, "
    "якщо це перший хід?\"}\n"
    "Q: Can I trade with the bank? A: Yes, 4:1. \n"
    "Last: How many victory points win the game? -> {\"standalone_question\": \"How many victory points win "
    "the game?\"}")


class GameNotFound(Exception):
    pass


class GameNotReady(Exception):
    pass


class NotIndexed(Exception):
    """Retrieval returned no fragments: the index is not (fully) visible yet."""


class BadDocuments(Exception):
    def __init__(self, ids):
        super().__init__(f"documents not in this game: {', '.join(ids)}")
        self.ids = ids


class ConversationNotFound(Exception):
    pass


class MessageNotFound(Exception):
    pass


def _display_quote(q: str | None) -> str | None:
    """Quote text for the UI with line-break hyphenation joined; None when nothing changed (matching uses the raw quote)."""
    d = dehyphenate(q)
    return d if d and d != q else None


def _clip(s: str, n: int = ANSWER_CLIP) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def history_pairs(messages: list[m.Message], n: int = HISTORY_PAIRS) -> list[tuple[str, str]]:
    pairs, q = [], None
    for msg in messages:
        if msg.role == m.MessageRole.user:
            q = msg.text
        elif q is not None:
            pairs.append((q, msg.text))
            q = None
    return pairs[-n:]


def rewrite_question(router, question: str, pairs: list[tuple[str, str]], deadline_s: float | None = None) -> str:
    """One service-model call; any error (also the time budget `deadline_s` running out) or invalid JSON -> the
    original question."""
    pairs = list(pairs)
    while True:
        hist = "\n".join(f"Q: {_clip(q, 200)}\nA: {_clip(a)}" for q, a in pairs) or "(none)"
        msgs = [{"role": "system", "content": REWRITE_SYSTEM},
                {"role": "user", "content": f"Conversation history:\n{hist}\n\nLast question: {question}"}]
        if estimate_tokens(msgs) + REWRITE_MAX_COMPLETION <= REWRITE_MAX_REQUEST or not pairs:
            break
        pairs.pop(0)
    try:
        kw = {} if deadline_s is None else {"deadline_s": deadline_s}
        r = router.complete(router.model_for(REWRITE_ROLE), msgs, REWRITE_MAX_COMPLETION, REWRITE_OPERATION,
                            temperature=0, reasoning_effort="low", response_format=generation.JSON_MODE, **kw)
        s = json.loads(r.text)["standalone_question"]
        s = s.strip() if isinstance(s, str) else ""
        return s or question
    except Exception:  # noqa: BLE001  (RequestTooLarge, exhausted models, bad JSON: keep the original)
        return question


def owns(conv: m.Conversation, client_key: str | None) -> bool:
    """Legacy conversations (client_id NULL) stay reachable by id; owned ones only by their owner."""
    return conv.client_id is None or conv.client_id == client_key


def make_title(text: str) -> str:
    return " ".join(text.split())[:TITLE_CHARS].rstrip()


def touch_conversation(conv: m.Conversation, question: str) -> None:
    """Called when a question is saved: bump updated_at; the title comes from the first user question."""
    conv.updated_at = datetime.now(timezone.utc)
    if not conv.title:
        first = next((x.text for x in conv.messages if x.role == m.MessageRole.user), question)
        conv.title = make_title(first) or None


def _conversation(db: Session, game_id: int, conversation_id: int | None, key: str,
                  client_key: str | None = None) -> m.Conversation:
    if conversation_id is not None:
        c = db.get(m.Conversation, conversation_id)
        if c is None or c.game_id != game_id or c.deleted_at is not None or not owns(c, client_key):
            raise ConversationNotFound(conversation_id)
        return c
    c = m.Conversation(game_id=game_id, documents_key=key, client_id=client_key)
    db.add(c)
    db.flush()
    return c


def build_hint(db: Session, game_id: int, question: str, res, answer) -> S.Hint | None:
    """S2.5 extension point: refusal hint (no LLM). Not implemented yet."""
    return None


@dataclass
class ContextSelection:
    res: retrieval.RetrievalResult
    memory: dict
    qlang: str
    is_general: bool
    is_term: bool
    is_seq: bool
    is_seq_q: bool
    term: str | None = None
    term_bridge_skipped: bool = False
    auto_documents: list = field(default_factory=list)       # [(document_id, title)] added to the scope for this answer
    route: str = "specific"                                  # routing.classify of the question: general|setup|turn|specific
    route_detail: dict | None = None
    anchor_parts: dict = field(default_factory=dict)         # general questions: {chunk_id: goal|setup|turn|end}
    seed_ids: list = field(default_factory=list)             # setup / turn questions: ids of the seed (section) chunks
    is_terms: bool = False                                   # "explain the game terms": glossary / definition seeds, no search
    terms_guide: str = ""                                    # terms overview from the game model: the key-concept notes block


GENERAL_RETRIEVAL_SHARE = 1.0       # general questions: dense retrieval may fill at most this share of the budget
GENERAL_EXPAND_SHARE = 1.0          # ... and neighbours / extra candidates at most this much more


def routing_embedder(embed, route_embed=None):
    """Embedder for the meaning-based routing. Explicit `route_embed` wins; with the default embedder (embed=None)
    the app's bge-m3 is used unless ROUTING_EMBED=0 (tests); a custom `embed` (tests, scripts) is not used implicitly,
    the word-pattern rules decide then."""
    if route_embed is not None:
        return route_embed
    if embed is None and os.environ.get("ROUTING_EMBED", "1") != "0":
        from ..ingest import indexer
        return indexer.get_encoder()
    return None


def select_context(db: Session, router, game: m.Game, question: str, standalone: str, document_ids, lang: str, *,
                   embed=None, rerank=None, qdrant=None, bridge: bool = True, settings=None,
                   route_embed=None, plan: planner.Plan | None = None,
                   coverage: bool | None = None, dispute: bool = False) -> ContextSelection:
    """Context selection of ask() (no generation): general anchors / term mode / dense retrieval / section completion.
    The kind of question comes from routing.classify (meaning of the question, no LLM).
    `bridge=False`: the LLM term bridge (terms.search_terms) is not called (term_bridge_skipped=True).
    `plan` (planner.Plan): the LLM planner decided the type, the term and the search queries; embedding routing, the
    term regexes and the term bridge are not used then."""
    game_id = game.id
    named = autodocs.find_named(db, game_id, f"{question} {standalone}", document_ids)
    auto = [(d.id, d.title) for d in named]
    if plan is not None and plan.documents:                          # documents the planner found in the question
        have = set(retrieval.scope_for(db, game_id, document_ids)) | {d.id for d in named}
        for did in plan.documents:
            if did not in have:
                have.add(did)
                doc = db.get(m.Document, did)
                auto.append((did, doc.title if doc is not None else did))
    document_ids = list(document_ids) + [i for i, _ in auto]        # this answer only; the request is not changed
    guaranteed = retrieval.guaranteed_ids(game.base_document_id, document_ids, retrieval.scope_for(db, game_id, document_ids))
    if plan is not None:
        route_q = route_s = "specific" if plan.type == "term" else plan.type
        rd_q = {"source": "planner", "type": plan.type, "class": route_q, "fallback": False}
        is_terms = plan.type == "terms_overview" or general.is_terms_overview(question)
        if is_terms:
            route_q = route_s = "terms"
            rd_q = {**rd_q, "class": "terms"}
        is_general = plan.type == "general" and not is_terms
        term = plan.term if plan.type == "term" and not is_terms else None
        is_term = term is not None
    else:
        remb = routing_embedder(embed, route_embed)
        rd_q = routing.classify_detail(question, remb)
        rd_s = rd_q if standalone.strip() == question.strip() else routing.classify_detail(standalone, remb)
        route_q, route_s = rd_q["class"], rd_s["class"]
        is_terms = route_q == "terms"
        is_general = route_q == "general"
        term = None if is_terms or route_q == "general" or route_s == "general" else terms.detect_term_question(standalone)
        is_term = term is not None and not is_general
    if dispute:                                      # a disagreement about one rule: ordinary retrieval, never overview / term / steps
        is_terms = is_general = is_term = False
        term, route_q, route_s = None, "specific", "specific"
    qlang = terms.guess_lang(question, lang)         # language of the answer = language of the question
    memory = terms.load_memory(db, game_id, qlang)   # translations in that language only
    settings = settings or S.AskRequest(question=question[:1000] or "?").settings.model_dump()
    is_seq_q = route_s in ("setup", "turn") and not is_term and not is_general and not is_terms
    avail = None
    anchors, parts = [], {}
    used_anchor = 0
    cap = caps.model_cap(router)                   # cap of the primary answer model: big-context model -> bigger budgets
    plain_budget, section_budget, n_cand = caps.plain_context(cap), caps.section_context(cap), caps.n_candidates(cap)
    if is_general:                                   # the real room for fragments in this request
        avail = generation.context_budget(standalone, lang, settings, mode="general", known_terms=memory, cap=cap,
                                          coverage=coverage)
        if cap > caps.BASE_CAP:
            avail = min(avail, plain_budget)
        anchors, parts = general.part_anchors(db, game.base_document_id, avail, cost=generation.fragment_cost)
        used_anchor = sum(generation.fragment_cost(c) for c in anchors)
    res = None
    skipped = False
    terms_seed_ids: list = []
    terms_guide = ""
    if is_terms:                                     # glossary / definition chunks of the base document; no search
        avail_t = generation.context_budget(standalone, lang, settings, mode="terms", known_terms=memory, cap=cap,
                                            coverage=False)
        explicit = [d.id for d in named] + [d for d in (plan.documents if plan is not None else []) if d]
        t_scope = retrieval.scope_for(db, game_id, document_ids)             # base, appendices, selected documents
        t_docs = list(dict.fromkeys(([game.base_document_id] if game.base_document_id else []) + t_scope + explicit))
        cp = general.terms_concept_plan(          # key concepts of the verified game model + their source chunks
            db, game.id, game.base_document_id, avail_t, cost=generation.fragment_cost, lang=qlang,
            guide_cost=lambda t: generation.estimate_tokens(      # the notes block + the system rule that explains it
                [{"role": "user", "content": t + "\n\n"},{"role": "system", "content": generation.HRAG_SOURCES_RULE}]))
        if cp is not None:
            t_seeds, concepts = cp
            terms_guide = general.terms_concept_block(concepts)
        else:                                        # no complete game model: glossary / definition seeds
            t_seeds = general.terms_seeds(db, t_docs, avail_t, cost=generation.fragment_cost)
        if t_seeds:
            terms_seed_ids = [c.id for c in t_seeds]
            res = retrieval.RetrievalResult(t_seeds, qlang, t_docs, "dense", [])
            rd_q = {**(rd_q or {}), "terms_seeds": terms_seed_ids,
                    **({"terms_concepts": len(concepts)} if terms_guide else {})}
        else:
            is_terms = False                         # nothing indexed to build the list from: ordinary retrieval
    if res is not None:
        pass
    elif is_term and plan is not None:                 # planner queries are already in the language of the rules
        scope = retrieval.scope_for(db, game_id, document_ids)
        variants = terms.partial_memory(memory, term)
        orig = terms.lookup_memory(memory, term)
        if orig:
            variants = [orig] + variants
        variants += [q for q in plan.queries if q.lower() not in {x.lower() for x in variants}]
        res = retrieval.retrieve_multi(db, game_id, document_ids, standalone, terms.queries_for(standalone, variants),
                                       terms.rerank_queries(standalone, variants[:3]), embed=embed, rerank=rerank,
                                       qdrant=qdrant, budget_tokens=plain_budget, scope=scope, n_candidates=n_cand)
    elif is_term:                                    # term mode: cross-language bridge + multi-query search
        scope = retrieval.scope_for(db, game_id, document_ids)
        doc_lang = terms.doc_language_mismatch(db, scope, lang, standalone)
        variants: list[str] = []
        if doc_lang:
            orig = terms.lookup_memory(memory, term)             # remembered translation -> original, no LLM call
            if orig:
                variants = [orig]
            else:                                                # LLM bridge + originals of partly matching memory
                variants = terms.partial_memory(memory, term)
                if bridge:
                    variants += [v for v in terms.search_terms(router, term, doc_lang)
                                 if v.lower() not in {x.lower() for x in variants}]
                else:
                    skipped = True
        if variants:
            res = retrieval.retrieve_multi(db, game_id, document_ids, standalone,
                                           terms.queries_for(standalone, variants),
                                           terms.rerank_queries(standalone, variants), embed=embed, rerank=rerank,
                                           qdrant=qdrant, budget_tokens=plain_budget, scope=scope, n_candidates=n_cand)
    if res is None:
        if is_general and avail is not None:
            budget = max(0, min(avail - used_anchor, int(avail * GENERAL_RETRIEVAL_SHARE)))
        else:
            budget = plain_budget - used_anchor
        if plan is not None:                         # one dense search per planned query, RRF, rerank vs the question
            qs = list(dict.fromkeys([standalone] + plan.queries))
            res = retrieval.retrieve_multi(db, game_id, document_ids, standalone, qs, [standalone], embed=embed,
                                           rerank=rerank, qdrant=qdrant, budget_tokens=budget, n_candidates=n_cand)
        else:
            res = retrieval.retrieve(db, game_id, document_ids, standalone, embed=embed, rerank=rerank, qdrant=qdrant,
                                     mode="dense", budget_tokens=budget, n_candidates=n_cand)
    if is_general and (res.chunks or anchors):
        res.chunks = general.merge_with_anchors(anchors, res.chunks, avail if avail is not None else plain_budget,
                                                cost=generation.fragment_cost if avail is not None else None,
                                                guaranteed=guaranteed)
    is_seq = (is_general or is_seq_q) and not is_term
    seeds: list = []
    seq_kind = route_s if is_seq_q else None
    if is_seq_q and seq_kind:                        # setup / turn: the answer text first, retrieval fills the rest
        avail_s = generation.context_budget(standalone, lang, settings, mode=None, known_terms=memory, sequence=True,
                                            cap=cap, coverage=coverage)
        if cap > caps.BASE_CAP:
            avail_s = min(avail_s, section_budget)
        explicit = [d.id for d in named] + [d for d in (plan.documents if plan is not None else []) if d]
        seed_docs = list(dict.fromkeys(explicit)) or ([game.base_document_id] if game.base_document_id else [])
        seeds = general.sequence_seeds(db, seed_docs, seq_kind, avail_s, cost=generation.fragment_cost)
        if seeds:
            ids = {c.id for c in seeds}
            res.chunks = seeds + [c for c in res.chunks if c.id not in ids]
    if is_seq and res.chunks:                        # whole section for sequence questions; a little filling for general
        if is_general:
            have = sum(generation.fragment_cost(c) for c in res.chunks)
            avail_x = min(avail, have + int(avail * GENERAL_EXPAND_SHARE))
        else:
            avail_x = generation.context_budget(standalone, lang, settings, mode=None, known_terms=memory,
                                                sequence=is_seq_q, cap=cap, coverage=coverage)
            if cap > caps.BASE_CAP:
                avail_x = min(avail_x, section_budget)
        res.chunks = sections.expand(db, res.chunks, avail_x, question=standalone, cost=generation.fragment_cost,
                                     selected_first=is_general,
                                     ranked_extra=res.candidates if is_general else (),
                                     kind=seq_kind if is_seq_q else None, prefer=seeds, guaranteed=guaranteed)
    if is_seq_q and seq_kind == "setup":
        rd_q = {**(rd_q or {}), "seeds": [c.id for c in seeds]}
        if not any(general.is_setup_like(c.section_path, c.text) for c in res.chunks):
            rd_q["setup_missing"] = True             # no fragment of the context reads like setup instructions
    return ContextSelection(res, memory, qlang, is_general, is_term, is_seq, is_seq_q, term, skipped, auto,
                            route_q if route_q != "specific" else route_s, rd_q, parts,
                            [c.id for c in seeds], is_terms, terms_guide)


def _kind(chunk_id: str | None) -> str | None:
    """'figure' for a citation backed by a figure description chunk (figdesc/store.py), else None."""
    return "figure" if retrieval.is_figdesc(chunk_id or "") else None


def ask(db: Session, router, game_id: int, req: S.AskRequest, *, embed=None, rerank=None, qdrant=None,
        two_stage: bool | None = None, use_planner: bool | None = None, client_key: str | None = None,
        coverage: bool | None = None, hrag: str | None = None) -> S.AskResponse:
    """hrag: explicit variant V1/V2/V3/off (qa/hrag.py, assets from the experiment run files); None -> the product path:
    Settings.HRAG_VARIANT (default V3) with the artefacts in the DB; no complete artefacts -> V0 and a recorded fallback_reason."""
    t_start = time.perf_counter()
    game = db.get(m.Game, game_id)
    if game is None:
        raise GameNotFound(game_id)
    if game.status != m.GameStatus.ready:
        raise GameNotReady(game.status.value)
    in_game = set(db.scalars(select(m.GameDocument.document_id).where(m.GameDocument.game_id == game_id)))
    bad = [d for d in req.document_ids if d not in in_game]
    if bad:
        raise BadDocuments(bad)
    key = ",".join(sorted(set(req.document_ids)))
    conv = _conversation(db, game_id, req.conversation_id, key, client_key)
    prior = list(conv.messages)

    standalone = req.question
    pairs = history_pairs(prior) if prior else []
    from ragrules.corpus.inspect import detect_language
    lang = terms.guess_lang(req.question, detect_language(req.question))   # language of the ORIGINAL question (short -> script guess)
    rewrite_s: float | None = None
    plan = None
    plan_info: dict | None = None
    # the whole "understand the question" step (planner, then the rewrite fallback) shares one time budget: when the
    # service models hang, the answer goes on with the original question instead of waiting (limits yaml deadline_ops)
    budget = (getattr(router, "deadline_ops", None) or {}).get(planner.OPERATION)
    if get_settings().QUERY_PLANNER if use_planner is None else use_planner:
        t0 = time.perf_counter()
        langs, docs = planner.game_context(db, game)
        got = planner.plan(router, req.question, pairs, game.title, langs, docs)
        rewrite_s = time.perf_counter() - t0                  # the planner call replaces the rewrite call
        plan_info = got.to_dict()
        if isinstance(got, planner.Plan):
            plan = got
            standalone = got.standalone_question if pairs else req.question   # no history: nothing to resolve
    left = None if budget is None else budget - (rewrite_s or 0.0)
    if plan is None and pairs and general.needs_rewrite(req.question) and (left is None or left >= MIN_REWRITE_S):
        t0 = time.perf_counter()
        standalone = rewrite_question(router, req.question, pairs, deadline_s=left)
        rewrite_s = (rewrite_s or 0.0) + time.perf_counter() - t0
    understood = standalone if standalone.strip() != req.question.strip() else None
    is_dispute = bool(req.dispute or (plan is not None and plan.dispute))     # the asker's button, or the planner saw a dispute

    t0 = time.perf_counter()
    sel = select_context(db, router, game, req.question, standalone, req.document_ids, lang,
                         embed=embed, rerank=rerank, qdrant=qdrant, settings=req.settings.model_dump(),
                         plan=plan, coverage=coverage, dispute=is_dispute)
    if plan_info is not None and plan is None:                # planner failed: the old path ran
        sel.route_detail = {**(sel.route_detail or {}), "planner": f"fallback: {plan_info.get('reason')}"}
    res, memory, qlang = sel.res, sel.memory, sel.qlang
    is_general, is_term, is_seq, is_seq_q = sel.is_general, sel.is_term, sel.is_seq, sel.is_seq_q
    retrieval_s = time.perf_counter() - t0
    if not res.chunks:                               # nothing to answer from: no LLM call, nothing persisted
        db.rollback()
        raise NotIndexed(game_id)
    t0 = time.perf_counter()
    same_lang = {d.id for d in db.scalars(select(m.Document).where(
        m.Document.id.in_({c.document_id for c in res.chunks}))) if d.language == qlang}
    a_mode = "dispute" if is_dispute else "terms" if sel.is_terms else "term" if is_term else ("general" if is_general else None)
    hrag_layers, hrag_info, a_chunks = None, None, res.chunks
    ext = None
    variant = hrag_mod.normalise(hrag if hrag is not None else get_settings().HRAG_VARIANT)
    hrag_assets = None
    guide = sel.terms_guide if hrag is None else ""      # terms overview from the game model: its own notes block
    if variant != "off" and hrag is None and not guide:             # the product path: artefacts from the DB, else the plain path (V0)
        hrag_assets, why = understanding_store.load_assets(db, game, qlang, any_lang=bool(get_settings().HRAG_ALL_LANGS))
        if hrag_assets is None:
            variant, hrag_info = "off", {"variant": "V0", "used_units": [], "fallback_reason": why}
    if guide:
        hrag_layers = generation.HragLayers(name="terms", block=guide)
        hrag_info = {"variant": "V0", "used_units": [], "fallback_reason": None, "terms_concepts": True}
    elif variant != "off":                             # layers inside the V0 context budget (equal-or-below the plain request)
        _, used0 = generation.build_messages(standalone, res.chunks, lang, req.settings.model_dump(), mode=a_mode,
                                             known_terms=memory, doc_rank=ordering.document_ranks(db, game_id),
                                             sequence=is_seq_q, cap=caps.model_cap(router), coverage=coverage,
                                             same_lang=generation.same_language(res.chunks, same_lang))
        ext = db.scalar(select(m.GameExternal).where(m.GameExternal.game_id == game_id))
        a_chunks, hrag_layers, hrag_info = hrag_mod.prepare(
            variant, game=game, ext=ext, question=standalone, chunks=res.chunks,
            v0_tokens=sum(generation.fragment_cost(c) for c in used0), embed=embed, assets=hrag_assets,
            use_bgg=(hrag is not None) or bool(plan is not None and plan.meta_facts))   # product: BGG only for box-fact questions
    ans = generation.answer(router, standalone, a_chunks, lang, req.settings.model_dump(),
                            mode=a_mode, known_terms=memory, no_translate_docs=same_lang,
                            doc_rank=ordering.document_ranks(db, game_id), sequence=is_seq_q,
                            coverage=coverage, step_chunk_ids=sel.seed_ids, embed=embed, game_title=game.title,
                            hrag=hrag_layers)
    simplified = False
    if (get_settings().TWO_STAGE_ANSWER if two_stage is None else two_stage) and not ans.refusal and not is_dispute:
        new = simplify.simplify(router, ans, qlang, memory)          # None -> the stage-1 answer stays
        if new:
            ans.answer, simplified = new, True
            ans.prompt_version = f"{ans.prompt_version}+{simplify.PROMPT_VERSION}"
    generation_s = time.perf_counter() - t0
    ext_sources = ([S.ExternalSource(**x) for x in hrag_mod.external_sources(ext, ans.answer)]
                   if hrag_info and hrag_info.get("bgg") and not ans.refusal else [])
    cont = None
    if is_seq and not ans.refusal and not ans.parse_failed:     # code, not the model: a quiet "read more" link
        shown = set(ans.used_chunk_ids)
        cont = sections.continuation_v2(db, [c for c in res.chunks if c.id in shown], standalone)

    titles = {}
    if ans.citations:
        titles = {d.id: d.title for d in db.scalars(
            select(m.Document).where(m.Document.id.in_({c.document_id for c in ans.citations})))}
    cits = [S.Citation(document_id=c.document_id, page=c.page, quote=c.quote, quote_display=_display_quote(c.quote), verified=c.verified,
                       page_match=c.page_match, chunk_id=c.chunk_id, kind=_kind(c.chunk_id), quote_translation=c.quote_translation,
                       translation_checked=c.translation_checked,
                       expansion_title=(titles.get(c.document_id) if c.document_id != game.base_document_id else None))
            for c in ans.citations]
    hint = build_hint(db, game_id, standalone, res, ans) if ans.refusal else None
    spans: list[S.CitationSpan] = []
    support: dict | None = None
    refine_info: dict | None = None
    if cits and not ans.refusal and not ans.parse_failed:        # offsets refer to the FINAL answer text
        try:
            def make_cit(chunk, window):                          # a context passage that backs an uncited rule sentence
                got = generation.check_citations([SimpleNamespace(doc=chunk.document_id, page=min(chunk.pages or [1]), quote=window)],
                                                 a_chunks)[0]
                if not got.verified:
                    return None
                if got.document_id not in titles:
                    d = db.get(m.Document, got.document_id)
                    titles[got.document_id] = d.title if d else ""
                return S.Citation(document_id=got.document_id, page=got.page, quote=got.quote, quote_display=_display_quote(got.quote),
                                  verified=True, page_match=got.page_match, chunk_id=got.chunk_id, kind=_kind(got.chunk_id),
                                  expansion_title=(titles.get(got.document_id) if got.document_id != game.base_document_id else None))

            def translate_new(newc):                              # passages in another language than the answer need a translation
                trs = quote_translation.translate_quotes(router, router.model_for(generation.ROLE), [c.quote for c in newc],
                                                         generation.lang_name(qlang), memory)
                out = []
                for c, tr in zip(newc, trs):
                    qt, chk = quote_translation.finalize(c.quote, tr, skip=False, memory=memory)
                    out.append(c.model_copy(update={"quote_translation": qt, "translation_checked": chk}) if qt else None)
                return out

            rf = cite_refine.refine(ans.answer, cits, qlang, embed, chunks=a_chunks, make_citation=make_cit,
                                    same_docs=same_lang, translate=translate_new,
                                    exclude=(lambda s: bool(hrag_mod._BGG_NAME.search(s))) if ext_sources else None)   # BGG sentences are not rules
            cits = list(rf.citations)                              # numbered by the first appearance of the marker in the text
            spans = [S.CitationSpan(**sp.to_dict()) for sp in rf.alignment.spans]
            refine_info = cite_refine.info(rf)
            try:
                support = cite_align.support_scores(ans.answer, rf.alignment, cits, embed=embed)     # debug only, not in the API response
            except Exception:  # noqa: BLE001
                support = None
        except Exception:  # noqa: BLE001  (encoder unavailable etc.: the answer is shown without markers)
            spans = []
    notes = _term_notes(db, game, ans, a_chunks, cits, qlang, router, memory) if get_settings().TERM_NOTES else []
    auto_docs = [S.AutoDocument(document_id=i, title=t) for i, t in sel.auto_documents]

    mode = "dispute" if is_dispute else "general" if is_general else ("term" if is_term or sel.is_terms else None)     # API: terms overview is a "term" mode
    dispute_v = S.DisputeVerdict(**ans.dispute) if is_dispute and ans.dispute else None
    timings = S.Timings(total_s=0.0, rewrite_s=rewrite_s, retrieval_s=retrieval_s, generation_s=generation_s)
    timings.total_s = max(time.perf_counter() - t_start, (rewrite_s or 0) + retrieval_s + generation_s)
    timings = S.Timings(**{k: (round(v, 3) if v is not None else None) for k, v in timings.model_dump().items()})
    continues = (S.Continues(pages=cont.pages, document_id=cont.document_id, page=cont.page,
                             section_title=cont.section_title, kind=cont.kind,
                             label=sections.more_label(qlang, cont.section_title, cont.pages)) if cont else None)
    touch_conversation(conv, req.question)
    db.add(m.Message(conversation_id=conv.id, role=m.MessageRole.user, text=req.question, lang=lang,
                     answer_json={"understood_as": understood} if understood else None))
    msg = m.Message(conversation_id=conv.id, role=m.MessageRole.assistant, text=ans.answer, lang=lang,
                    answer_json={"citations": [c.model_dump() for c in cits], "refusal": ans.refusal,
                                 "continues": continues.model_dump() if continues else None,
                                 "citation_spans": [x.model_dump() for x in spans], "support": support,
                                 "term_notes": [x.model_dump() for x in notes],
                                 **(refine_info or {}),
                                 "sources_external": [x.model_dump() for x in ext_sources],
                                 "auto_documents": [x.model_dump() for x in auto_docs],
                                 "understood_as": understood, "hint": hint.model_dump() if hint else None, "parse_failed": ans.parse_failed,
                                 "prompt_version": ans.prompt_version, "simplified": simplified,
                                 "mode": mode, **({"dispute": dispute_v.model_dump()} if dispute_v else {}), "planner": plan_info, "coverage": ans.coverage, "inventory": ans.inventory, "lang_check": ans.lang_check, "origterms": ans.origterms, "foreign": ans.foreign, **({"critic": ans.critic} if ans.critic is not None else {}), "truncation": ans.truncation, "truncation_signals": ans.truncation_signals, "terms": [{**t, "lang": qlang} for t in ans.terms],
                                 "timings": timings.model_dump(),
                                 **({"hrag": hrag_info} if hrag_info is not None else {}),
                                 **({"plan": ans.plan} if hrag_layers is not None else {})},
                    model=ans.model, provider=ans.provider, fallback_used=ans.fallback_used,
                    latency_s=timings.total_s, tokens_json=ans.tokens)
    db.add(msg)
    db.commit()
    return S.AskResponse(answer=ans.answer, lang=lang, refusal=ans.refusal, citations=cits, understood_as=understood,
                         hint=hint, continues=continues, citation_spans=spans, term_notes=notes, auto_documents=auto_docs, sources_external=ext_sources, simplified=simplified, mode=mode, dispute=dispute_v, model=ans.model, provider=ans.provider, fallback_used=ans.fallback_used,
                         latency_s=timings.total_s, timings=timings, tokens=S.TokenUsage(**ans.tokens), message_id=msg.id,
                         conversation_id=conv.id)


def add_feedback(db: Session, message_id: int, value: int, comment: str | None) -> None:
    if db.get(m.Message, message_id) is None:
        raise MessageNotFound(message_id)
    db.add(m.Feedback(message_id=message_id, value=value, comment=comment))
    db.commit()


_GLOSSARY: dict[tuple, list[dict]] = {}


def _glossary(db: Session, document_id: str, methods: set[str]) -> list[dict]:
    """The rulebook's dictionary entries (term_notes.glossary), cached per document and chunk set."""
    from ..understanding.gamemodel import chunk_order
    from . import term_notes
    rows = db.scalars(select(m.Chunk).where(m.Chunk.document_id == document_id,
                                            m.Chunk.method.in_(methods or {"structural"}))).all()
    key = (document_id, tuple(sorted(methods)), len(rows), sum(len(r.text) for r in rows))
    if key not in _GLOSSARY:
        _GLOSSARY[key] = term_notes.glossary(sorted(rows, key=chunk_order))
    return _GLOSSARY[key]


def _translate_notes(db: Session, notes: list, qlang: str, router, memory) -> list:
    """Rule sentences of the notes from documents in another language get a translation into the answer language:
    one batched call, the same code check as quote translations (qa/quote_translation.finalize); a failed or rejected
    translation leaves the note with the original only."""
    if router is None:
        return notes
    ids = {n.document_id for n in notes if n.sentence and n.document_id}
    langs = {d.id: d.language for d in db.scalars(select(m.Document).where(m.Document.id.in_(ids)))} if ids else {}
    todo = [n for n in notes if n.sentence and langs.get(n.document_id) not in (None, "unknown", qlang)]
    if not todo:
        return notes
    trs = quote_translation.translate_quotes(router, router.model_for(generation.ROLE), [n.sentence for n in todo],
                                             generation.lang_name(qlang), memory)
    for n, tr in zip(todo, trs):
        qt, chk = quote_translation.finalize(n.sentence, tr, skip=False, memory=memory)
        if qt and chk:
            n.sentence_translation = qt
    return notes


def note_sources(db: Session, game: m.Game, docs: set[str], methods: set[str]):
    """What term notes are built from (no LLM): (game-model key concepts, `more` = other passages of the rules with a
    term, the rulebook's dictionary entries). Shared by chat answers and content cards (content/term_marks.py)."""
    from . import term_notes
    concepts = None
    if game.base_document_id:          # concept roles are Ukrainian: shown for uk answers only (term_notes.build)
        from ..understanding import store as ustore
        row = ustore.best_game_model(db, game.id, game.base_document_id, ustore.LANG)
        concepts = ((row.json or {}).get("game_model") or {}).get("key_concepts") if row else None
    docs = set(docs) | ({game.base_document_id} if game.base_document_id else set())

    def more(original: str):
        """Other passages of the same rules with the term (its definition is often outside the answer's context)."""
        words = term_notes._WORD.findall(original)
        if not docs or not methods or not words:
            return []
        key = term_notes.stem(max(words, key=len))        # any case form: "маніяком" finds "Маніяк."
        q = select(m.Chunk).where(m.Chunk.document_id.in_(docs), m.Chunk.method.in_(methods),
                                  m.Chunk.text.ilike("%" + key.replace("\\", "\\\\").replace("%", "\\%")
                                                     .replace("_", "\\_") + "%", escape="\\"))
        return db.scalars(q.limit(60)).all()
    entries = _glossary(db, game.base_document_id, methods) if game.base_document_id else []
    return concepts, more, entries


def _term_notes(db: Session, game: m.Game, ans, a_chunks, cits, qlang: str, router=None, memory=None) -> list[S.TermNote]:
    """(i) notes for the game terms of the answer (qa/term_notes.py, no LLM): translated terms, game-model key concepts
    and the rulebook's own dictionary entries; [] on refusals / any problem."""
    if ans.refusal or ans.parse_failed:
        return []
    try:
        from . import term_notes
        cited = {c.chunk_id for c in cits if getattr(c, "chunk_id", None)}
        docs = {c.document_id for c in a_chunks}
        ids = [c.id for c in a_chunks]
        methods = set(db.scalars(select(m.Chunk.method).where(m.Chunk.id.in_(ids)).distinct())) if ids else set()
        concepts, more, entries = note_sources(db, game, docs, methods)
        notes = [S.TermNote(**n) for n in term_notes.build(ans.answer, ans.terms or [], a_chunks, cited, concepts, more,
                                                           entries, qlang)]
        return _translate_notes(db, notes, qlang, router, memory)
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger("rulesapp").exception("term notes failed")
        return []
