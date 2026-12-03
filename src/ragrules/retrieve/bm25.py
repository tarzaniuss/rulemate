"""BM25 over chunks (bm25s, in memory). Simple EN/UK tokenisation: NFKC, lower-case, unicode word characters
(letters/digits; apostrophes dropped), no stemming and no stop-word list. Parameters are fixed (bm25s defaults:
k1=1.5, b=0.75, method 'lucene'). IDF is computed over all indexed chunks (not per question scope); a question's
scope is applied as a mask on the scores."""
from __future__ import annotations

import re
import unicodedata

import numpy as np

_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_APOS = re.compile(r"[’'`ʼ]")


def tokenize(text: str) -> list[str]:
    t = unicodedata.normalize("NFKC", text).lower()
    t = _APOS.sub("", t)
    return _WORD.findall(t)


class BM25Index:
    def __init__(self, chunk_ids: list[str], doc_ids: list[str], texts: list[str]):
        import bm25s
        self.chunk_ids = list(chunk_ids)
        self.doc_ids = np.asarray(doc_ids)
        self.ret = bm25s.BM25()          # k1=1.5, b=0.75, method="lucene" (library defaults, fixed)
        self.ret.index([tokenize(t) or ["_empty_"] for t in texts], show_progress=False)

    def scores(self, query: str) -> np.ndarray:
        toks = [t for t in tokenize(query) if t in self.ret.vocab_dict]
        if not toks:
            return np.zeros(len(self.chunk_ids), dtype=np.float32)
        return np.asarray(self.ret.get_scores(toks), dtype=np.float32)

    def search(self, query: str, doc_ids: list[str], k: int = 30) -> list[tuple[str, float]]:
        """Top-k (chunk_id, score) among chunks of doc_ids; chunks with score 0 are not returned."""
        s = self.scores(query)
        s = np.where(np.isin(self.doc_ids, list(doc_ids)), s, -1.0)
        order = np.lexsort((np.arange(len(s)), -s))[:k]     # ties: corpus order
        return [(self.chunk_ids[i], float(s[i])) for i in order if s[i] > 0]
