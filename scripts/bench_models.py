"""P0 / T0.6: benchmark 4 embedding models and 2 rerankers on this machine.

python scripts/bench_models.py [--only NAME ...] [--out runs/2026-10-08_models_bench]

Results are merged by model name into results.jsonl, so a single model can be re-run with --only.
Texts of corpus chunks are used only in memory (never written to reports).
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import random
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from ragrules.chunking.structural import chunk_blocks  # noqa: E402
from ragrules.embed.bench import (QWEN_RERANK_PREFIX, QWEN_RERANK_SUFFIX, cross_lingual_stats, p95,  # noqa: E402
                                  qwen_rerank_pair, with_prefix, yes_prob)
from ragrules.parsing.base import read_blocks_jsonl  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402

BLOCKS_DIR = ROOT / "runs" / "2026-10-08_parse_pymupdf_layout2" / "blocks"
QUESTIONS = ROOT / "annotations" / "questions" / "agent.jsonl"
SEED = 0
N_CHUNKS, N_CAND, N_QUERIES = 300, 30, 10
MAX_LEN = 512

EN = ["The monastery lets a player place a worker to gain extra victory points at the end of the round.",
      "If two players tie for the most influence, the tied player who moved last wins the area.",
      "Shuffle the discard pile and draw three cards before the next turn begins."]
UK = ["Монастир дає змогу гравцеві поставити робітника, щоб отримати додаткові очки перемоги наприкінці раунду.",
      "Якщо двоє гравців мають однаковий вплив, область отримує той із них, хто ходив останнім.",
      "Перетасуйте стос скиду та візьміть три карти до початку наступного ходу."]

# name -> dict(hf id, query/doc prefixes for sentence-transformers, dtype)
EMBEDDERS = {
    "bge-m3": dict(id="BAAI/bge-m3", prefix="", dtype="float16"),
    "qwen3-embedding-0.6b": dict(id="Qwen/Qwen3-Embedding-0.6B", prefix="", dtype="float16",
                                 note="documents/symmetric texts without instruction (instruction is for queries only)"),
    "multilingual-e5-large-instruct": dict(id="intfloat/multilingual-e5-large-instruct", prefix="query: ",
                                           dtype="float16",
                                           note="'query: ' prefix on all texts (symmetric/passage-like use; "
                                                "the instruct format 'Instruct: ..\\nQuery: ..' is for queries only)"),
    "embeddinggemma-300m": dict(id="google/embeddinggemma-300m", prefix="title: none | text: ", dtype="bfloat16",
                                note="bf16 instead of fp16 (Gemma3 is unstable in fp16); document prompt from model card"),
}
RERANKERS = {
    "bge-reranker-v2-m3": dict(id="BAAI/bge-reranker-v2-m3"),
    "qwen3-reranker-0.6b": dict(id="Qwen/Qwen3-Reranker-0.6B"),
}


def load_pool() -> tuple[list[str], list[str]]:
    """300 chunk texts for the speed test (+ the question-independent candidate pool)."""
    texts: list[str] = []
    for f in sorted(BLOCKS_DIR.glob("*.jsonl")):
        texts += [c.text for c in chunk_blocks(read_blocks_jsonl(f)) if len(c.text.split()) >= 20]
    rnd = random.Random(SEED)
    rnd.shuffle(texts)
    return texts[:N_CHUNKS], texts[:N_CAND]


def load_queries() -> list[str]:
    qs = [json.loads(line)["text"] for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line.strip()]
    return qs[:N_QUERIES]


def free(*objs):
    import torch
    for o in objs:
        del o
    gc.collect()
    torch.cuda.empty_cache()


def gb(x: float) -> float:
    return round(x / 1024 ** 3, 3)


def bench_embedder(name: str, spec: dict, texts: list[str]) -> dict:
    import torch
    from sentence_transformers import SentenceTransformer
    dtype = getattr(torch, spec["dtype"])
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    t0 = time.time()
    m = SentenceTransformer(spec["id"], device="cuda", model_kwargs={"torch_dtype": dtype})
    m.max_seq_length = MAX_LEN
    load_s = time.time() - t0
    res: dict = {"availability": "ok", "hf_id": spec["id"], "dtype": spec["dtype"], "load_s": round(load_s, 1),
                 "params_m": round(sum(p.numel() for p in m.parameters()) / 1e6, 1),
                 "weights_gb": gb(torch.cuda.memory_allocated()), "note": spec.get("note", "")}
    pre = spec["prefix"]
    en = m.encode(with_prefix(EN, pre), normalize_embeddings=True, convert_to_numpy=True)
    uk = m.encode(with_prefix(UK, pre), normalize_embeddings=True, convert_to_numpy=True)
    res["dim"] = int(en.shape[1])
    res["nan"] = bool(np.isnan(en).any() or np.isnan(uk).any())
    res["en_uk"] = cross_lingual_stats(en, uk)
    tl = [len(x) for x in m.tokenizer(texts, truncation=True, max_length=MAX_LEN)["input_ids"]]
    res["mean_tokens"] = round(float(np.mean(tl)), 1)
    docs = with_prefix(texts, pre)
    m.encode(docs[:32], batch_size=16, normalize_embeddings=True)  # warm-up, not counted
    res["speed"] = {}
    for bs in (16, 32):
        torch.cuda.reset_peak_memory_stats()
        torch.cuda.synchronize()
        t = time.time()
        m.encode(docs, batch_size=bs, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
        torch.cuda.synchronize()
        dt_ = time.time() - t
        res["speed"][str(bs)] = {"chunks_per_s": round(len(docs) / dt_, 1), "seconds": round(dt_, 2),
                                 "peak_gpu_gb": gb(torch.cuda.max_memory_allocated())}
    res["peak_gpu_gb"] = max(v["peak_gpu_gb"] for v in res["speed"].values())
    free(m)
    return res


def bench_gemma_ollama(spec: dict, texts: list[str]) -> dict:
    """Fallback for the gated model: embeddinggemma through the local Ollama HTTP API."""
    import subprocess
    import requests
    out = subprocess.run(["ollama", "pull", "embeddinggemma"], capture_output=True, text=True, timeout=1800)
    if out.returncode != 0:
        raise RuntimeError(f"ollama pull failed: {(out.stderr or out.stdout)[-300:]}")

    def emb(batch):
        r = requests.post("http://localhost:11434/api/embed",
                          json={"model": "embeddinggemma", "input": batch}, timeout=600)
        r.raise_for_status()
        return np.asarray(r.json()["embeddings"], dtype=np.float32)

    pre = spec["prefix"]
    en, uk = emb(with_prefix(EN, pre)), emb(with_prefix(UK, pre))
    res = {"availability": "ok (via Ollama)", "hf_id": "ollama:embeddinggemma", "dtype": "ollama default",
           "dim": int(en.shape[1]), "en_uk": cross_lingual_stats(en, uk), "peak_gpu_gb": None,
           "note": "loaded through Ollama HTTP API (HF model gated); GPU memory not measured; "
                   "Ollama truncates by its own context settings"}
    docs = with_prefix(texts, pre)
    emb(docs[:16])
    res["speed"] = {}
    for bs in (16, 32):
        t = time.time()
        for i in range(0, len(docs), bs):
            emb(docs[i:i + bs])
        dt_ = time.time() - t
        res["speed"][str(bs)] = {"chunks_per_s": round(len(docs) / dt_, 1), "seconds": round(dt_, 2),
                                 "peak_gpu_gb": None}
    return res


def timed_queries(score_fn, queries: list[str], cands: list[str]) -> dict:
    import torch
    score_fn(queries[0], cands[:10])  # warm-up, not counted
    times = []
    for q in queries:
        torch.cuda.synchronize()
        t = time.time()
        s = score_fn(q, cands)
        torch.cuda.synchronize()
        times.append(time.time() - t)
        assert len(s) == len(cands) and not np.isnan(np.asarray(s, dtype=float)).any()
    return {"s_per_query_mean": round(float(np.mean(times)), 3), "s_per_query_p95": round(p95(times), 3),
            "n_queries": len(times), "n_candidates": len(cands)}


def bench_reranker(name: str, spec: dict, queries: list[str], cands: list[str]) -> dict:
    import torch
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    t0 = time.time()
    if name == "bge-reranker-v2-m3":
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        tok = AutoTokenizer.from_pretrained(spec["id"])
        model = AutoModelForSequenceClassification.from_pretrained(spec["id"], torch_dtype=torch.float16).cuda().eval()

        @torch.no_grad()
        def score(q, docs, bs=10):
            out = []
            for i in range(0, len(docs), bs):
                enc = tok([q] * len(docs[i:i + bs]), docs[i:i + bs], padding=True, truncation="only_second",
                          max_length=MAX_LEN, return_tensors="pt").to("cuda")
                out += model(**enc).logits.view(-1).float().cpu().tolist()
            return out
    else:  # Qwen3-Reranker: CausalLM, P(yes) vs P(no) at the last position (model card recipe)
        from transformers import AutoModelForCausalLM, AutoTokenizer
        tok = AutoTokenizer.from_pretrained(spec["id"], padding_side="left")
        model = AutoModelForCausalLM.from_pretrained(spec["id"], torch_dtype=torch.float16).cuda().eval()
        yes_id, no_id = tok.convert_tokens_to_ids("yes"), tok.convert_tokens_to_ids("no")
        pre_ids = tok.encode(QWEN_RERANK_PREFIX, add_special_tokens=False)
        suf_ids = tok.encode(QWEN_RERANK_SUFFIX, add_special_tokens=False)

        @torch.no_grad()
        def score(q, docs, bs=10):
            out = []
            for i in range(0, len(docs), bs):
                bodies = [qwen_rerank_pair(q, d) for d in docs[i:i + bs]]
                enc = tok(bodies, padding=False, truncation=True, max_length=MAX_LEN - len(pre_ids) - len(suf_ids),
                          add_special_tokens=False)
                ids = [pre_ids + x + suf_ids for x in enc["input_ids"]]
                batch = tok.pad({"input_ids": ids}, padding=True, return_tensors="pt").to("cuda")
                logits = model(**batch).logits[:, -1, :].float()
                out += yes_prob(logits[:, no_id].cpu().numpy(), logits[:, yes_id].cpu().numpy()).tolist()
            return out
    load_s = time.time() - t0
    res = {"availability": "ok", "hf_id": spec["id"], "dtype": "float16", "load_s": round(load_s, 1),
           "params_m": round(sum(p.numel() for p in model.parameters()) / 1e6, 1),
           "weights_gb": gb(torch.cuda.memory_allocated()), "note": f"max_length {MAX_LEN}, batch 10"}
    torch.cuda.reset_peak_memory_stats()
    res.update(timed_queries(score, queries, cands))
    res["peak_gpu_gb"] = gb(torch.cuda.max_memory_allocated())
    free(model, tok)
    return res


def write_reports(out: Path, rows: list[dict]) -> None:
    import csv
    emb = [r for r in rows if r["kind"] == "embedder"]
    rer = [r for r in rows if r["kind"] == "reranker"]
    cols = ["kind", "model", "availability", "params_m", "dim", "chunks_per_s_b16", "chunks_per_s_b32",
            "en_uk_pair_mean", "en_uk_unrelated_mean", "peak_gpu_gb", "s_per_query_mean", "s_per_query_p95"]

    def flat(r):
        sp = r.get("speed", {})
        e = r.get("en_uk", {})
        return {"kind": r["kind"], "model": r["model"], "availability": r["availability"][:60],
                "params_m": r.get("params_m"), "dim": r.get("dim"),
                "chunks_per_s_b16": sp.get("16", {}).get("chunks_per_s"),
                "chunks_per_s_b32": sp.get("32", {}).get("chunks_per_s"),
                "en_uk_pair_mean": round(e["pair_mean"], 3) if e else None,
                "en_uk_unrelated_mean": round(e["unrelated_mean"], 3) if e else None,
                "peak_gpu_gb": r.get("peak_gpu_gb"), "s_per_query_mean": r.get("s_per_query_mean"),
                "s_per_query_p95": r.get("s_per_query_p95")}
    tdir = ROOT / "reports" / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    with open(tdir / "p0_models_bench.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(flat(r))

    def f_(x):
        return "-" if x is None else x
    L = ["# P0: порівняння моделей ембедингів і reranker-ів (T0.6)", "",
         f"Прогін: `{out.relative_to(ROOT).as_posix()}` (скрипт `scripts/bench_models.py`). RTX 4070 12 ГБ, "
         f"fp16 (де не вказано інше), max_length {MAX_LEN}. Швидкість: {N_CHUNKS} реальних чанків "
         f"(structural, pymupdf_layout2), прогрів не враховано. Пам'ять = пікова `max_memory_allocated` "
         f"під час прогону (разом із вагами). EN-UA: 3 пари перекладів (одна з «монастир/monastery»); "
         f"«пов'язані» = середня косинусна близькість перекладів, «непов'язані» = середня для EN_i-UA_j, i≠j "
         f"(лише 3 пари, тож це орієнтир, не статистика).", "",
         "## Ембединги", "",
         "| Модель | Доступність | Параметри, млн | dim | фрагм./с (b16) | фрагм./с (b32) | EN-UA пов'язані | EN-UA непов'язані | Пам'ять GPU, ГБ |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in emb:
        x = flat(r)
        L.append(f"| {r['model']} | {r['availability']} | {f_(x['params_m'])} | {f_(x['dim'])} | {f_(x['chunks_per_s_b16'])} | "
                 f"{f_(x['chunks_per_s_b32'])} | {f_(x['en_uk_pair_mean'])} | {f_(x['en_uk_unrelated_mean'])} | {f_(x['peak_gpu_gb'])} |")
    L += ["", "## Reranker-и (30 кандидатів на запит, 10 запитів)", "",
          "| Модель | Доступність | Параметри, млн | с/запит (середнє) | с/запит (p95) | Пам'ять GPU, ГБ |", "|---|---|---|---|---|---|"]
    for r in rer:
        x = flat(r)
        L.append(f"| {r['model']} | {r['availability']} | {f_(x['params_m'])} | {f_(x['s_per_query_mean'])} | "
                 f"{f_(x['s_per_query_p95'])} | {f_(x['peak_gpu_gb'])} |")
    L += ["", "## Нотатки", ""]
    for r in rows:
        bits = [r.get("note", ""), r.get("error", "")]
        if r["kind"] == "embedder" and r.get("mean_tokens"):
            bits.append(f"середня довжина чанка {r['mean_tokens']} токенів (обрізка {MAX_LEN})")
        if r.get("nan"):
            bits.append("УВАГА: NaN в ембедингах")
        L.append(f"- **{r['model']}** ({r.get('hf_id', '')}, {r.get('dtype', '')}): " + "; ".join(b for b in bits if b))
    (ROOT / "reports" / "models_bench.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--out", default="runs/2026-10-08_models_bench")
    a = ap.parse_args()
    load_dotenv(ROOT / ".env")  # HF_TOKEN (if present) is picked up by huggingface_hub from the environment
    out = ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    texts, cands = load_pool()
    queries = load_queries()
    print(f"pool: {len(texts)} chunks, {len(queries)} queries", flush=True)
    write_config(out, {"task": "T0.6 models bench", "n_chunks": N_CHUNKS, "n_candidates": N_CAND,
                       "n_queries": N_QUERIES, "max_length": MAX_LEN, "batch_sizes": [16, 32],
                       "embedders": {k: v["id"] for k, v in EMBEDDERS.items()},
                       "rerankers": {k: v["id"] for k, v in RERANKERS.items()}},
                 seed=SEED, extra_packages=["sentence-transformers", "transformers", "torch"])
    resf = out / "results.jsonl"
    done = {}
    if resf.exists():
        for line in resf.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[r["model"]] = r
    todo = [(k, "embedder") for k in EMBEDDERS] + [(k, "reranker") for k in RERANKERS]
    for name, kind in todo:
        if a.only and name not in a.only:
            continue
        print(f"== {kind} {name}", flush=True)
        spec = (EMBEDDERS if kind == "embedder" else RERANKERS)[name]
        try:
            if kind == "embedder":
                try:
                    r = bench_embedder(name, spec, texts)
                except Exception as e:  # noqa: BLE001
                    if name != "embeddinggemma-300m":
                        raise
                    print("HF load failed, trying Ollama:", str(e)[:200], flush=True)
                    r = bench_gemma_ollama(spec, texts)
                    r["note"] += f"; HF error: {str(e)[:200]}"
            else:
                r = bench_reranker(name, spec, queries, cands)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            r = {"availability": "недоступна", "hf_id": spec["id"], "error": f"{type(e).__name__}: {str(e)[:300]}"}
            try:
                free()
            except Exception:  # noqa: BLE001
                pass
        r.update({"kind": kind, "model": name, "device": "cuda", "created_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
        done[name] = r
        print(json.dumps({k: v for k, v in r.items() if k != "note"}, ensure_ascii=False)[:600], flush=True)
        resf.write_text("\n".join(json.dumps(done[k], ensure_ascii=False) for k in done) + "\n", encoding="utf-8")
    order = [k for k, _ in todo]
    write_reports(out, [done[k] for k in order if k in done])


if __name__ == "__main__":
    main()
