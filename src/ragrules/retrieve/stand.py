"""P8 stand: corpus (chunks per method/context variant), dense/BM25/hybrid first stage with scope filter, optional
reranker, disk caches. No LLM calls. Blocks are read ONLY through read_blocks_jsonl (order normalised) and chunked by
chunking.chunk_document (which sorts by (page, order)).

Embedding spaces are never mixed: one Qdrant index per (chunking, context variant, embedding model, document set),
directory data/qdrant_p8_<hash>; a finished index is reused. Only one GPU model is resident at a time:
loading an embedder unloads the reranker and vice versa.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

from ragrules.chunking import chunk_document
from ragrules.corpus.registry import load_registry
from ragrules.embed import dense as emb
from ragrules.enrich import typing_context as tc
from ragrules.index.qdrant_index import build_index, open_index
from ragrules.parsing.base import read_blocks_jsonl
from ragrules.retrieve import rerank as rr_mod
from ragrules.retrieve.bm25 import BM25Index
from ragrules.retrieve.dense import scope_docs, search
from ragrules.retrieve.hybrid import RRF_K, hybrid_fuse
from ragrules.schemas import Chunk, Document, Question

ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Spec:
    """One retrieval pipeline. reranker == 'none' -> first-stage order."""
    chunking: str = "structural"
    embedding: str = "bge-m3"
    indexing: str = "dense"          # dense | bm25 | hybrid
    ctx: str = "none"                # none | path | llm
    reranker: str = "none"
    docs_key: str = "all"            # which document subset the index is built on ("all" or "ctx")

    @property
    def label(self) -> str:
        return "|".join([self.chunking, self.embedding, self.indexing, self.ctx, self.reranker])


@dataclass
class Corpus:
    chunks: list[Chunk]
    by_id: dict[str, Chunk]
    doc_chunks: dict[str, list[Chunk]]
    texts: list[str]
    docs: list[str]
    bm25: BM25Index | None = None


@dataclass
class Ranked:
    ids: list[str]
    scores: list[float | None]
    first_stage_ids: list[str] = field(default_factory=list)


def load_questions(paths) -> list[Question]:
    qs, seen = [], set()
    for p in paths:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            if line.strip():
                q = Question.model_validate(json.loads(line))
                if q.id not in seen:
                    seen.add(q.id)
                    qs.append(q)
    return qs


def load_selected(path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def load_llm_context(chunks: list[Chunk], doc: Document | None, store_file: Path, models: list[str]) -> dict:
    """Fill Chunk.context from a finished 'llm' contextualization store (no LLM calls). The store is keyed by
    sha256([model, messages]); the model is not recorded in it, so every candidate model is tried and the one that
    matches most requests is used. Returns coverage numbers."""
    d = json.loads(store_file.read_text(encoding="utf-8"))
    plans = tc.plan_context(chunks, doc)
    best = (0, None)
    for m in models:
        n = sum(1 for h, part in plans if tc._key([m, tc._ctx_messages(h, part)]) in d)
        if n > best[0]:
            best = (n, m)
    by_id = {c.id: c for c in chunks}
    for c in chunks:
        c.context = None
    if best[1] is not None:
        for h, part in plans:
            ans = d.get(tc._key([best[1], tc._ctx_messages(h, part)]))
            for it in part:
                v = (ans or {}).get(it["sid"])
                if isinstance(v, str) and v.strip():
                    by_id[it["id"]].context = v.strip()
    return {"requests_total": len(plans), "requests_matched": best[0], "model": best[1],
            "chunks_with_context": sum(1 for c in chunks if c.context), "chunks": len(chunks)}


class Stand:
    def __init__(self, sel: dict, device: str = "cpu", batch_size: int = 16, limit_docs: int | None = None,
                 limit_questions: int | None = None, root: Path = ROOT):
        self.root, self.sel, self.device, self.batch_size = Path(root), sel, device, batch_size
        self.blocks_dir = self.root / sel["blocks_dir"]
        reg = {e.id: e for e in load_registry(self.root / "data/registry.jsonl")}
        have = {p.stem for p in self.blocks_dir.glob("*.jsonl")}
        self.registry = {i: e for i, e in reg.items() if i in have}
        all_game_docs: dict[str, list[str]] = defaultdict(list)
        all_doc_game = {}
        for i, e in self.registry.items():
            all_game_docs[e.game].append(i)
            all_doc_game[i] = e.game
        qs = [q for q in load_questions([self.root / p for p in sel["questions"]]) if q.evidence]
        self.n_unans_or_missing = 0
        chosen: list[Question] = []
        docs: list[str] = []
        for q in qs:
            a = [d for d in scope_docs(q, "A", all_game_docs, all_doc_game) if d in self.registry]
            if not a or any(e.document_id not in self.registry for e in q.evidence):
                self.n_unans_or_missing += 1
                continue
            if limit_docs is not None:
                if len(set(docs) | set(a)) > limit_docs:
                    continue
                docs = list(dict.fromkeys(docs + a))
            chosen.append(q)
            if limit_questions is not None and len(chosen) >= limit_questions:
                break
        self.questions = chosen
        if limit_docs is None:
            docs = []
            for q in chosen:
                for m in ("A", "B"):
                    docs += [d for d in scope_docs(q, m, all_game_docs, all_doc_game) if d in self.registry]
            docs = list(dict.fromkeys(docs))
        self.docs = sorted(docs)
        self.game_docs: dict[str, list[str]] = defaultdict(list)
        self.doc_game = {}
        for i in self.docs:
            self.game_docs[self.registry[i].game].append(i)
            self.doc_game[i] = self.registry[i].game
        self.qmap = {q.id: q for q in self.questions}
        self._chunks: dict = {}
        self._corpus: dict = {}
        self._clients: dict = {}
        self._qvec: dict[str, dict[str, np.ndarray]] = {}
        self._rank: dict = {}
        self._rr: rr_mod.Reranker | None = None
        self._caches: dict[str, rr_mod.ScoreCache] = {}
        self.index_stats: dict = {}
        self.ctx_info: dict = {}
        self.timers: dict = defaultdict(float)

    # ------------------------------------------------------------------ documents / scopes
    def scope(self, q: Question, mode: str, docs_key: str = "all") -> list[str]:
        ds = scope_docs(q, mode, self.game_docs, self.doc_game)
        allowed = set(self.docs_for(docs_key))
        return [d for d in ds if d in allowed]

    def ctx_docs(self) -> list[str]:
        """Documents that have a finished llm-context store."""
        d = self.root / self.sel["ctx_run"] / "store"
        return [i for i in self.docs if (d / f"{i}_ctx_llm.json").exists()]

    def docs_for(self, docs_key: str) -> list[str]:
        return self.docs if docs_key == "all" else self.ctx_docs()

    def subset_questions(self, docs_key: str) -> list[Question]:
        """Questions whose scope A lies fully inside the document subset."""
        if docs_key == "all":
            return self.questions
        allowed = set(self.docs_for(docs_key))
        return [q for q in self.questions if q.id in self.qmap and
                set(scope_docs(q, "A", self.game_docs, self.doc_game)) <= allowed
                and all(e.document_id in allowed for e in q.evidence)]

    # ------------------------------------------------------------------ chunks / corpus
    def doc_chunks_base(self, method: str, doc_id: str) -> list[Chunk]:
        f = self.blocks_dir / f"{doc_id}.jsonl"
        sha = hashlib.sha1(f.read_bytes()).hexdigest()[:10]
        cache = self.root / "data/p8_chunks" / method / f"{doc_id}_{sha}.jsonl"
        if cache.exists():
            return [Chunk.model_validate_json(x) for x in cache.read_text(encoding="utf-8").splitlines() if x.strip()]
        ch = chunk_document(read_blocks_jsonl(f), method)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text("\n".join(c.model_dump_json() for c in ch) + ("\n" if ch else ""), encoding="utf-8")
        return ch

    def corpus(self, method: str, ctx: str = "none", docs_key: str = "all") -> Corpus:
        key = (method, ctx, docs_key)
        if key in self._corpus:
            return self._corpus[key]
        docs = self.docs_for(docs_key)
        chunks: list[Chunk] = []
        info = {"docs": len(docs), "llm": {}}
        for d in docs:
            base = [c.model_copy(deep=True) for c in self.doc_chunks_base(method, d)]
            e = self.registry[d]
            try:
                doc = e.to_document()
            except ValueError:
                doc = Document(**{**{k: getattr(e, k) for k in Document.model_fields}, "kind": e.kind or "standalone"})
            lang = "uk" if (doc.language or "").startswith("uk") else "en"
            if ctx == "path":
                tc.contextualize(base, "path", None, doc, lang=lang)
            elif ctx == "llm":
                sf = self.root / self.sel["ctx_run"] / "store" / f"{d}_ctx_llm.json"
                info["llm"][d] = load_llm_context(base, doc, sf, self.sel["ctx_models"]) if sf.exists() else None
            chunks += base
        self.ctx_info[key] = info
        doc_chunks: dict[str, list[Chunk]] = defaultdict(list)
        for c in chunks:
            doc_chunks[c.document_id].append(c)
        cor = Corpus(chunks, {c.id: c for c in chunks}, dict(doc_chunks), [tc.embed_text(c) for c in chunks], docs)
        self._corpus[key] = cor
        return cor

    # ------------------------------------------------------------------ GPU exclusivity
    def release_embedder(self) -> None:
        emb.unload_models()

    def release_reranker(self) -> None:
        if self._rr is not None:
            self._rr.unload()
            self._rr = None
            emb.unload_models()      # also empties the CUDA cache

    def release_all(self) -> None:
        self.release_reranker()
        self.release_embedder()

    def _get_reranker(self, name: str) -> rr_mod.Reranker:
        if self._rr is None or self._rr.name != name:
            self.release_reranker()
            self.release_embedder()
            print(f"  loading reranker {name} on {self.device}", flush=True)
            self._rr = rr_mod.Reranker(name, self.device)
        return self._rr

    # ------------------------------------------------------------------ dense index
    def dense(self, spec: Spec):
        """Qdrant client for (chunking, ctx, embedding, docs); builds (and embeds) if missing. Also fills query vectors."""
        cor = self.corpus(spec.chunking, spec.ctx, spec.docs_key)
        key = (spec.chunking, spec.ctx, spec.docs_key, spec.embedding)
        if key in self._clients:
            return self._clients[key]
        h = hashlib.sha1(json.dumps([spec.embedding, emb.EMBEDDERS[spec.embedding]["id"], spec.chunking, spec.ctx,
                                     [c.id for c in cor.chunks], hashlib.sha1("\x00".join(cor.texts).encode()).hexdigest()
                                     ]).encode()).hexdigest()[:12]
        path = self.root / "data" / f"qdrant_p8_{h}"
        self.release_reranker()
        mid = emb.EMBEDDERS[spec.embedding]["id"]
        pre = emb.EMBEDDERS[spec.embedding]["doc"]
        t0 = time.time()
        n_new = emb.count_uncached([pre + t for t in cor.texts], mid, self.root / emb.CACHE_ROOT)
        client = open_index(path, len(cor.chunks))
        reused = client is not None
        if client is None:
            vecs = emb.embed_docs(cor.texts, spec.embedding, self.device, self.batch_size, self.root / emb.CACHE_ROOT)
            client = build_index(path, cor.chunks, vecs)
        dt = time.time() - t0
        self.index_stats[key] = {"n_chunks": len(cor.chunks), "n_embedded_new": 0 if reused else n_new,
                                 "index_reused": reused, "seconds": round(dt, 1), "dir": path.name,
                                 "chunks_per_s": round(n_new / dt, 1) if (n_new and not reused and dt > 0) else None}
        qv = self._qvec.setdefault(spec.embedding, {})
        todo = [q for q in self.questions if q.id not in qv]
        if todo:
            v = emb.embed_queries([q.text for q in todo], spec.embedding, self.device, self.batch_size,
                                  self.root / emb.CACHE_ROOT)
            for q, x in zip(todo, v):
                qv[q.id] = x
        self._clients[key] = client
        return client

    def bm25(self, spec: Spec) -> BM25Index:
        cor = self.corpus(spec.chunking, spec.ctx, spec.docs_key)
        if cor.bm25 is None:
            cor.bm25 = BM25Index([c.id for c in cor.chunks], [c.document_id for c in cor.chunks], cor.texts)
        return cor.bm25

    def prepare(self, spec: Spec) -> None:
        if spec.indexing in ("dense", "hybrid"):
            self.dense(spec)
        if spec.indexing in ("bm25", "hybrid"):
            self.bm25(spec)

    # ------------------------------------------------------------------ retrieval
    def first_stage(self, spec: Spec, q: Question, mode: str) -> list[str]:
        n = self.sel["first_stage_candidates"]
        docs = self.scope(q, mode, spec.docs_key)
        if not docs:
            return []
        dense_ids = bm_ids = []
        if spec.indexing in ("dense", "hybrid"):
            client = self.dense(spec)
            dense_ids = search(client, self._qvec[spec.embedding][q.id], docs, k=n)
        if spec.indexing in ("bm25", "hybrid"):
            bm_ids = [i for i, _ in self.bm25(spec).search(q.text, docs, k=n)]
        if spec.indexing == "dense":
            return dense_ids
        if spec.indexing == "bm25":
            return bm_ids
        return [i for i, _ in hybrid_fuse(dense_ids, bm_ids, RRF_K, n)]

    def cache(self, name: str) -> rr_mod.ScoreCache:
        if name not in self._caches:
            self._caches[name] = rr_mod.ScoreCache(name, self.root / rr_mod.CACHE_DIR)
        return self._caches[name]

    def rank(self, spec: Spec, q: Question, mode: str) -> Ranked:
        key = (spec, mode, q.id)
        if key in self._rank:
            return self._rank[key]
        cor = self.corpus(spec.chunking, spec.ctx, spec.docs_key)
        ids = self.first_stage(spec, q, mode)
        if spec.reranker == "none" or not ids:
            r = Ranked(ids, [None] * len(ids), ids)
        else:
            texts = [cor.by_id[i].text for i in ids[:self.sel["rerank_top"]]]
            cache = self.cache(spec.reranker)
            try:
                sc = cache.scores(None, q.text, texts)
            except RuntimeError:
                sc = cache.scores(self._get_reranker(spec.reranker), q.text, texts)
            order = sorted(range(len(texts)), key=lambda i: (-sc[i], i))
            r = Ranked([ids[i] for i in order], [sc[i] for i in order], ids)
        self._rank[key] = r
        return r

    def ranked_chunks(self, spec: Spec, q: Question, mode: str) -> tuple[list[Chunk], list[float | None]]:
        cor = self.corpus(spec.chunking, spec.ctx, spec.docs_key)
        r = self.rank(spec, q, mode)
        return [cor.by_id[i] for i in r.ids], r.scores

    def close(self) -> None:
        self.release_all()
        for c in self._clients.values():
            try:
                c.close()
            except Exception:  # noqa: BLE001
                pass
        self._clients.clear()
