"""LLM query planner: ONE small service-model call before retrieval that understands the question and plans the search.

Input: last <=3 Q/A pairs (clipped), the question, game title, languages of the game documents, the documents
(id, title, role). Output (validated strictly): standalone_question, type (general|setup|turn|term|terms_overview|specific),
term, queries (search queries in the language of the rules), documents (ids of the game named in the question).
It replaces the follow-up rewrite and the term bridge calls. Any failure -> `plan()` returns a PlanFailure and the
caller falls back to the old path (rewrite + embedding routing + term mode)."""
from __future__ import annotations

import hashlib
import json
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from typing import Sequence

from ragrules.llm.router import estimate_tokens

from . import generation

OPERATION = "app_planner"
ROLE = "service"
MAX_COMPLETION = 400                # 300 cut long Ukrainian replies (finish "length", runs/2026-11-21_dispute_detect)
MAX_REQUEST = 1500                  # request + completion <= 1.5k tokens (1.3k before the dispute field, 1.2k before meta_facts)
HISTORY_PAIRS = 3
Q_CLIP, A_CLIP, QUESTION_CLIP = 200, 250, 600
MAX_DOCS_LISTED = 12
TITLE_CLIP = 70
TYPES = ("general", "setup", "turn", "term", "terms_overview", "specific")
MAX_QUERIES, MAX_QUERY_CHARS, MAX_STANDALONE_CHARS, MAX_TERM_CHARS = 4, 160, 600, 80

SYSTEM = (
    "You plan the search for a board game rules chat. Read the conversation and the LAST question, then reply with "
    "ONE JSON object:\n"
    '{"standalone_question": str, "type": "general"|"setup"|"turn"|"term"|"terms_overview"|"specific", "dispute": bool, '
    '"term": str|null, "queries": [str], "documents": [str], "meta_facts": bool}\n'
    "- standalone_question: the last question made self-contained (copy the subject, game terms and numbers it "
    "depends on from the history, e.g. for \"what if...\", \"and...\", pronouns); if it is already clear alone, copy "
    "it unchanged. Same language as the last question. Never answer it.\n"
    "- type: general = overview of the whole game / how to play / how to win; setup = preparing the game; turn = what "
    "a player does on a turn / phases; term = asks what ONE named game word or component means; terms_overview = asks to explain the game's terms / glossary in general, no specific term named; specific = any other "
    "concrete rule question (numbers, conditions, \"can I\"). A question about which members of ONE kind of thing "
    "exist (which roles, characters, card types, buildings, actions...) is specific, not terms_overview: its queries "
    "name that kind (its list, its descriptions, how many of each).\n"
    "- term: for type term the game term in the user's wording, else null.\n"
    "- queries: 2-4 short search queries written in the language of the rules documents (translate the key terms "
    "if the question is in another language), together covering EVERY part of the question; for general: the goal "
    "of the game, setup, turn / actions, end of the game; for terms_overview: glossary, definitions of terms, key terms.\n"
    "- documents: ids from the list that the question names (e.g. an expansion by name), else [].\n"
    "- meta_facts: true only if the question asks for box facts (number of players, game length, age); else false.\n"
    "- dispute: true only if the last question describes a disagreement between players about a rule (who claims "
    "what, e.g. \"Anna says..., Bob says...\", \"my friend thinks..., I think...\") and wants to know who is right; "
    "else false. A plain \"can I ...?\" question is not a dispute.")


@dataclass
class Plan:
    standalone_question: str
    type: str
    term: str | None
    queries: list[str]
    documents: list[str] = field(default_factory=list)
    tokens: dict = field(default_factory=dict)      # {"prompt": n, "completion": n, "est_prompt": n}
    cached: bool = False
    meta_facts: bool = False        # the question asks for box facts (number of players, playing time, age), not for rules
    dispute: bool = False           # the question describes a disagreement between players (answered in the dispute mode)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["fallback"] = False
        return d


@dataclass
class PlanFailure:
    reason: str

    def to_dict(self) -> dict:
        return {"fallback": True, "reason": self.reason}


def _clip(s: str, n: int) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def build_messages(question: str, pairs: Sequence[tuple[str, str]], game_title: str, doc_langs: Sequence[str],
                   docs: Sequence[tuple[str, str, str]]) -> list[dict] | None:
    """Request messages within MAX_REQUEST - MAX_COMPLETION tokens: oldest history pairs are dropped first, then the
    document list is shortened; None if it still does not fit."""
    pairs, docs = list(pairs)[-HISTORY_PAIRS:], list(docs)[:MAX_DOCS_LISTED]
    langs = ", ".join(dict.fromkeys(l for l in doc_langs if l and l != "unknown")) or "unknown"
    while True:
        hist = "\n".join(f"Q: {_clip(q, Q_CLIP)}\nA: {_clip(a, A_CLIP)}" for q, a in pairs) or "(none)"
        dl = "\n".join(f"- {i} | {_clip(t, TITLE_CLIP)} | {r}" for i, t, r in docs) or "(none)"
        msgs = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"Game: {_clip(game_title, 80)}\nLanguage of the rules documents: {langs}\n"
                                            f"Documents (id | title | role):\n{dl}\n\nConversation history:\n{hist}\n\n"
                                            f"Last question: {_clip(question, QUESTION_CLIP)}"}]
        if estimate_tokens(msgs) + MAX_COMPLETION <= MAX_REQUEST:
            return msgs
        if pairs:
            pairs.pop(0)
        elif len(docs) > 3:
            docs.pop()
        else:
            return None


def parse(text: str, game_doc_ids: set[str]) -> Plan | None:
    """Strict validation; None on any violation."""
    try:
        j = json.loads(text)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(j, dict):
        return None
    sq, typ, term, qs, docs = (j.get(k) for k in ("standalone_question", "type", "term", "queries", "documents"))
    if not isinstance(sq, str) or not sq.strip() or len(sq) > MAX_STANDALONE_CHARS:
        return None
    if typ not in TYPES:
        return None
    if term is not None and (not isinstance(term, str) or len(term) > MAX_TERM_CHARS):
        return None
    term = " ".join(term.split()) if isinstance(term, str) and term.strip() else None
    if typ == "term" and not term:
        return None
    if typ != "term":
        term = None
    if not isinstance(qs, list) or not qs or not all(isinstance(x, str) for x in qs):
        return None
    queries, seen = [], set()
    for x in qs:
        x = " ".join(x.split())
        if not x or len(x) > MAX_QUERY_CHARS:
            return None
        if x.lower() not in seen:
            seen.add(x.lower())
            queries.append(x)
    if docs is None:
        docs = []
    if not isinstance(docs, list) or not all(isinstance(x, str) for x in docs):
        return None
    if any(x not in game_doc_ids for x in docs):
        return None                                  # an id outside the game: do not trust the whole plan
    return Plan(" ".join(sq.split()), typ, term, queries[:MAX_QUERIES], list(dict.fromkeys(docs)),
                meta_facts=j.get("meta_facts") is True, dispute=j.get("dispute") is True)


_LRU: "OrderedDict[str, Plan]" = OrderedDict()
LRU_SIZE = 256


def _key(msgs: list[dict]) -> str:
    return hashlib.sha256(json.dumps(msgs, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def plan(router, question: str, pairs: Sequence[tuple[str, str]], game_title: str, doc_langs: Sequence[str],
         docs: Sequence[tuple[str, str, str]]) -> Plan | PlanFailure:
    """One call (the router's disk cache and a small in-process LRU make reruns free); never raises."""
    msgs = build_messages(question, pairs, game_title, doc_langs, docs)
    if msgs is None:
        return PlanFailure("request_too_large")
    est = estimate_tokens(msgs)
    key = _key(msgs)
    hit = _LRU.get(key)
    if hit is not None:
        _LRU.move_to_end(key)
        return Plan(hit.standalone_question, hit.type, hit.term, list(hit.queries), list(hit.documents),
                    dict(hit.tokens, prompt=0, completion=0), True, hit.meta_facts, hit.dispute)
    try:
        r = router.complete(router.model_for(ROLE), msgs, MAX_COMPLETION, OPERATION, temperature=0,
                            reasoning_effort="low", response_format=generation.JSON_MODE)
    except Exception as e:  # noqa: BLE001  (limits exhausted, RequestTooLarge, transport errors)
        return PlanFailure(f"llm_error:{type(e).__name__}")
    p = parse(r.text, {i for i, _, _ in docs})
    if p is None:
        return PlanFailure("invalid_output")
    p.tokens = {"prompt": int(r.prompt_tokens or 0), "completion": int(r.completion_tokens or 0), "est_prompt": est}
    p.cached = bool(getattr(r, "cached", False))
    _LRU[key] = p
    while len(_LRU) > LRU_SIZE:
        _LRU.popitem(last=False)
    return p


def game_context(db, game) -> tuple[list[str], list[tuple[str, str, str]]]:
    """(languages of the game documents, [(document_id, title, role)]); failed / foreign / scan documents skipped."""
    from sqlalchemy import select
    from .. import models as m
    rows = db.execute(select(m.Document, m.GameDocument.role).join(
        m.GameDocument, m.GameDocument.document_id == m.Document.id)
        .where(m.GameDocument.game_id == game.id).order_by(m.Document.id)).all()
    rows = [(d, r) for d, r in rows if d.kind != m.DocKind.other_game
            and d.status not in (m.DocStatus.failed, m.DocStatus.unsupported_scan)]
    rows.sort(key=lambda x: (x[0].id != game.base_document_id, x[0].id))     # base first
    langs = list(dict.fromkeys(d.language for d, _ in rows if d.language and d.language != "unknown"))
    return langs, [(d.id, d.title, getattr(r, "value", str(r))) for d, r in rows]
