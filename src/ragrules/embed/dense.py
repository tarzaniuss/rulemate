"""bge-m3 dense embeddings with an on-disk cache keyed by sha256(text) (reruns are free)."""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

MODEL_NAME = "BAAI/bge-m3"
CACHE_ROOT = Path("cache/embeddings")
_models: dict = {}

# P8 embedder specs (name -> HF id, document/query prefixes, dtype). Prefixes follow the model cards for retrieval
# (documents without instruction for Qwen3/e5-instruct; queries get an instruction); see reports/models_bench.md.
TASK = "Given a board game rules question, retrieve the rulebook passage that answers it"
EMBEDDERS = {
    "bge-m3": dict(id="BAAI/bge-m3", doc="", query="", dtype="float16"),
    "qwen3-embedding-0.6b": dict(id="Qwen/Qwen3-Embedding-0.6B", doc="", query=f"Instruct: {TASK}\nQuery: ",
                                 dtype="float16"),
    "multilingual-e5-large-instruct": dict(id="intfloat/multilingual-e5-large-instruct", doc="",
                                           query=f"Instruct: {TASK}\nQuery: ", dtype="float16"),
    "embeddinggemma-300m": dict(id="google/embeddinggemma-300m", doc="title: none | text: ",
                                query="task: search result | query: ", dtype="bfloat16"),
}


def text_key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _cache_path(model: str, key: str, root: Path) -> Path:
    return Path(root) / model.replace("/", "_") / key[:2] / f"{key}.npy"


def get_model(device: str = "cpu", model: str = MODEL_NAME, dtype: str = "float16"):
    """One cached SentenceTransformer per (model, device). On cuda: fp16 (or bf16 for Gemma)."""
    key = (model, device)
    if key not in _models:
        from sentence_transformers import SentenceTransformer
        m = SentenceTransformer(model, device=device)
        m.max_seq_length = 512
        if device.startswith("cuda"):
            m.half() if dtype == "float16" else m.bfloat16()
        _models[key] = m
    return _models[key]


def unload_models() -> None:
    """Free all cached embedding models (GPU memory)."""
    _models.clear()
    import gc
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:  # noqa: BLE001
        pass


def _prefixed(texts: list[str], prefix: str) -> list[str]:
    return [prefix + t for t in texts] if prefix else list(texts)


def embed_docs(texts: list[str], name: str = "bge-m3", device: str = "cpu", batch_size: int = 16,
               root: Path = CACHE_ROOT, encoder=None) -> np.ndarray:
    sp = EMBEDDERS[name]
    return embed_texts(_prefixed(texts, sp["doc"]), device, batch_size, sp["id"], root, encoder, sp["dtype"])


def embed_queries(texts: list[str], name: str = "bge-m3", device: str = "cpu", batch_size: int = 16,
                  root: Path = CACHE_ROOT, encoder=None) -> np.ndarray:
    sp = EMBEDDERS[name]
    return embed_texts(_prefixed(texts, sp["query"]), device, batch_size, sp["id"], root, encoder, sp["dtype"])


def count_uncached(texts: list[str], model: str, root: Path = CACHE_ROOT) -> int:
    return len({text_key(t) for t in texts if not _cache_path(model, text_key(t), root).exists()})


def embed_texts(texts: list[str], device: str = "cpu", batch_size: int = 16, model: str = MODEL_NAME,
                root: Path = CACHE_ROOT, encoder=None, dtype: str = "float16") -> np.ndarray:
    """L2-normalised float32 embeddings, shape (n, dim). `encoder(list[str]) -> ndarray` can be injected (tests)."""
    keys = [text_key(t) for t in texts]
    out: list = [None] * len(texts)
    todo: dict[str, str] = {}
    for i, (t, k) in enumerate(zip(texts, keys)):
        p = _cache_path(model, k, root)
        if p.exists():
            out[i] = np.load(p)
        else:
            todo[k] = t
    if todo:
        items = sorted(todo.items(), key=lambda kv: len(kv[1]))  # similar lengths per batch -> faster
        if encoder is None:
            m = get_model(device, model, dtype)

            def encoder(ts):
                return m.encode(ts, batch_size=batch_size, normalize_embeddings=True,
                                convert_to_numpy=True, show_progress_bar=False)
        step = 128
        for s in range(0, len(items), step):
            part = items[s:s + step]
            embs = np.asarray(encoder([t for _, t in part]), dtype=np.float32)
            embs = embs / np.maximum(np.linalg.norm(embs, axis=1, keepdims=True), 1e-12)
            for (k, _), e in zip(part, embs):
                p = _cache_path(model, k, root)
                p.parent.mkdir(parents=True, exist_ok=True)
                np.save(p, e.astype(np.float32))
            print(f"  embedded {min(s + step, len(items))}/{len(items)}", flush=True)
        for i, k in enumerate(keys):
            if out[i] is None:
                out[i] = np.load(_cache_path(model, k, root))
    return np.vstack(out) if out else np.zeros((0, 1024), dtype=np.float32)
