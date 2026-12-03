"""Dense retrieval with a document_id filter (Qdrant local) + the scope logic for variants A/B."""
from __future__ import annotations

from ragrules.schemas import Question

COLLECTION = "chunks"


def scope_docs(q: Question, mode: str, game_docs: dict[str, list[str]], doc_game: dict[str, str]) -> list[str]:
    """A: Question.scope (if None: documents named in the evidence; if none either: all docs of q.game).
    B: 'whole game' = every document of the game(s) of the A-scope documents (and q.game)."""
    a = list(q.scope) if q.scope else []
    if not a:
        a = list(dict.fromkeys(e.document_id for e in q.evidence))
    if mode == "A":
        return a or list(game_docs.get(q.game, []))
    if mode == "B":
        games = {doc_game[d] for d in a if d in doc_game} | {q.game}
        out: list[str] = []
        for g in sorted(games):
            out += game_docs.get(g, [])
        return list(dict.fromkeys(out + a))
    raise ValueError(mode)


def search(client, query_vec, doc_ids: list[str], k: int = 10) -> list[str]:
    """Chunk ids of the top-k hits (cosine), restricted to document_id in doc_ids."""
    from qdrant_client import models
    flt = models.Filter(must=[models.FieldCondition(key="document_id", match=models.MatchAny(any=list(doc_ids)))])
    res = client.query_points(COLLECTION, query=[float(x) for x in query_vec], query_filter=flt, limit=k,
                              with_payload=["chunk_id"])
    return [p.payload["chunk_id"] for p in res.points]
