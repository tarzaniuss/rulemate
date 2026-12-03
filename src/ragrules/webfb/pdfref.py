"""Light rulebook reference for the research (any game, no GPU index): PDF pages -> chunks -> BM25 top-N -> reranker.
Used (a) as optional 'reference' context, (b) by the old-scheme replica, (c) by the executor to check web claims."""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from ragrules.forum.common import chunk_words
from ragrules.textnorm import normalize

GAME_FILES = {
    "Catan": ["catan", "catan-seafarers", "catan-5-6-player-extension"],
    "Dominion": ["dominion", "dominion-intrigue", "dominion-seaside", "dominion-alchemy"],
    "Pandemic": ["pandemic", "pandemic-on-the-brink"],
    "Carcassonne": ["carcassonne"],
    "Wingspan": ["wingspan", "wingspan-appendix", "wingspan-european-expansion"],
    "Scythe": ["scythe", "scythe-invaders-from-afar", "scythe-the-wind-gambit"],
    "Terraforming Mars": ["terraforming-mars", "terraforming-mars-prelude", "terraforming-mars-colonies",
                          "terraforming-mars-venus-next", "terraforming-mars-turmoil"],
    "Ark Nova": ["ark-nova"],
    "A Game of Thrones: The Board Game": ["a-game-of-thrones-the-board-game"],
}


def pdf_chunks(game: str, pdf_dir="data/pdfs", cache_dir="cache/webfb/pdf", words: int = 160) -> list[dict]:
    out = []
    for doc in GAME_FILES.get(game, []):
        pdf = Path(pdf_dir) / f"{doc}.pdf"
        cp = Path(cache_dir) / f"{doc}.json"
        if cp.exists():
            pages = json.loads(cp.read_text(encoding="utf-8"))
        elif pdf.exists():
            from pypdf import PdfReader
            pages = [(p.extract_text() or "") for p in PdfReader(str(pdf)).pages]
            cp.parent.mkdir(parents=True, exist_ok=True)
            cp.write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
        else:
            continue
        for i, t in enumerate(pages, 1):
            for k, ch in enumerate(chunk_words(re.sub(r"\s+", " ", t), words, 30)):
                out.append({"chunk_id": f"{doc}:p{i}:{k}", "document_id": doc, "page": i, "section_path": [], "text": ch})
    return out


def bm25_top(chunks: list[dict], query: str, n: int = 25, k1: float = 1.4, b: float = 0.75) -> list[dict]:
    toks = [normalize(c["text"]).split() for c in chunks]
    q = [w for w in normalize(query).split() if len(w) > 2]
    if not chunks or not q:
        return []
    N, avg = len(chunks), sum(map(len, toks)) / len(chunks)
    df = Counter(w for t in toks for w in set(t))
    sc = []
    for i, t in enumerate(toks):
        tf = Counter(t)
        s = 0.0
        for w in set(q):
            if tf[w]:
                idf = math.log(1 + (N - df[w] + 0.5) / (df[w] + 0.5))
                s += idf * tf[w] * (k1 + 1) / (tf[w] + k1 * (1 - b + b * len(t) / avg))
        sc.append(s)
    order = sorted(range(N), key=lambda i: -sc[i])[:n]
    return [chunks[i] for i in order if sc[i] > 0]


def pdf_reference(game: str, query: str, scorer, k: int = 3) -> tuple[list[dict], float | None]:
    """-> (top-k chunks by reranker score, best score). scorer(query, texts) -> logits."""
    cand = bm25_top(pdf_chunks(game), query, 25)
    if not cand:
        return [], None
    sc = scorer(query, [c["text"] for c in cand])
    order = sorted(range(len(cand)), key=lambda i: -sc[i])
    return [{**cand[i], "score": float(sc[i])} for i in order[:k]], float(sc[order[0]])
