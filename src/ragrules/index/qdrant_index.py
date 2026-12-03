"""Qdrant LOCAL-mode index (no server): one collection per parser, path=data/qdrant_<parser>."""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np

from ragrules.schemas import Chunk

COLLECTION = "chunks"


def build_index(path: str | Path, chunks: list[Chunk], vectors: np.ndarray):
    from qdrant_client import QdrantClient, models
    path = Path(path)
    if path.exists():
        shutil.rmtree(path)
    client = QdrantClient(path=str(path))
    client.create_collection(COLLECTION, vectors_config=models.VectorParams(
        size=int(vectors.shape[1]), distance=models.Distance.COSINE))
    pts = [models.PointStruct(id=i, vector=vectors[i].tolist(),
                              payload={"chunk_id": c.id, "document_id": c.document_id, "pages": c.pages,
                                       "section_path": c.section_path})
           for i, c in enumerate(chunks)]
    for s in range(0, len(pts), 512):
        client.upsert(COLLECTION, points=pts[s:s + 512])
    return client


def open_index(path: str | Path, n_expected: int):
    """Reuse a finished index: returns the client if the collection exists with n_expected points, else None."""
    from qdrant_client import QdrantClient
    path = Path(path)
    if not path.exists():
        return None
    try:
        client = QdrantClient(path=str(path))
        if client.collection_exists(COLLECTION) and client.count(COLLECTION).count == n_expected:
            return client
        client.close()
    except Exception as e:  # noqa: BLE001
        if "already accessed" in str(e):
            raise RuntimeError(f"index {path} is in use by another process (run one P8 stage at a time)") from e
    return None
