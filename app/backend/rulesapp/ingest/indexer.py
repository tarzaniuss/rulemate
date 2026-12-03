"""Stage 4 of `prepare_game`: bge-m3 dense embeddings -> Qdrant server, collection `app_chunks_<method>`.

Point id = uuid5(chunk id) -> upserts never duplicate. Points that already exist with the same text hash are
NOT re-encoded (presence is checked before encoding); only their `game_ids` payload is refreshed.
`encode` is injectable (tests); the default is a lazy per-process bge-m3 singleton (fp16 on GPU, else CPU).
"""
from __future__ import annotations

import hashlib
import logging
import uuid
from typing import Callable

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Chunk, GameDocument

log = logging.getLogger("rulesapp.ingest")

FIGDESC_METHOD = "figdesc"          # Chunk.method of figure descriptions; their points (payload kind="figure") share the text collection
COLLECTION_PREFIX = "app_chunks_"   # never touch pilot collections
DIM = 1024                          # bge-m3
BATCH = 64
_NS = uuid.UUID("6f1d3c52-0b0e-4f55-9a53-3f1c1d6a7b10")

Encoder = Callable[[list[str]], np.ndarray]
_default: dict = {}


def collection_name(method: str) -> str:
    return COLLECTION_PREFIX + method


def point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(_NS, chunk_id))


def text_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def device() -> str:
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:  # noqa: BLE001
        return "cpu"


def default_encoder() -> Encoder:
    """Lazy singleton: the model is loaded on first use, once per process."""
    if "enc" not in _default:
        from ragrules.embed.dense import MODEL_NAME, get_model
        dev = device()
        model = get_model(dev, MODEL_NAME, "float16")
        _default["device"] = dev

        def enc(texts: list[str]) -> np.ndarray:
            return model.encode(texts, batch_size=16, normalize_embeddings=True,
                                convert_to_numpy=True, show_progress_bar=False)
        _default["enc"] = enc
    return _default["enc"]


def get_encoder() -> Encoder:
    """Hook for tests (monkeypatch)."""
    return default_encoder()


def get_client():
    from qdrant_client import QdrantClient
    return QdrantClient(url=get_settings().QDRANT_URL)


def ensure_collection(client, name: str, dim: int = DIM) -> None:
    from qdrant_client import models
    if not client.collection_exists(name):
        client.create_collection(name, vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE))


def index_document(session: Session, doc_id: str, method: str, encode: Encoder | None = None,
                   client=None, collection: str | None = None) -> dict:
    """Index chunks of one document. Returns {"chunks", "encoded", "existing"}."""
    from qdrant_client import models
    chunks = list(session.scalars(select(Chunk).where(Chunk.document_id == doc_id, Chunk.method == method)
                                  .order_by(Chunk.id)))
    game_ids = sorted(session.scalars(select(GameDocument.game_id).where(GameDocument.document_id == doc_id)))
    client = client or get_client()
    name = collection or collection_name(method)
    ensure_collection(client, name)
    if not chunks:
        return {"chunks": 0, "encoded": 0, "existing": 0}
    pids = {c.id: point_id(c.id) for c in chunks}
    have: dict[str, str | None] = {}
    for s in range(0, len(chunks), 256):
        recs = client.retrieve(name, ids=[pids[c.id] for c in chunks[s:s + 256]], with_payload=["text_sha"],
                               with_vectors=False)
        have.update({str(r.id): (r.payload or {}).get("text_sha") for r in recs})
    todo = [c for c in chunks if have.get(pids[c.id]) != text_sha(c.text)]
    done = [c for c in chunks if have.get(pids[c.id]) == text_sha(c.text)]
    if todo:
        enc = encode or get_encoder()
        order = sorted(todo, key=lambda c: len(c.text))  # similar lengths per batch
        for s in range(0, len(order), BATCH):
            part = order[s:s + BATCH]
            v = np.asarray(enc([c.text for c in part]), dtype=np.float32)
            v = v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)
            client.upsert(name, points=[
                models.PointStruct(id=pids[c.id], vector=v[i].tolist(), payload={
                    "game_ids": game_ids, "document_id": doc_id, "chunk_id": c.id, "pages": list(c.pages),
                    "section_path": c.section_path, "text_sha": text_sha(c.text)})
                for i, c in enumerate(part)])
    if done:  # cheap payload refresh (a document may have been linked to another game)
        client.set_payload(name, payload={"game_ids": game_ids}, points=[pids[c.id] for c in done])
    # drop stale points of this document (chunks that no longer exist); figure descriptions (method "figdesc") live in the same
    # collection and are kept while their chunk exists (figdesc/store.py)
    keep = set(pids.values()) | {point_id(i) for i in session.scalars(select(Chunk.id).where(
        Chunk.document_id == doc_id, Chunk.method == FIGDESC_METHOD))}
    stale = []
    offset = None
    while True:
        pts, offset = client.scroll(name, scroll_filter=models.Filter(must=[models.FieldCondition(
            key="document_id", match=models.MatchValue(value=doc_id))]), limit=512, offset=offset,
            with_payload=False, with_vectors=False)
        stale += [str(p.id) for p in pts if str(p.id) not in keep]
        if offset is None:
            break
    if stale:
        client.delete(name, points_selector=models.PointIdsList(points=stale))
    return {"chunks": len(chunks), "encoded": len(todo), "existing": len(done)}
