"""Cross-encoder rerankers: bge-reranker-v2-m3 (raw logit) and Qwen3-Reranker-0.6B (P(yes), 0..1).
score(query, texts) -> list[float], batched, fp16 on cuda (fp32 on cpu), max_length 512. Recipes as in
scripts/bench_models.py / reports/models_bench.md. Disk cache of scores (cache/p8_rerank/<name>.jsonl) so reruns of a
stage and the later stages do not score the same (query, chunk) pair again."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import numpy as np

from ragrules.embed.bench import QWEN_RERANK_PREFIX, QWEN_RERANK_SUFFIX, qwen_rerank_pair, yes_prob

RERANKERS = {"bge-reranker-v2-m3": "BAAI/bge-reranker-v2-m3", "qwen3-reranker-0.6b": "Qwen/Qwen3-Reranker-0.6B"}
MAX_LEN = 512
CACHE_DIR = Path("cache/p8_rerank")


class Reranker:
    def __init__(self, name: str, device: str = "cpu", batch_size: int = 10):
        import torch
        if name not in RERANKERS:
            raise ValueError(f"unknown reranker {name!r}; expected one of {sorted(RERANKERS)}")
        self.name, self.device, self.bs = name, device, batch_size
        hf = RERANKERS[name]
        dtype = torch.float16 if device.startswith("cuda") else torch.float32
        if name == "bge-reranker-v2-m3":
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
            self.tok = AutoTokenizer.from_pretrained(hf)
            self.model = AutoModelForSequenceClassification.from_pretrained(hf, torch_dtype=dtype).to(device).eval()
        else:
            from transformers import AutoModelForCausalLM, AutoTokenizer
            self.tok = AutoTokenizer.from_pretrained(hf, padding_side="left")
            self.model = AutoModelForCausalLM.from_pretrained(hf, torch_dtype=dtype).to(device).eval()
            self.yes_id = self.tok.convert_tokens_to_ids("yes")
            self.no_id = self.tok.convert_tokens_to_ids("no")
            self.pre = self.tok.encode(QWEN_RERANK_PREFIX, add_special_tokens=False)
            self.suf = self.tok.encode(QWEN_RERANK_SUFFIX, add_special_tokens=False)

    def score(self, query: str, texts: list[str]) -> list[float]:
        import torch
        out: list[float] = []
        with torch.no_grad():
            for i in range(0, len(texts), self.bs):
                part = texts[i:i + self.bs]
                if self.name == "bge-reranker-v2-m3":
                    enc = self.tok([query] * len(part), part, padding=True, truncation="only_second",
                                   max_length=MAX_LEN, return_tensors="pt").to(self.device)
                    out += self.model(**enc).logits.view(-1).float().cpu().tolist()
                else:
                    enc = self.tok([qwen_rerank_pair(query, d) for d in part], padding=False, truncation=True,
                                   max_length=MAX_LEN - len(self.pre) - len(self.suf), add_special_tokens=False)
                    ids = [self.pre + x + self.suf for x in enc["input_ids"]]
                    batch = self.tok.pad({"input_ids": ids}, padding=True, return_tensors="pt").to(self.device)
                    lg = self.model(**batch).logits[:, -1, :].float()
                    out += yes_prob(lg[:, self.no_id].cpu().numpy(), lg[:, self.yes_id].cpu().numpy()).tolist()
        if len(out) != len(texts) or np.isnan(np.asarray(out, dtype=float)).any():
            raise RuntimeError(f"{self.name}: bad scores")
        return out

    def unload(self) -> None:
        import gc
        import torch
        self.model = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


def pair_key(query: str, text: str) -> str:
    return hashlib.sha1((query + "\x00" + text).encode("utf-8")).hexdigest()


class ScoreCache:
    """Append-only jsonl cache of reranker scores + per-call timing (for seconds-per-query)."""

    def __init__(self, name: str, root: Path = CACHE_DIR):
        self.path = Path(root) / f"{name}.jsonl"
        self.timing_path = Path(root) / f"{name}_timing.jsonl"
        self.d: dict[str, float] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    self.d[r["k"]] = r["s"]

    def scores(self, rr: Reranker | None, query: str, texts: list[str]) -> list[float]:
        keys = [pair_key(query, t) for t in texts]
        todo = [i for i, k in enumerate(keys) if k not in self.d]
        if todo:
            if rr is None:
                raise RuntimeError("scores missing in cache and no reranker loaded")
            t0 = time.time()
            new = rr.score(query, [texts[i] for i in todo])
            dt = time.time() - t0
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                for i, s in zip(todo, new):
                    self.d[keys[i]] = s
                    f.write(json.dumps({"k": keys[i], "s": s}) + "\n")
            with self.timing_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"device": rr.device, "n": len(todo), "seconds": dt}) + "\n")
        return [self.d[k] for k in keys]

    def timing(self, device: str | None = None, min_pairs: int = 20) -> dict:
        """Mean seconds per scoring call among calls that scored >= min_pairs new pairs (a 'query' ~ 30 candidates)."""
        rows = []
        if self.timing_path.exists():
            rows = [json.loads(x) for x in self.timing_path.read_text(encoding="utf-8").splitlines() if x.strip()]
        rows = [r for r in rows if (device is None or r["device"] == device) and r["n"] >= min_pairs]
        if not rows:
            return {"n_calls": 0, "s_per_query": float("nan")}
        return {"n_calls": len(rows), "s_per_query": float(np.mean([r["seconds"] for r in rows]))}
