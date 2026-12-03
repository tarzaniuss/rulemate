"""Retrieval service (SPEC 6.1 steps 1, 3, 4): scope -> question language -> dense (or hybrid / switch) first stage
(30 candidates) -> bge-reranker-v2-m3 -> whole chunks under a token budget (`select_by_tokens` of the pilot).
Used by /ask and by the S2.6 regression. Default mode is dense (DECISIONS 29); hybrid/switch exist for the regression.
embed / rerank / qdrant are injectable (tests); defaults are lazy per-process singletons (bge-m3, bge-reranker fp16).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Literal, Sequence

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ragrules.retrieve.budget import select_by_tokens, tok
from ragrules.retrieve.hybrid import RRF_K, hybrid_fuse

from ..ingest import indexer
from . import toc
from ..models import Chunk, DocKind, DocRole, Document, DocStatus, Game, GameDocument

Mode = Literal["dense", "hybrid", "switch"]
N_CAND = 30
RERANKER = "bge-reranker-v2-m3"
DEFAULT_METHOD = "structural"
ALWAYS_ROLES = (DocRole.base, DocRole.appendix)

# Minimum context share of a document that was deliberately selected (by the user or auto-selected by name / by the
# planner). Values are fixed from data: reports/system/context_slot_for_selected_docs.md.
GUARANTEE_SELECTED = True
SLOT_CHUNKS = 2            # a selected document gets at least this many of its best reranked chunks ...
SLOT_SHARE = 0.2           # ... but not more than this share of the budget (the first chunk is always allowed)
SLOT_FLOOR_GAP = 9.0       # sanity floor: chunk score >= best candidate score - this gap (reranker logits)

Embed = Callable[[list[str]], np.ndarray]
Rerank = Callable[[str, list[str]], list[float]]
_rr: dict = {}
_bm25: dict = {}


@dataclass
class RetrievedChunk:
    id: str
    document_id: str
    pages: list[int]
    section_path: str | None
    text: str
    rerank_score: float | None
    tokens: int


@dataclass
class RetrievalResult:
    chunks: list[RetrievedChunk]           # selected under the budget, in rank order
    lang: str                              # question language (lingua ISO 639-1 or 'unknown')
    scope: list[str]                       # document ids searched
    mode: str                              # effective first stage: 'dense' | 'hybrid' (switch is resolved)
    candidates: list[RetrievedChunk] = field(default_factory=list)   # all reranked candidates (for S2.5 hints)


def scope_for(session: Session, game_id: int, selected_ids: Sequence[str] = ()) -> list[str]:
    """SPEC 6.1.1: base + appendices always; expansions / compatible standalones / unknown only if selected.
    Documents of another game, failed ones and scans are never searched; ids outside the game are ignored."""
    game = session.get(Game, game_id)
    if game is None:
        raise KeyError(f"game {game_id} not found")
    sel = set(selected_ids)
    rows = session.execute(
        select(GameDocument.document_id, GameDocument.role, Document.kind, Document.status)
        .join(Document, Document.id == GameDocument.document_id)
        .where(GameDocument.game_id == game_id).order_by(GameDocument.document_id)).all()
    out = []
    has_base = any(r == DocRole.base or d == game.base_document_id for d, r, _, _ in rows)
    if not has_base and rows:   # a game must never have an empty scope: the first usable document is the base
        usable = [d for d, _, k, s in rows if k != DocKind.other_game
                  and s not in (DocStatus.failed, DocStatus.unsupported_scan)]
        fallback = usable[0] if usable else None
    else:
        fallback = None
    for doc_id, role, kind, status in rows:
        if kind == DocKind.other_game or status in (DocStatus.failed, DocStatus.unsupported_scan):
            continue
        if (role in ALWAYS_ROLES or doc_id == game.base_document_id or doc_id == fallback
                or doc_id in sel):
            out.append(doc_id)
    return out


def guaranteed_ids(base_id: str | None, document_ids: Sequence[str], scope: Sequence[str]) -> list[str]:
    """Documents that were deliberately selected (by the user, by name in the question or by the planner) and are
    searched. The base game is never listed: it is always searched and is what the others must not starve."""
    return [d for d in dict.fromkeys(document_ids) if d in scope and d != base_id]


def _base_of(session, game_id: int) -> str | None:
    get = getattr(session, "get", None)                 # test doubles may have no .get
    game = get(Game, game_id) if get is not None else None
    return getattr(game, "base_document_id", None)


FIGDESC_KIND = "figdesc"          # Chunk.method of figure descriptions (figdesc/store.py); chunk id = <doc>:figdesc:p<N>r<K>


def is_figdesc(c) -> bool:
    return f":{FIGDESC_KIND}:" in str(getattr(c, "id", c))


def figdesc_pool(cands: Sequence[RetrievedChunk], budget: int, guaranteed: Sequence[str] = ()) -> list[RetrievedChunk]:
    """B2 rule (experiments/figure_descriptions.yaml, amendment_2): the text chunks are selected as usual; the lowest score of
    the kept text chunks is the bar for figure descriptions; at most Settings.FIGDESC_MAX_IN_CONTEXT of those that reach it
    (best score first) join the pool and then compete with the text chunks by rank under the same budget.
    Returns the candidates without the figdesc chunks that cannot enter. No figdesc candidate -> `cands` unchanged."""
    cands = list(cands)
    if not any(is_figdesc(c) for c in cands):
        return cands
    from ..config import get_settings
    cap = max(0, int(get_settings().FIGDESC_MAX_IN_CONTEXT))
    text = [c for c in cands if not is_figdesc(c)]
    scores = [c.rerank_score for c in select_with_slots(text, budget, guaranteed) if c.rerank_score is not None]
    bar = min(scores) if scores else None
    figs = [c for c in cands if is_figdesc(c) and bar is not None and c.rerank_score is not None and c.rerank_score >= bar]
    figs = sorted(figs, key=lambda c: -c.rerank_score)[:cap]
    keep = {c.id for c in text} | {c.id for c in figs}
    return [c for c in cands if c.id in keep]


def select_with_slots(cands: Sequence[RetrievedChunk], budget: int, guaranteed: Sequence[str] = (), *,
                      n_chunks: int | None = None, share: float | None = None, gap: float | None = None
                      ) -> list[RetrievedChunk]:
    """`select_by_tokens` plus a minimum share for deliberately selected documents (`guaranteed` = their ids).
    1. normal selection by rank under the budget; 2. every guaranteed document that holds fewer than `n_chunks` of the
    selected chunks gets its best reranked chunks up to `n_chunks`, if their score is within `gap` of the best candidate
    (sanity floor: irrelevant text is not forced in) and the document's chunks stay within `share` of the budget (the
    first chunk is always allowed); 3. the reserved chunks are taken first and the rest of the budget is filled by rank
    again, so the total never exceeds the budget and the other documents only give up their lowest ranked chunks.
    Result in rank order. Without guaranteed documents / with the flag off = select_by_tokens."""
    n_chunks = SLOT_CHUNKS if n_chunks is None else n_chunks
    share = SLOT_SHARE if share is None else share
    gap = SLOT_FLOOR_GAP if gap is None else gap
    cands = figdesc_pool(cands, budget, guaranteed)      # figure descriptions: at most N, above the text bar (no-op without them)
    sel, _ = select_by_tokens(cands, budget)
    if not (GUARANTEE_SELECTED and guaranteed and cands):
        return sel
    best = max((c.rerank_score for c in cands if c.rerank_score is not None), default=None)
    have = {c.id for c in sel}
    reserved: list[RetrievedChunk] = []
    for doc in dict.fromkeys(guaranteed):
        mine = [c for c in sel if c.document_id == doc]
        n, used = len(mine), sum(tok(c) for c in mine)
        for c in cands:                                    # rank order = best reranked first
            if n >= n_chunks:
                break
            if c.document_id != doc or c.id in have:
                continue
            if best is not None and (c.rerank_score is None or c.rerank_score < best - gap):
                continue                                   # below the sanity floor
            if n and used + tok(c) > share * budget:
                continue
            reserved.append(c)
            have.add(c.id)
            n += 1
            used += tok(c)
    if not reserved:
        return sel
    keep = {c.id for c in reserved}
    rest, _ = select_by_tokens([c for c in cands if c.id not in keep], budget - sum(tok(c) for c in reserved),
                               min_one=False)
    keep |= {c.id for c in rest}
    return [c for c in cands if c.id in keep]


def slot_first(chunks: Sequence, guaranteed: Sequence[str], budget: int, cost=None) -> list:
    """Later stages (section completion, anchor merge) fill the budget in their own priority order and may push out
    the chunks of a selected document. This returns `chunks` with the slot chunks of every guaranteed document (its
    first SLOT_CHUNKS chunks in the given order, within SLOT_SHARE of `budget`, the first one always) moved to the
    front; the order of the rest is kept. Flag off / nothing guaranteed: unchanged."""
    chunks = list(chunks)
    if not (GUARANTEE_SELECTED and guaranteed and chunks):
        return chunks
    cost = cost or (lambda c: c.tokens)
    front: list = []
    for doc in dict.fromkeys(guaranteed):
        n, spent = 0, 0
        for c in chunks:
            if n >= SLOT_CHUNKS:
                break
            if c.document_id != doc:
                continue
            if n and spent + cost(c) > SLOT_SHARE * budget:
                continue
            front.append(c)
            n += 1
            spent += cost(c)
    ids = {c.id for c in front}
    return front + [c for c in chunks if c.id not in ids]


def default_rerank() -> Rerank:
    """Lazy singleton, as in the pilot (fp16 on cuda, batch 16)."""
    if "rr" not in _rr:
        from ragrules.retrieve.rerank import Reranker
        _rr["rr"] = Reranker(RERANKER, indexer.device(), batch_size=16)
    return _rr["rr"].score


def _bm25_for(session: Session, game_id: int, method: str):
    """BM25 over ALL chunks of the game's documents (IDF as in the pilot: whole indexed set, scope applied as a
    mask). Cached per process, keyed by the chunk-id set."""
    from ragrules.retrieve.bm25 import BM25Index
    rows = session.execute(
        select(Chunk.id, Chunk.document_id, Chunk.text).join(GameDocument, GameDocument.document_id == Chunk.document_id)
        .where(GameDocument.game_id == game_id, Chunk.method == method).order_by(Chunk.id)).all()
    key = (game_id, method, hash(tuple(r[0] for r in rows)))
    if key not in _bm25:
        _bm25.clear()
        _bm25[key] = BM25Index([r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows])
    return _bm25[key]


def _dense_ids(client, collection: str, qvec, docs: list[str], k: int) -> list[str]:
    from qdrant_client import models
    if not client.collection_exists(collection):   # nothing indexed yet
        return []
    flt = models.Filter(must=[models.FieldCondition(key="document_id", match=models.MatchAny(any=list(docs)))])
    res = client.query_points(collection, query=[float(x) for x in qvec], query_filter=flt, limit=k,
                              with_payload=["chunk_id"])
    return [p.payload["chunk_id"] for p in res.points]


def retrieve(session: Session, game_id: int, document_ids: Sequence[str], question: str, *,
             embed: Embed | None = None, rerank: Rerank | None = None, qdrant=None, mode: Mode = "dense",
             budget_tokens: int = 2500, method: str = DEFAULT_METHOD, collection: str | None = None,
             scope: list[str] | None = None, n_candidates: int = N_CAND) -> RetrievalResult:
    """`document_ids` = documents selected by the user; `scope` (optional) overrides scope_for (e.g. S2.5 hints)."""
    from ragrules.corpus.inspect import detect_language
    from ragrules.eval.e2_rule import switch_indexing
    docs = list(scope) if scope is not None else scope_for(session, game_id, document_ids)
    lang = detect_language(question)
    if mode not in ("dense", "hybrid", "switch"):
        raise ValueError(mode)
    eff = mode
    if mode == "switch":
        langs = [session.get(Document, d).language or "unknown" for d in docs]
        eff = switch_indexing(lang, langs)
    if not docs:
        return RetrievalResult([], lang, docs, eff)
    embed = embed or indexer.get_encoder()
    client = qdrant or indexer.get_client()
    name = collection or indexer.collection_name(method)
    qvec = np.asarray(embed([question]), dtype=np.float32)[0]
    qvec = qvec / max(float(np.linalg.norm(qvec)), 1e-12)
    ids = _dense_ids(client, name, qvec, docs, n_candidates)
    if eff == "hybrid":
        bm = [i for i, _ in _bm25_for(session, game_id, method).search(question, docs, k=n_candidates)]
        ids = [i for i, _ in hybrid_fuse(ids, bm, RRF_K, n_candidates)]
    if not ids:
        return RetrievalResult([], lang, docs, eff)
    by_id = {c.id: c for c in session.scalars(select(Chunk).where(Chunk.id.in_(ids)))}
    ids = [i for i in ids if i in by_id and not toc.is_toc_chunk(by_id[i].text)]     # contents / index pages carry no rules
    if not ids:
        return RetrievalResult([], lang, docs, eff)
    texts = [by_id[i].text for i in ids]
    sc = (rerank or default_rerank())(question, texts)
    order = sorted(range(len(ids)), key=lambda i: (-sc[i], i))
    cands = [RetrievedChunk(by_id[ids[i]].id, by_id[ids[i]].document_id, list(by_id[ids[i]].pages),
                            by_id[ids[i]].section_path, by_id[ids[i]].text, float(sc[i]), by_id[ids[i]].tokens)
             for i in order]
    guar = guaranteed_ids(_base_of(session, game_id), document_ids, docs)
    cands = figdesc_pool(cands, budget_tokens, guar)
    sel = select_with_slots(cands, budget_tokens, guar)
    return RetrievalResult(sel, lang, docs, eff, cands)


def rrf_merge(lists: Sequence[Sequence[str]], k: int = RRF_K, n: int = N_CAND) -> list[str]:
    """Reciprocal rank fusion of several ranked id lists; ties by first appearance."""
    score: dict[str, float] = {}
    for lst in lists:
        for r, i in enumerate(lst):
            score[i] = score.get(i, 0.0) + 1.0 / (k + r + 1)
    order = {i: p for p, i in enumerate(dict.fromkeys(i for lst in lists for i in lst))}
    return sorted(score, key=lambda i: (-score[i], order[i]))[:n]


def retrieve_multi(session: Session, game_id: int, document_ids: Sequence[str], question: str,
                   dense_queries: Sequence[str], rerank_queries: Sequence[str], *,
                   embed: Embed | None = None, rerank: Rerank | None = None, qdrant=None,
                   budget_tokens: int = 2500, method: str = DEFAULT_METHOD, collection: str | None = None,
                   scope: list[str] | None = None, n_candidates: int = N_CAND) -> RetrievalResult:
    """Term mode: dense search for every query, RRF-merge to `n_candidates`, rerank each candidate with every
    rerank query (score = max), whole chunks under the same token budget in descending score."""
    from ragrules.corpus.inspect import detect_language
    docs = list(scope) if scope is not None else scope_for(session, game_id, document_ids)
    lang = detect_language(question)
    if not docs:
        return RetrievalResult([], lang, docs, "dense")
    embed = embed or indexer.get_encoder()
    client = qdrant or indexer.get_client()
    name = collection or indexer.collection_name(method)
    vecs = np.asarray(embed(list(dense_queries)), dtype=np.float32)
    lists = []
    for v in vecs:
        v = v / max(float(np.linalg.norm(v)), 1e-12)
        lists.append(_dense_ids(client, name, v, docs, n_candidates))
    ids = rrf_merge(lists, RRF_K, n_candidates)
    if not ids:
        return RetrievalResult([], lang, docs, "dense")
    by_id = {c.id: c for c in session.scalars(select(Chunk).where(Chunk.id.in_(ids)))}
    ids = [i for i in ids if i in by_id and not toc.is_toc_chunk(by_id[i].text)]     # contents / index pages carry no rules
    if not ids:
        return RetrievalResult([], lang, docs, "dense")
    texts = [by_id[i].text for i in ids]
    rr = rerank or default_rerank()
    per = [rr(q, texts) for q in rerank_queries]
    sc = [max(p[j] for p in per) for j in range(len(ids))]
    order = sorted(range(len(ids)), key=lambda i: (-sc[i], i))
    cands = [RetrievedChunk(by_id[ids[i]].id, by_id[ids[i]].document_id, list(by_id[ids[i]].pages),
                            by_id[ids[i]].section_path, by_id[ids[i]].text, float(sc[i]), by_id[ids[i]].tokens)
             for i in order]
    guar = guaranteed_ids(_base_of(session, game_id), document_ids, docs)
    cands = figdesc_pool(cands, budget_tokens, guar)
    sel = select_with_slots(cands, budget_tokens, guar)
    return RetrievalResult(sel, lang, docs, "dense", cands)
