"""Figure descriptions in the product storage: DB table `chunks` (method "figdesc") + the same Qdrant collection as the text chunks
(payload kind="figure"), embedded with the same bge-m3. Idempotent. Nothing here calls an LLM.

Chunk id = <document_id>:figdesc:p<page>r<k>. The understanding gate counts method == "structural" only, so figdesc chunks are outside
its coverage denominator (understanding/store.py); the description is self-contained and needs no context line."""
from __future__ import annotations

import re
from typing import Any, Callable

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from ..ingest import indexer
from . import describe as F

METHOD = indexer.FIGDESC_METHOD
KIND = "figure"


def is_figdesc_id(chunk_id: str | None) -> bool:
    return f":{METHOD}:" in (chunk_id or "")


def kind_of(chunk_id: str | None) -> str:
    """'figure' for a figure description chunk, else 'text'."""
    return KIND if is_figdesc_id(chunk_id) else "text"


def chunk_id(doc_id: str, page: int, k: int) -> str:
    return f"{doc_id}:{METHOD}:p{page}r{k}"


def keep_rows(rows: list[dict]) -> list[dict]:
    """Rows of the described regions that enter the index: kept by the check, no unverified numbers (roman numerals of sides
    excepted), no 'unclear' / 'uncertain' in the text (experiments/figure_descriptions.yaml, amendment_2 = variant B2)."""
    out = []
    for r in rows:
        if not r.get("keep") or r.get("error"):
            continue
        if not all(str(n).startswith("R") for n in r.get("unverified_numbers") or []):
            continue
        if re.search(r"(unclear|uncertain)", r.get("description") or "", re.I):
            continue
        out.append(r)
    return out


def _est_tokens(text: str) -> int:
    from ragrules.chunking.structural import est_tokens
    return est_tokens(text)


def upsert_chunks(db: Session, doc_id: str, rows: list[dict]) -> dict:
    """Insert (or refresh when the text changed) one chunk per row. Row: {id, page, bbox, title, description}.
    Re-running with the same rows changes nothing."""
    have = {c.id: c for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc_id, m.Chunk.method == METHOD))}
    added = updated = 0
    for r in rows:
        page = int(r["page"])
        cid = r["id"] if str(r.get("id", "")).startswith(f"{doc_id}:{METHOD}:") else chunk_id(doc_id, page, int(r["k"]))
        text = F.chunk_text(page, r["description"])
        bbox = {str(page): [list(r["bbox"])]} if r.get("bbox") else None
        c = have.get(cid)
        if c is None:
            db.add(m.Chunk(id=cid, document_id=doc_id, method=METHOD, pages=[page], section_path=r.get("title") or None,
                           text=text, tokens=_est_tokens(text), bbox=bbox))
            have[cid] = None  # a repeated id in the same batch is not added twice
            added += 1
        elif c.text != text:
            c.text, c.tokens, c.bbox, c.section_path = text, _est_tokens(text), bbox, r.get("title") or None
            updated += 1
    db.commit()
    return {"added": added, "updated": updated, "total": len(have)}


def index_chunks(db: Session, doc_id: str, encode: Callable[[list[str]], Any] | None = None, client=None) -> dict:
    """Embed the figdesc chunks of the document and upsert them into the text collection. Points whose text did not change are
    not re-encoded; `game_ids` is refreshed for all."""
    from qdrant_client import models
    chunks = list(db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc_id, m.Chunk.method == METHOD).order_by(m.Chunk.id)))
    if not chunks:
        return {"chunks": 0, "encoded": 0}
    game_ids = sorted(db.scalars(select(m.GameDocument.game_id).where(m.GameDocument.document_id == doc_id)))
    client = client or indexer.get_client()
    name = indexer.collection_name("structural")
    indexer.ensure_collection(client, name)
    pids = {c.id: indexer.point_id(c.id) for c in chunks}
    have: dict[str, str | None] = {}
    for s in range(0, len(chunks), 256):
        recs = client.retrieve(name, ids=[pids[c.id] for c in chunks[s:s + 256]], with_payload=["text_sha"], with_vectors=False)
        have.update({str(r.id): (r.payload or {}).get("text_sha") for r in recs})
    todo = [c for c in chunks if have.get(pids[c.id]) != indexer.text_sha(c.text)]
    done = [c for c in chunks if have.get(pids[c.id]) == indexer.text_sha(c.text)]
    if todo:
        enc = encode or indexer.get_encoder()
        for s in range(0, len(todo), indexer.BATCH):
            part = todo[s:s + indexer.BATCH]
            v = np.asarray(enc([c.text for c in part]), dtype=np.float32)
            v = v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)
            client.upsert(name, points=[models.PointStruct(id=pids[c.id], vector=v[i].tolist(), payload={
                "game_ids": game_ids, "document_id": doc_id, "chunk_id": c.id, "pages": list(c.pages),
                "section_path": c.section_path, "text_sha": indexer.text_sha(c.text), "kind": KIND})
                for i, c in enumerate(part)])
    if done:
        client.set_payload(name, payload={"game_ids": game_ids}, points=[pids[c.id] for c in done])
    return {"chunks": len(chunks), "encoded": len(todo)}


def count_chunks(db: Session, doc_id: str) -> int:
    return len(list(db.scalars(select(m.Chunk.id).where(m.Chunk.document_id == doc_id, m.Chunk.method == METHOD))))
