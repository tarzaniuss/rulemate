"""Job handler `classify` (S1.5b): classify the unclassified documents of a game, one by one.

Params: {"document_ids": [str], "base_document_id": str|None, "base_title": str|None}.
Idempotent: documents that already have `classified_by` are skipped (the result is remembered forever).
Stops with an error when the LLM quota is exhausted (remaining documents stay unclassified = `unknown`).
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy.orm import sessionmaker

from .. import models as m
from ..db import get_engine
from .classify import classify_document
from .roles import role_for_kind

if TYPE_CHECKING:
    from ..jobs.worker import JobContext


def classify_handler(ctx: JobContext) -> None:
    from ..deps import get_router
    ids = list(ctx.params.get("document_ids") or [])
    base_id, base_title = ctx.params.get("base_document_id"), ctx.params.get("base_title")
    factory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    router = get_router()
    done = 0
    for i, doc_id in enumerate(ids):
        ctx.report(int(100 * i / max(len(ids), 1)), f"classify {doc_id} ({i + 1}/{len(ids)})")
        with factory() as db:
            doc = db.get(m.Document, doc_id)
            if doc is None or doc.classified_by:
                continue
            res = classify_document(db, doc, router, base_api_id=base_id, base_title=base_title)
            if res.persisted and ctx.game_id:
                gd = db.get(m.GameDocument, (ctx.game_id, doc_id))
                if gd is not None:
                    gd.role = role_for_kind(res.kind, is_base=(doc_id == base_id))
                    db.commit()
            if res.quota:
                raise RuntimeError(f"LLM quota exhausted at {doc_id}: {res.error}; "
                                   f"{len(ids) - i} documents left unclassified")
            done += 1
    ctx.report(100, f"classified {done}")
