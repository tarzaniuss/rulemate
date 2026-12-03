"""Conversation history of the signed-in user (owner key "user:<id>", DECISIONS 35). A guest's current conversation
is reachable by id (header X-Client-Id), but guests get no history lists. Strict ownership: other/absent key -> 404."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models as m
from .. import schemas_api as S
from ..db import get_session
from ..deps import game_access, get_client_key

router = APIRouter(prefix="/api", tags=["conversations"])
LIST_LIMIT = 50


def _own(db: Session, conversation_id: int, client_key: str | None) -> m.Conversation:
    c = db.get(m.Conversation, conversation_id)
    if c is None or client_key is None or c.client_id != client_key or c.deleted_at is not None:
        raise HTTPException(404, "conversation not found")
    return c


def _last_questions(db: Session, ids: list[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = db.execute(select(m.Message.conversation_id, m.Message.text).where(
        m.Message.conversation_id.in_(ids), m.Message.role == m.MessageRole.user).order_by(m.Message.id))
    return {cid: t for cid, t in rows}          # later rows overwrite earlier ones


def _counts(db: Session, ids: list[int]) -> dict[int, int]:
    if not ids:
        return {}
    return dict(db.execute(select(m.Message.conversation_id, func.count()).where(
        m.Message.conversation_id.in_(ids)).group_by(m.Message.conversation_id)).all())


def _signed_in(client_key: str | None) -> bool:
    return bool(client_key and client_key.startswith("user:"))


def _owned_query(client_key: str):
    return (select(m.Conversation).where(m.Conversation.client_id == client_key, m.Conversation.deleted_at.is_(None))
            .order_by(m.Conversation.updated_at.desc(), m.Conversation.id.desc()))


@router.get("/games/{game_id}/conversations", dependencies=[Depends(game_access)], response_model=list[S.ConversationSummary])
def list_game_conversations(game_id: int, db: Session = Depends(get_session), client_key=Depends(get_client_key)):
    if not _signed_in(client_key):
        return []
    convs = list(db.scalars(_owned_query(client_key).where(m.Conversation.game_id == game_id).limit(LIST_LIMIT)))
    ids = [c.id for c in convs]
    last, cnt = _last_questions(db, ids), _counts(db, ids)
    return [S.ConversationSummary(id=c.id, title=c.title, updated_at=c.updated_at, message_count=cnt.get(c.id, 0),
                                  last_question=last.get(c.id)) for c in convs]


@router.get("/conversations", response_model=list[S.RecentConversation])
def recent_conversations(limit: int = 10, db: Session = Depends(get_session), client_key=Depends(get_client_key)):
    if not _signed_in(client_key):
        return []
    limit = max(1, min(limit, LIST_LIMIT))
    convs = list(db.scalars(_owned_query(client_key).limit(limit)))
    last = _last_questions(db, [c.id for c in convs])
    return [S.RecentConversation(id=c.id, game_id=c.game_id, game_title=c.game.title, title=c.title,
                                 last_question=last.get(c.id), updated_at=c.updated_at) for c in convs]


def _ask_payload(msg: m.Message, conv: m.Conversation) -> S.AskResponse:
    a = msg.answer_json or {}
    tk = msg.tokens_json or {}
    timings = S.Timings(**a["timings"]) if a.get("timings") else None
    return S.AskResponse(
        answer=msg.text, lang=msg.lang or "en", refusal=bool(a.get("refusal")),
        citations=[S.Citation(**x) for x in a.get("citations") or []],
        understood_as=a.get("understood_as"),
        hint=S.Hint(**a["hint"]) if a.get("hint") else None,
        continues=S.Continues(**a["continues"]) if a.get("continues") else None,
        citation_spans=[S.CitationSpan(**x) for x in a.get("citation_spans") or []],
        term_notes=[S.TermNote(**x) for x in a.get("term_notes") or []],
        auto_documents=[S.AutoDocument(**x) for x in a.get("auto_documents") or []],
        sources_external=[S.ExternalSource(**x) for x in a.get("sources_external") or []],
        simplified=bool(a.get("simplified")), mode=a.get("mode"),
        dispute=S.DisputeVerdict(**a["dispute"]) if a.get("dispute") else None,
        model=msg.model or "", provider=msg.provider or "", fallback_used=bool(msg.fallback_used),
        latency_s=msg.latency_s or 0.0, timings=timings,
        tokens=S.TokenUsage(prompt=tk.get("prompt", 0), completion=tk.get("completion", 0)),
        message_id=msg.id, conversation_id=conv.id)


def _web_payload(msg: m.Message, conv: m.Conversation) -> S.WebAnswerResponse:
    from ..webfallback.service import NOTICE
    a = msg.answer_json or {}
    tk = msg.tokens_json or {}
    lang = msg.lang or "en"
    refusal = bool(a.get("refusal"))
    return S.WebAnswerResponse(
        answer=msg.text, lang=lang, refusal=refusal, sources=[S.WebSource(**x) for x in a.get("sources") or []],
        notice=NOTICE.get(lang, NOTICE["en"]), reason=a.get("reason") if refusal else None,
        weak=bool(a.get("weak")), cached=bool(a.get("cached")), credits_used=a.get("credits_used") or 0,
        model=msg.model or "", provider=msg.provider or "", fallback_used=bool(msg.fallback_used),
        timings=S.Timings(**a["timings"]) if a.get("timings") else None,
        tokens=S.TokenUsage(prompt=tk.get("prompt", 0), completion=tk.get("completion", 0)),
        message_id=msg.id, conversation_id=conv.id)


def _message(msg: m.Message, conv: m.Conversation) -> S.ConversationMessage:
    a = msg.answer_json or {}
    out = S.ConversationMessage(id=msg.id, role=msg.role.value, text=msg.text, lang=msg.lang, created_at=msg.created_at)
    if msg.role == m.MessageRole.user:
        out.understood_as = a.get("understood_as")
    elif a.get("web"):
        out.web_answer, out.web_for = _web_payload(msg, conv), a.get("web_for")
    else:
        out.answer = _ask_payload(msg, conv)
    return out


@router.get("/conversations/{conversation_id}", response_model=S.ConversationDetail)
def get_conversation(conversation_id: int, db: Session = Depends(get_session), client_key=Depends(get_client_key)):
    c = _own(db, conversation_id, client_key)
    return S.ConversationDetail(id=c.id, game_id=c.game_id, title=c.title,
                                messages=[_message(x, c) for x in c.messages])


@router.patch("/conversations/{conversation_id}", response_model=S.ConversationSummary)
def rename_conversation(conversation_id: int, body: S.ConversationRename, db: Session = Depends(get_session),
                        client_key=Depends(get_client_key)):
    c = _own(db, conversation_id, client_key)
    title = " ".join(body.title.split())
    if not title:
        raise HTTPException(422, "title is empty")
    c.title = title
    db.commit()
    last, cnt = _last_questions(db, [c.id]), _counts(db, [c.id])
    return S.ConversationSummary(id=c.id, title=c.title, updated_at=c.updated_at, message_count=cnt.get(c.id, 0),
                                 last_question=last.get(c.id))


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: int, db: Session = Depends(get_session), client_key=Depends(get_client_key)):
    c = _own(db, conversation_id, client_key)
    c.deleted_at = datetime.now(timezone.utc)
    db.commit()
