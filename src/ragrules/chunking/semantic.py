"""Semantic chunking. Parameters are FIXED IN ADVANCE (not tuned on questions):
  model        sentence-transformers/all-MiniLM-L6-v2 (CPU, small), cosine on L2-normalised vectors
  percentile   90  : a boundary goes between sentences i and i+1 when 1-cos(e_i, e_i+1) is above the
                     90th percentile of all adjacent distances of the document
  min_tokens   100 : no similarity boundary before the chunk reaches this size
  max_tokens   400 : forced boundary (at a sentence end) before the chunk would exceed this size
Sentences: chunking.sentences.block_sentences (reading order by (page, order)). A sentence longer than
max_tokens is cut at word boundaries. No section_path. Ids: <doc>:semantic:<i>.
`embed_fn(list[str]) -> ndarray` can be injected (tests); default loads the model on `device`.
"""
from __future__ import annotations

import numpy as np

from ragrules.chunking.sentences import Sentence, block_sentences
from ragrules.chunking.structural import est_tokens
from ragrules.schemas import Block, Chunk

DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
PERCENTILE = 90
MIN_TOKENS = 100
MAX_TOKENS = 400
_MODELS: dict = {}


def make_embed_fn(model: str = DEFAULT_MODEL, device: str = "cpu", batch_size: int = 64):
    from sentence_transformers import SentenceTransformer
    key = (model, device)
    if key not in _MODELS:
        _MODELS[key] = SentenceTransformer(model, device=device)
    m = _MODELS[key]
    return lambda texts: m.encode(texts, batch_size=batch_size, normalize_embeddings=True,
                                  show_progress_bar=False)


def _split_long(s: Sentence, max_tokens: int) -> list[Sentence]:
    if est_tokens(s.text) <= max_tokens:
        return [s]
    w = s.text.split()
    step = max(1, int(max_tokens * 0.75))
    return [Sentence(" ".join(w[i:i + step]), s.blocks) for i in range(0, len(w), step)]


def semantic_chunks(blocks: list[Block], percentile: float = PERCENTILE, min_tokens: int = MIN_TOKENS,
                    max_tokens: int = MAX_TOKENS, embed_fn=None, model: str = DEFAULT_MODEL,
                    device: str = "cpu", method: str = "semantic") -> list[Chunk]:
    sents = [p for s in block_sentences(blocks) for p in _split_long(s, max_tokens)]
    if not sents:
        return []
    doc = sents[0].blocks[0].document_id
    if len(sents) > 1:
        embed_fn = embed_fn or make_embed_fn(model, device)
        e = np.asarray(embed_fn([s.text for s in sents]), dtype=float)
        e = e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-12)
        dist = 1.0 - np.sum(e[:-1] * e[1:], axis=1)
        thr = float(np.percentile(dist, percentile))
    else:
        dist, thr = np.array([]), 0.0
    chunks: list[Chunk] = []
    cur: list[Sentence] = []
    cur_tok = 0

    def flush():
        nonlocal cur, cur_tok
        if not cur:
            return
        ids: list[str] = []
        pages: set[int] = set()
        for s in cur:
            for b in s.blocks:
                if b.id not in ids:
                    ids.append(b.id)
                pages.add(b.page)
        chunks.append(Chunk(id=f"{doc}:{method}:{len(chunks)}", document_id=doc, method=method, block_ids=ids,
                            pages=sorted(pages), section_path=[], text=" ".join(s.text for s in cur)))
        cur, cur_tok = [], 0

    for i, s in enumerate(sents):
        n = est_tokens(s.text)
        if cur and (cur_tok + n > max_tokens or (cur_tok >= min_tokens and dist[i - 1] > thr)):
            flush()
        cur.append(s)
        cur_tok += n
    flush()
    return chunks
