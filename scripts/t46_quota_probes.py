"""T4.6 (a),(b): infrastructure probes of provider quotas with MINIMAL DIRECT HTTP calls.

EXCEPTION to the rule "all LLM calls go through router.py": the router hides response headers/bodies of 429s and
throttles by itself, which is exactly what is being measured here. Every call is still written to cache/ledger.jsonl
(operation=t46_*). Keys are read from .env via python-dotenv and never printed or stored.

Stages (resumable by key; results -> runs/2026-10-08_limits_v2/results.jsonl, section gemini_* / groq_*):
  gemini --model M   RPM burst (<= --rpm-n tiny requests, 6 threads) to the first 429, then pause 70 s,
                     TPM burst (<= --tpm-n requests of ~5000 prompt tokens, sequential) to the first 429.
                     Total <= 40 requests per model. 503 "high demand" is retried after a pause and is NOT a limit.
  groq20             alternate 120b, 20b, 120b, 20b, 120b, 20b with ~400-token prompts; record x-ratelimit-* headers.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "runs/2026-10-08_limits_v2"
LEDGER = ROOT / "cache/ledger.jsonl"
load_dotenv(ROOT / ".env")
_lock = threading.Lock()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def save(rec: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rec.setdefault("created_at", now())
    with _lock, (OUT / "results.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def ledger(**rec) -> None:
    LEDGER.parent.mkdir(exist_ok=True)
    with _lock, LEDGER.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": now(), "from_cache": False, **rec}, ensure_ascii=False) + "\n")


def filler(n_tokens: int) -> str:
    """Neutral text of about n_tokens (o200k) built from a fixed vocabulary; no rule text."""
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    words = ("river stone lantern harbor market orchard bridge meadow copper window ribbon thunder cabin "
             "garden pebble compass marble anchor velvet puzzle").split()
    out, i = [], 0
    while len(enc.encode(" ".join(out))) < n_tokens:
        out += [words[(i * 7 + j) % len(words)] for j in range(40)]
        i += 1
    ids = enc.encode(" ".join(out))[:n_tokens]
    return enc.decode(ids)


# ------------------------------------------------------------------ Gemini
def gem_call(model: str, prompt: str, max_out: int, tag: str) -> dict:
    key = os.environ["GEMINI_API_KEY"]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": max_out, "temperature": 0}}
    t0 = time.monotonic()
    try:
        r = httpx.post(url, json=body, headers={"x-goog-api-key": key}, timeout=90)
    except Exception as e:  # noqa: BLE001
        return {"tag": tag, "model": model, "status": None, "error": f"{type(e).__name__}: {str(e)[:150]}", "t": now(), "latency_s": round(time.monotonic() - t0, 2)}
    lat = round(time.monotonic() - t0, 2)
    rec = {"tag": tag, "model": model, "status": r.status_code, "latency_s": lat, "t": now(),
           "headers": {k: v for k, v in r.headers.items() if k.lower().startswith("x-ratelimit") or k.lower() == "retry-after"}}
    try:
        j = r.json()
    except Exception:  # noqa: BLE001
        j = {}
    if r.status_code == 200:
        u = j.get("usageMetadata", {})
        rec["usage"] = {k: u.get(k) for k in ("promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount", "totalTokenCount")}
        ledger(provider="gemini", model=model, operation=f"t46_{tag}", prompt_tokens=u.get("promptTokenCount"),
               completion_tokens=u.get("candidatesTokenCount"), reasoning_tokens=u.get("thoughtsTokenCount"),
               latency_s=lat, http_status=200)
    else:
        err = j.get("error", {})
        rec["error_body"] = {"code": err.get("code"), "status": err.get("status"), "message": str(err.get("message"))[:400],
                             "details": err.get("details")}
        ledger(provider="gemini", model=model, operation=f"t46_{tag}", latency_s=lat, http_status=r.status_code,
               error=str(err.get("message"))[:200])
    return rec


def quota_fields(rec: dict) -> list[dict]:
    out = []
    for d in (rec.get("error_body") or {}).get("details") or []:
        for v in d.get("violations", []) or []:
            out.append({k: v.get(k) for k in ("quotaMetric", "quotaId", "quotaDimensions", "quotaValue")})
        if d.get("retryDelay"):
            out.append({"retryDelay": d["retryDelay"]})
    return out


def gemini_stage(model: str, rpm_n: int, tpm_n: int) -> None:
    budget = {"left": rpm_n + tpm_n}
    n503 = {"n": 0}

    def one(prompt, max_out, tag):
        """one logical request; 503 -> pause 8 s and retry (up to 4 times), retries are not counted as quota use."""
        for attempt in range(5):
            rec = gem_call(model, prompt, max_out, tag)
            rec["attempt"] = attempt
            if rec["status"] == 503:
                n503["n"] += 1
                save({"section": "gemini_calls", **rec})
                time.sleep(8)
                continue
            save({"section": "gemini_calls", **rec})
            return rec
        return rec

    # --- RPM burst
    t0 = time.monotonic()
    results: list[dict] = []
    stop = threading.Event()

    def worker(i):
        if stop.is_set():
            return None
        r = one("Reply with the single word OK.", 16, f"rpm_{i}")
        if r["status"] == 429:
            stop.set()
        return r

    with ThreadPoolExecutor(6) as ex:
        results = [r for r in ex.map(worker, range(rpm_n)) if r]
    el = round(time.monotonic() - t0, 1)
    first = next((r for r in results if r["status"] == 429), None)
    ok = sum(r["status"] == 200 for r in results)
    save({"section": "gemini_rpm", "model": model, "requests_sent": len(results), "ok": ok, "http503_retried": n503["n"],
          "elapsed_s": el, "got_429": bool(first), "first_429_after_ok": ok if first else None,
          "quota_fields": quota_fields(first) if first else None,
          "error_message": (first or {}).get("error_body", {}).get("message") if first else None,
          "note": "ok count is requests answered 200 inside the burst (6 threads); 429 stops the burst"})
    print(model, "RPM burst: sent", len(results), "ok", ok, "429", bool(first), "elapsed", el, "503", n503["n"])
    if first:
        print("quota fields:", quota_fields(first))
        print("message:", first["error_body"]["message"][:300])
    # --- TPM burst
    time.sleep(70)
    big = "Count the distinct words in this text and answer with one number.\n\n" + filler(4900)
    t1 = time.monotonic()
    tpm_res = []
    for i in range(tpm_n):
        r = one(big, 16, f"tpm_{i}")
        tpm_res.append(r)
        if r["status"] == 429:
            break
    el2 = round(time.monotonic() - t1, 1)
    toks = sum((r.get("usage") or {}).get("promptTokenCount") or 0 for r in tpm_res if r["status"] == 200)
    f429 = next((r for r in tpm_res if r["status"] == 429), None)
    save({"section": "gemini_tpm", "model": model, "requests_sent": len(tpm_res), "ok": sum(r["status"] == 200 for r in tpm_res),
          "prompt_tokens_ok_total": toks, "elapsed_s": el2, "got_429": bool(f429),
          "quota_fields": quota_fields(f429) if f429 else None,
          "error_message": f429["error_body"]["message"][:400] if f429 else None,
          "prompt_tokens_each": [(r.get("usage") or {}).get("promptTokenCount") for r in tpm_res]})
    print(model, "TPM burst: sent", len(tpm_res), "ok tokens", toks, "elapsed", el2, "429", bool(f429))
    if f429:
        print("quota fields:", quota_fields(f429))


# ------------------------------------------------------------------ Groq 120b vs 20b
def groq_call(model: str, prompt: str, tag: str) -> dict:
    key = os.environ["GROQ_API_KEY"]
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "max_completion_tokens": 30,
            "reasoning_effort": "low", "temperature": 0}
    t0 = time.monotonic()
    r = httpx.post("https://api.groq.com/openai/v1/chat/completions", json=body,
                   headers={"Authorization": f"Bearer {key}"}, timeout=60)
    lat = round(time.monotonic() - t0, 2)
    h = {k.lower(): v for k, v in r.headers.items() if k.lower().startswith("x-ratelimit") or k.lower() == "retry-after"}
    rec = {"section": "groq_headers", "tag": tag, "model": model, "status": r.status_code, "latency_s": lat, "headers": h, "t": now()}
    try:
        j = r.json()
    except Exception:  # noqa: BLE001
        j = {}
    if r.status_code == 200:
        u = j.get("usage", {})
        rec["usage"] = {k: u.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")}
        ledger(provider="groq", model=model, operation=f"t46_{tag}", prompt_tokens=u.get("prompt_tokens"),
               completion_tokens=u.get("completion_tokens"), latency_s=lat, http_status=200, **h)
    else:
        rec["error_body"] = str(j)[:600]
        ledger(provider="groq", model=model, operation=f"t46_{tag}", latency_s=lat, http_status=r.status_code, error=str(j)[:200], **h)
    return rec


def groq_stage(n: int) -> None:
    order = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"] * (n // 2)
    prompt = "Say OK. " + filler(400)
    for i, m in enumerate(order):
        rec = groq_call(m, prompt, f"hdr_{i}")
        save(rec)
        h = rec["headers"]
        print(i, m, rec["status"], {k.replace("x-ratelimit-", ""): v for k, v in h.items()}, rec.get("usage"))
        time.sleep(1.5)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=["gemini", "groq20"])
    ap.add_argument("--model")
    ap.add_argument("--rpm-n", type=int, default=28)
    ap.add_argument("--tpm-n", type=int, default=12)
    ap.add_argument("--n", type=int, default=6)
    a = ap.parse_args(argv)
    if a.stage == "gemini":
        assert a.rpm_n + a.tpm_n <= 40, "max 40 requests per model"
        gemini_stage(a.model, a.rpm_n, a.tpm_n)
    else:
        groq_stage(a.n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
