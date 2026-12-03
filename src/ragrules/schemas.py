"""Data contracts shared by all pilot modules."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field, field_validator

DocKind = Literal["standalone", "expansion", "appendix", "standalone_compatible"]
Region = Literal["text", "title", "sidebar", "caption", "table", "picture", "header_footer", "figure"]
EdgeType = Literal["parent", "explicit_ref", "term_def", "exception_of", "expansion_modifies"]
QType = Literal["fact", "rule_exception", "cross_ref", "expansion", "unanswerable", "ukrainian"]


class Document(BaseModel):
    id: str
    game: str
    title: str
    kind: DocKind
    base_document_id: str | None = None
    language: str
    source_url: str
    sha256: str
    pages: int = Field(ge=0)


class Block(BaseModel):
    id: str
    document_id: str
    page: int = Field(ge=1)
    bbox: tuple[float, float, float, float]
    text: str
    region: Region
    header_level: int | None = None
    section_path: list[str] = []
    parser: str
    order: int

    @field_validator("bbox")
    @classmethod
    def _bbox_ordered(cls, v):
        x0, y0, x1, y1 = v
        if x1 < x0 or y1 < y0:
            raise ValueError("bbox must be (x0, y0, x1, y1) with x0<=x1, y0<=y1")
        return v


class Chunk(BaseModel):
    id: str
    document_id: str
    method: str
    block_ids: list[str]
    pages: list[int]
    section_path: list[str] = []
    text: str
    context: str | None = None


class Edge(BaseModel):
    src_chunk_id: str
    dst_chunk_id: str
    type: EdgeType
    source: Literal["rule", "llm"]
    evidence: str


class Evidence(BaseModel):
    document_id: str
    page: int = Field(ge=1)
    quote: str


class Question(BaseModel):
    id: str
    game: str
    text: str
    language: Literal["en", "uk", "pl"]
    qtype: QType
    evidence: list[Evidence] = []
    reference_answer: str
    author: Literal["human", "llm_draft", "llm_verified"]
    paired_with: str | None = None
    source_url: str | None = None  # e.g. BoardGameGeek thread for real player questions
    scope: list[str] | None = None  # document_ids the answer is searched in (game + chosen add-ons)
    source_thread_id: str | None = None  # forum experiment: thread the question was taken from ("bgg:123", "se:456" or bare id); excluded from forum search


class RunResult(BaseModel):
    run_id: str
    config_hash: str
    question_id: str
    retrieved_chunk_ids: list[str]
    context_tokens: int
    answer: str | None = None
    judge: dict | None = None
    model: str | None = None
    provider: str | None = None
    tokens: dict = {}
    latency_s: float
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
