"""ORM models for SPEC section 8. Enum values mirror schemas_api Literals (stored as VARCHAR + CHECK)."""
from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON, CheckConstraint, DateTime, Enum, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")


class _S(str, enum.Enum):
    pass


class GameStatus(_S):
    new = "new"
    preparing = "preparing"
    ready = "ready"
    failed = "failed"


class ExternalStatus(_S):
    auto = "auto"
    confirmed = "confirmed"
    rejected = "rejected"
    review = "review"


class DocKind(_S):
    standalone = "standalone"
    expansion = "expansion"
    appendix = "appendix"
    standalone_compatible = "standalone_compatible"
    unknown = "unknown"
    other_game = "other_game"


class DocRole(_S):
    base = "base"
    expansion = "expansion"
    appendix = "appendix"
    compatible = "compatible"
    unknown = "unknown"


class DocStatus(_S):
    new = "new"
    preparing = "preparing"
    ready = "ready"
    failed = "failed"
    unsupported_scan = "unsupported_scan"


class JobType(_S):
    prepare_game = "prepare_game"
    classify = "classify"
    content = "content"


class JobState(_S):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class ContentKind(_S):
    overview = "overview"
    checklist = "checklist"
    quiz = "quiz"
    profile = "profile"


class MessageRole(_S):
    user = "user"
    assistant = "assistant"


def _enum(e: type[enum.Enum], name: str) -> Enum:
    return Enum(e, name=name, native_enum=False, length=32, create_constraint=True,
                values_callable=lambda x: [m.value for m in x])


def _now():
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class Game(Base):
    __tablename__ = "games"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(200), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    status: Mapped[GameStatus] = mapped_column(_enum(GameStatus, "game_status"), default=GameStatus.new)
    base_document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    profile_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = _now()
    # common library (visible to everyone) or a private game, visible only to the users in user_games (DECISIONS 35)
    is_public: Mapped[bool] = mapped_column(default=True, server_default="true")
    # own cover (games/covers.py): None = automatic (BGG, else page 1 of an uploaded PDF); "page:N" = page N of the
    # base PDF; "upload:<file>" = an image the user uploaded (DATA_DIR/covers/<game_id>/<file>)
    cover: Mapped[str | None] = mapped_column(String(120))

    base_document: Mapped[Document | None] = relationship(foreign_keys=[base_document_id])
    game_documents: Mapped[list[GameDocument]] = relationship(
        back_populates="game", cascade="all, delete-orphan", passive_deletes=True)
    documents: Mapped[list[Document]] = relationship(
        secondary="game_documents", viewonly=True, back_populates="games")
    jobs: Mapped[list[Job]] = relationship(back_populates="game", cascade="all, delete-orphan", passive_deletes=True)
    contents: Mapped[list[Content]] = relationship(
        back_populates="game", cascade="all, delete-orphan", passive_deletes=True)
    conversations: Mapped[list[Conversation]] = relationship(
        back_populates="game", cascade="all, delete-orphan", passive_deletes=True)


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # = rule-book.org api id
    title: Mapped[str] = mapped_column(String(500))
    kind: Mapped[DocKind] = mapped_column(_enum(DocKind, "doc_kind"), default=DocKind.unknown)
    base_document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))
    language: Mapped[str | None] = mapped_column(String(16))
    source_url: Mapped[str | None] = mapped_column(Text)
    sha256: Mapped[str | None] = mapped_column(String(64))
    pages: Mapped[int | None] = mapped_column(Integer)
    is_scan: Mapped[bool] = mapped_column(default=False)
    status: Mapped[DocStatus] = mapped_column(_enum(DocStatus, "doc_status"), default=DocStatus.new)
    classified_by: Mapped[str | None] = mapped_column(String(100))  # model:<id> | seed:pilot | user
    evidence_ok: Mapped[bool | None] = mapped_column()
    evidence_quote: Mapped[str | None] = mapped_column(Text)

    game_documents: Mapped[list[GameDocument]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True)
    games: Mapped[list[Game]] = relationship(
        secondary="game_documents", viewonly=True, back_populates="documents")
    chunks: Mapped[list[Chunk]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True)
    corrections: Mapped[list[Correction]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True)


class GameDocument(Base):
    __tablename__ = "game_documents"
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[DocRole] = mapped_column(_enum(DocRole, "doc_role"), default=DocRole.unknown)

    game: Mapped[Game] = relationship(back_populates="game_documents")
    document: Mapped[Document] = relationship(back_populates="game_documents")

    __table_args__ = (Index("ix_game_documents_document_id", "document_id"),)


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    method: Mapped[str] = mapped_column(String(64))
    pages: Mapped[list[int]] = mapped_column(JSONType)
    section_path: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    tokens: Mapped[int] = mapped_column(Integer, default=0)
    bbox: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)  # {"<page>": [[x0,y0,x1,y1],..]} PDF points

    document: Mapped[Document] = relationship(back_populates="chunks")

    __table_args__ = (Index("ix_chunks_document_method", "document_id", "method"),)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    type: Mapped[JobType] = mapped_column(_enum(JobType, "job_type"))
    game_id: Mapped[int | None] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    params_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    status: Mapped[JobState] = mapped_column(_enum(JobState, "job_state"), default=JobState.queued)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    step: Mapped[str | None] = mapped_column(String(200))
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    game: Mapped[Game | None] = relationship(back_populates="jobs")

    __table_args__ = (
        CheckConstraint("progress >= 0 AND progress <= 100", name="ck_jobs_progress"),
        Index("ix_jobs_game_status", "game_id", "status"),
    )


class Content(Base):
    __tablename__ = "content"
    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    kind: Mapped[ContentKind] = mapped_column(_enum(ContentKind, "content_kind"))
    cache_key: Mapped[str] = mapped_column(String(128), unique=True)
    lang: Mapped[str] = mapped_column(String(8))
    json: Mapped[dict[str, Any]] = mapped_column(JSONType)
    model: Mapped[str | None] = mapped_column(String(100))
    provider: Mapped[str | None] = mapped_column(String(50))
    prompt_version: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = _now()

    game: Mapped[Game] = relationship(back_populates="contents")

    __table_args__ = (Index("ix_content_game_kind", "game_id", "kind"),)


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    documents_key: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = _now()
    # owner key: "user:<id>" for a signed-in user, else the anonymous X-Client-Id (uuid); NULL = legacy
    client_id: Mapped[str | None] = mapped_column(String(36))
    title: Mapped[str | None] = mapped_column(String(120))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    game: Mapped[Game] = relationship(back_populates="conversations")
    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", passive_deletes=True,
        order_by="Message.id")

    __table_args__ = (Index("ix_conversations_game", "game_id"),
                      Index("ix_conversations_client", "client_id", "updated_at"))


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    role: Mapped[MessageRole] = mapped_column(_enum(MessageRole, "message_role"))
    text: Mapped[str] = mapped_column(Text)
    lang: Mapped[str | None] = mapped_column(String(8))
    answer_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    model: Mapped[str | None] = mapped_column(String(100))
    provider: Mapped[str | None] = mapped_column(String(50))
    fallback_used: Mapped[bool] = mapped_column(default=False)
    latency_s: Mapped[float | None] = mapped_column(Float)
    tokens_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = _now()

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
    feedback: Mapped[list[Feedback]] = relationship(
        back_populates="message", cascade="all, delete-orphan", passive_deletes=True)

    __table_args__ = (Index("ix_messages_conversation", "conversation_id"),)


class Feedback(Base):
    __tablename__ = "feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    value: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()

    message: Mapped[Message] = relationship(back_populates="feedback")

    __table_args__ = (
        CheckConstraint("value IN (1, -1)", name="ck_feedback_value"),
        Index("ix_feedback_message", "message_id"),
    )


class Correction(Base):
    __tablename__ = "corrections"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    field: Mapped[str] = mapped_column(String(64))
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()

    document: Mapped[Document] = relationship(back_populates="corrections")


class WebCredit(Base):
    """Tavily credits spent per calendar month (UTC, 'YYYY-MM'). Incremented BEFORE the request (reservation)."""
    __tablename__ = "web_credits"
    month: Mapped[str] = mapped_column(String(7), primary_key=True)
    used: Mapped[int] = mapped_column(Integer, default=0)


class WebClientUsage(Base):
    """Web answers per client (hash of IP + user-agent) per day (UTC, 'YYYY-MM-DD')."""
    __tablename__ = "web_client_usage"
    day: Mapped[str] = mapped_column(String(10), primary_key=True)
    client: Mapped[str] = mapped_column(String(64), primary_key=True)
    used: Mapped[int] = mapped_column(Integer, default=0)


class WebAnswerCache(Base):
    """Cached web answers by sha256(normalized question | game | lang); TTL checked on read."""
    __tablename__ = "web_answer_cache"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    lang: Mapped[str] = mapped_column(String(8))
    json: Mapped[dict[str, Any]] = mapped_column(JSONType)
    created_at: Mapped[datetime] = _now()

    __table_args__ = (Index("ix_web_answer_cache_game", "game_id"),)


class GameExternal(Base):
    """BoardGameGeek match of a library game (URLs only, never image bytes). Shown in the API only for auto/confirmed."""
    __tablename__ = "game_external"
    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), unique=True)
    bgg_id: Mapped[int | None] = mapped_column(Integer)
    bgg_name: Mapped[str | None] = mapped_column(String(300))
    year: Mapped[int | None] = mapped_column(Integer)
    min_players: Mapped[int | None] = mapped_column(Integer)
    max_players: Mapped[int | None] = mapped_column(Integer)
    playing_time: Mapped[int | None] = mapped_column(Integer)
    min_age: Mapped[int | None] = mapped_column(Integer)
    thumbnail_url: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(String(2000))
    status: Mapped[ExternalStatus] = mapped_column(_enum(ExternalStatus, "external_status"),
                                                   default=ExternalStatus.review)
    confidence: Mapped[float | None] = mapped_column(Float)
    signals: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    game: Mapped[Game] = relationship()


class ChunkContext(Base):
    """Understanding layer, stage 1: a 1-2 sentence navigation context of a chunk (understanding/contexts.py). Only validated
    contexts are stored. One row per (chunk, language, prompt version); older prompt versions stay as a fallback."""
    __tablename__ = "chunk_context"
    id: Mapped[int] = mapped_column(primary_key=True)
    chunk_id: Mapped[str] = mapped_column(ForeignKey("chunks.id", ondelete="CASCADE"))
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    lang: Mapped[str] = mapped_column(String(8))
    text: Mapped[str] = mapped_column(Text)
    support: Mapped[float | None] = mapped_column(Float)
    prompt_version: Mapped[str] = mapped_column(String(50))
    model: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = _now()

    __table_args__ = (UniqueConstraint("chunk_id", "lang", "prompt_version", name="uq_chunk_context"),
                      Index("ix_chunk_context_doc", "document_id", "lang", "prompt_version"))


class GameModel(Base):
    """Understanding layer, stage 2: the per-game game model of the base document (understanding/gamemodel.py).
    json = {game_model, section_summaries, verification, reduce_inputs}; units = retrieval units (list). status
    'complete' | 'incomplete' (quality gate, understanding/store.py); a complete row is never replaced by an incomplete one."""
    __tablename__ = "game_model"
    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    lang: Mapped[str] = mapped_column(String(8))
    prompt_version: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(16))
    json: Mapped[dict[str, Any]] = mapped_column(JSONType)
    units: Mapped[list[dict[str, Any]]] = mapped_column(JSONType)
    quality: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    model: Mapped[str | None] = mapped_column(String(100))
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (UniqueConstraint("game_id", "document_id", "lang", "prompt_version", name="uq_game_model"),
                      Index("ix_game_model_game", "game_id", "lang"))


# ---------------------------------------------------------------- accounts (DECISIONS 35)
class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)     # stored lower-case
    name: Mapped[str] = mapped_column(String(80))
    password_hash: Mapped[str] = mapped_column(String(200))          # scrypt$n$r$p$salt$hash (users/security.py)
    is_admin: Mapped[bool] = mapped_column(default=False, server_default="false")
    created_at: Mapped[datetime] = _now()


class UserSession(Base):
    """A signed-in browser. Only the sha256 of the cookie token is stored."""
    __tablename__ = "user_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = _now()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()
    __table_args__ = (Index("ix_user_sessions_user", "user_id"),)


class UserGame(Base):
    """A private game on a user's shelf (public games need no row)."""
    __tablename__ = "user_games"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), primary_key=True)
    added_at: Mapped[datetime] = _now()


class UserState(Base):
    """Per-user JSON values kept in the browser too: "settings", "quiz:<game_id>", "selected:<game_id>"."""
    __tablename__ = "user_state"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    json: Mapped[Any] = mapped_column(JSONType)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
