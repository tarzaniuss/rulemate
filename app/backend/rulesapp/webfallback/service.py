"""POST /games/{id}/ask-web: web search for a question the rulebook did not answer. Pure functions over a Session + injected
router / deps factory (tests: fakes). Order: cache -> client slot -> credits (reserved per Tavily call) -> pipeline -> persist."""
from __future__ import annotations

import hashlib
import re
import time
from datetime import timedelta
from types import SimpleNamespace
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from .. import schemas_api as S
from ..config import get_settings
from ..qa import service as qa_service
from ..qa.service import BadDocuments, ConversationNotFound, GameNotFound, MessageNotFound  # noqa: F401
from . import guard, limits
from .limits import ClientLimit, CreditsExhausted, WebLimitError  # noqa: F401
from .runtime import FINAL_CFG

MIN_CREDITS_TO_START = 2           # the final scheme needs two searches

NOTICE = {
    "uk": "Неофіційна відповідь із вебу, а не з правил гри. Вона може бути неточною: перевірте за джерелами нижче.",
    "en": "Unofficial answer from the web, not from the rulebook of the game. It may be inaccurate: check the sources below.",
}
NO_ANSWER = {
    "uk": "В інтернеті не знайшов відповіді на це питання щодо цієї гри.",
    "en": "I could not find an answer to this question about this game on the web.",
}
OFF_TOPIC = {
    "uk": "Це питання не стосується цієї гри, тому я не шукав його в інтернеті. Запитайте про правила, компоненти чи доповнення гри.",
    "en": "This question is not about this game, so I did not search the web for it. Ask about the game's rules, components or expansions.",
}


class WebUnavailable(Exception):
    """Tavily / BGG / Stack Exchange / the model failed: nothing is retried, no extra credits are spent."""


def normalize_question(q: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", (q or "").lower()).split())


def cache_key(question: str, game_id: int, lang: str) -> str:
    return hashlib.sha256(f"{normalize_question(question)}|{game_id}|{lang}".encode()).hexdigest()


def web_lang(question: str) -> str:
    from ragrules.corpus.inspect import detect_language
    lang = detect_language(question)
    if lang == "unknown":
        lang = "uk" if re.search(r"[Ѐ-ӿ]", question) else "en"
    return lang


def _kind(domain: str) -> str:
    if domain == "boardgamegeek.com" or domain.endswith(".boardgamegeek.com"):
        return "bgg"
    if domain == "boardgames.stackexchange.com":
        return "se"
    return "web"


def status(db: Session, client: str | None) -> S.WebFallbackStatus:
    s = get_settings()
    if not s.WEB_FALLBACK_ENABLED:
        return S.WebFallbackStatus(enabled=False, mode=s.WEB_FALLBACK_MODE)
    left = max(0, s.WEB_FALLBACK_MONTHLY_CREDITS - limits.credits_used())
    mine = (max(0, s.WEB_FALLBACK_DAILY_PER_CLIENT - limits.client_used(client)) if client
            else s.WEB_FALLBACK_DAILY_PER_CLIENT)
    return S.WebFallbackStatus(enabled=True, mode=s.WEB_FALLBACK_MODE, credits_left_month=left, per_client_left=mine)


def _from_record(rec: dict, lang: str) -> dict:
    best = rec["result"]
    a = best["answer"]
    st = a["status"]
    refusal = st in ("no_answer", "parse_error") or not (a.get("answer") or "").strip()
    seen, sources = set(), []
    for x in sorted(a.get("sources") or [], key=lambda x: not x.get("verified")):
        url = x.get("url") or ""
        if refusal or not url.startswith(("http://", "https://")) or url in seen:
            continue
        seen.add(url)
        dom = urlparse(url).netloc.lower().removeprefix("www.")
        ver = bool(x.get("verified"))
        sources.append({"title": (x.get("title") or dom)[:300], "url": url, "domain": dom, "kind": _kind(dom),
                        "verified": ver, "quote_found": ver, "quote": (x.get("quote") or "").strip()[:300] or None,
                        "source_type": guard.source_type(dom)})
    reason = None
    if refusal:
        reason = "not_found"
    elif a.get("answers_question") is False:       # the answer addresses a neighbouring question: not shown, not cached
        refusal, reason, sources = True, "not_found", []
    weak = refusal or st == "partial" or not any(x["verified"] for x in sources)
    pc, ex, rw = rec.get("answer_tokens_pc", {}), rec.get("expand_tokens", {}), rec.get("rewrite_tokens", {})
    return {"answer": NO_ANSWER.get(lang, NO_ANSWER["en"]) if refusal else a["answer"].strip(), "refusal": refusal,
            "sources": sources, "weak": weak, "reason": reason, "model": a.get("model") or "", "provider": a.get("provider") or "",
            "fallback_used": bool(a.get("fallback_used")),
            "tokens": {"prompt": pc.get("prompt", 0) + ex.get("prompt", 0) + rw.get("prompt", 0),
                       "completion": pc.get("completion", 0) + ex.get("completion", 0) + rw.get("completion", 0)},
            "generation_s": float(a.get("latency_s") or 0.0)}


def _cached(db: Session, key: str) -> dict | None:
    row = db.get(m.WebAnswerCache, key)
    if row is None:
        return None
    ttl = timedelta(days=get_settings().WEB_FALLBACK_CACHE_DAYS)
    if limits.now_utc() - row.created_at > ttl:
        return None
    return dict(row.json)


def ask_web(db: Session, router, game_id: int, req: S.WebAskRequest, *, client: str, deps_factory,
            rerank=None, client_key: str | None = None) -> S.WebAnswerResponse:
    t_start = time.perf_counter()
    s = get_settings()
    game = db.get(m.Game, game_id)
    if game is None:
        raise GameNotFound(game_id)
    in_game = set(db.scalars(select(m.GameDocument.document_id).where(m.GameDocument.game_id == game_id)))
    bad = [d for d in req.document_ids if d not in in_game]
    if bad:
        raise BadDocuments(bad)
    ref = None
    if req.message_id is not None:
        ref = db.get(m.Message, req.message_id)
        if (ref is None or ref.conversation.game_id != game_id or ref.conversation.deleted_at is not None
                or not qa_service.owns(ref.conversation, client_key)):
            raise MessageNotFound(req.message_id)
        if req.conversation_id is not None and req.conversation_id != ref.conversation_id:
            raise ConversationNotFound(req.conversation_id)
    lang = web_lang(req.question)
    key = cache_key(req.question, game_id, lang)

    # Cheap topic filter first (no network, no credits); it also stops old cached answers to off-topic questions.
    if not guard.about_this_game(router, game.title, req.question):
        payload = {"answer": OFF_TOPIC.get(lang, OFF_TOPIC["en"]), "refusal": True, "sources": [], "weak": True,
                   "reason": "off_topic", "model": "", "provider": "", "fallback_used": False,
                   "tokens": {"prompt": 0, "completion": 0}, "generation_s": 0.0}
        cached = False
    else:
        payload = _cached(db, key)
        cached = payload is not None
    credits_used = 0
    if payload is None:
        if s.WEB_FALLBACK_MONTHLY_CREDITS - limits.credits_used() < MIN_CREDITS_TO_START:
            raise CreditsExhausted("monthly credit limit reached")
        limits.reserve_client(client, s.WEB_FALLBACK_DAILY_PER_CLIENT)
        rc = limits.RequestCredits(s.WEB_FALLBACK_MONTHLY_CREDITS, s.WEB_FALLBACK_MAX_CREDITS_PER_REQUEST)
        try:
            from ragrules.webfb.pipeline import run_question
            deps = deps_factory(router, rc, rerank)
            q = SimpleNamespace(id="web", game=game.title, language=lang, text=req.question)
            rec = run_question(deps, FINAL_CFG, q)
            payload = _from_record(rec, lang)
        except WebLimitError:
            limits.release_client(client)
            raise
        except Exception as e:  # noqa: BLE001  (network, Tavily stop codes, router exhausted ...)
            limits.release_client(client)
            raise WebUnavailable(type(e).__name__) from e
        credits_used = rc.spent
        if not payload["refusal"]:
            db.merge(m.WebAnswerCache(key=key, game_id=game_id, lang=lang, json=payload, created_at=limits.now_utc()))

    total = time.perf_counter() - t_start
    tokens = {"prompt": 0, "completion": 0} if cached else payload["tokens"]
    gen = round(payload.get("generation_s", 0.0), 3) if not cached else None
    timings = S.Timings(total_s=round(total, 3), generation_s=gen or None)
    conv = ref.conversation if ref is not None else qa_service._conversation(
        db, game_id, req.conversation_id, ",".join(sorted(set(req.document_ids))), client_key)
    qa_service.touch_conversation(conv, req.question)
    if ref is None:
        db.add(m.Message(conversation_id=conv.id, role=m.MessageRole.user, text=req.question, lang=lang,
                         answer_json={"web": True}))
    msg = m.Message(conversation_id=conv.id, role=m.MessageRole.assistant, text=payload["answer"], lang=lang,
                    answer_json={"web": True, "sources": payload["sources"], "label": "unofficial",
                                 "refusal": payload["refusal"], "reason": payload.get("reason"), "weak": payload["weak"], "cached": cached,
                                 "credits_used": credits_used, "web_for": req.message_id, "citations": [],
                                 "timings": timings.model_dump()},
                    model=payload["model"] or None, provider=payload["provider"] or None,
                    fallback_used=payload["fallback_used"], latency_s=timings.total_s, tokens_json=tokens)
    db.add(msg)
    db.commit()
    return S.WebAnswerResponse(
        answer=payload["answer"], lang=lang, refusal=payload["refusal"],
        sources=[S.WebSource(**x) for x in payload["sources"]], label="unofficial",
        notice=NOTICE.get(lang, NOTICE["en"]), reason=payload.get("reason") if payload["refusal"] else None, weak=payload["weak"], cached=cached, credits_used=credits_used,
        model=payload["model"], provider=payload["provider"], fallback_used=payload["fallback_used"], timings=timings,
        tokens=S.TokenUsage(**tokens), message_id=msg.id, conversation_id=conv.id)
