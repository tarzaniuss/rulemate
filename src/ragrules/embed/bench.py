"""Small pure helpers for scripts/bench_models.py (no model loading here, so they are unit-testable)."""
from __future__ import annotations

import numpy as np

QWEN_RERANK_PREFIX = ("<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and "
                      "the Instruct provided. Note that the answer can only be \"yes\" or \"no\".<|im_end|>\n"
                      "<|im_start|>user\n")
QWEN_RERANK_SUFFIX = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
QWEN_RERANK_INSTRUCT = "Given a board game rules question, retrieve the rulebook passage that answers it"


def p95(values: list[float]) -> float:
    """95th percentile, linear interpolation (numpy default)."""
    return float(np.percentile(np.asarray(values, dtype=float), 95))


def with_prefix(texts: list[str], prefix: str) -> list[str]:
    return [prefix + t for t in texts]


def qwen_rerank_pair(query: str, doc: str, instruction: str = QWEN_RERANK_INSTRUCT) -> str:
    """Body of a Qwen3-Reranker prompt (prefix/suffix are added around it), per the model card."""
    return f"<Instruct>: {instruction}\n<Query>: {query}\n<Document>: {doc}"


def yes_prob(logit_no: np.ndarray, logit_yes: np.ndarray) -> np.ndarray:
    """P(yes) = softmax over the two logits [no, yes] (numerically stable)."""
    no, yes = np.asarray(logit_no, dtype=float), np.asarray(logit_yes, dtype=float)
    m = np.maximum(no, yes)
    ey, en = np.exp(yes - m), np.exp(no - m)
    return ey / (ey + en)


def cross_lingual_stats(en: np.ndarray, uk: np.ndarray) -> dict:
    """en, uk: (n, d) embeddings; row i of `en` translates row i of `uk`.
    Returns mean cosine of translated pairs and mean cosine of unrelated EN-UA pairs (i != j)."""
    en = en / np.maximum(np.linalg.norm(en, axis=1, keepdims=True), 1e-12)
    uk = uk / np.maximum(np.linalg.norm(uk, axis=1, keepdims=True), 1e-12)
    sim = en @ uk.T
    n = sim.shape[0]
    diag = np.diag(sim)
    off = sim[~np.eye(n, dtype=bool)]
    return {"pair_cos": [float(x) for x in diag], "pair_mean": float(diag.mean()),
            "unrelated_mean": float(off.mean()), "gap": float(diag.mean() - off.mean())}
