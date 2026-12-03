"""Minimal Ollama client (local LLM, provider "ollama"). No quotas, no keys; same 6000-token guard is applied by Router.

`transport(...)` has the Router transport signature, so Router can call provider "ollama" (limits.yaml).
`timings(usage_raw)` gives tokens/s from Ollama's own counters (nanosecond durations).
Thinking is switched off (`think: false`, Qwen3), temperature is passed through (0 by default), JSON mode via
response_format={"type": "json_object"} -> format="json"."""
from __future__ import annotations

import os

import httpx

from ragrules.llm.router import TransportError, TransportResult

DEFAULT_URL = "http://localhost:11434"
NUM_CTX = 8192


def transport(provider, model, messages, max_completion_tokens, temperature, reasoning_effort, response_format,
              *, client: httpx.Client | None = None, base_url: str | None = None, think: bool = False,
              timeout: float = 600) -> TransportResult:
    url = (base_url or os.environ.get("OLLAMA_HOST") or DEFAULT_URL).rstrip("/")
    if not url.startswith("http"):
        url = "http://" + url
    body = {"model": model, "messages": messages, "stream": False, "think": think,
            "options": {"temperature": temperature, "num_predict": max_completion_tokens, "num_ctx": NUM_CTX}}
    if response_format:
        body["format"] = "json"
    own = client is None
    client = client or httpx.Client(timeout=timeout)
    try:
        r = client.post(f"{url}/api/chat", json=body)
    except httpx.HTTPError as e:
        raise TransportError(None, f"{type(e).__name__}: {e}") from e
    finally:
        if own:
            client.close()
    if r.status_code != 200:
        raise TransportError(r.status_code, r.text[:300])
    d = r.json()
    usage = {k: d.get(k) for k in ("prompt_eval_count", "eval_count", "prompt_eval_duration", "eval_duration",
                                   "total_duration", "load_duration")}
    return TransportResult(text=(d.get("message") or {}).get("content", "") or "",
                           prompt_tokens=d.get("prompt_eval_count") or 0, completion_tokens=d.get("eval_count") or 0,
                           finish_reason="length" if d.get("done_reason") == "length" else d.get("done_reason"),
                           usage_raw=usage)


def timings(usage_raw: dict) -> dict:
    """tokens/s for generation and prompt processing; None when counters are missing."""
    def rate(n, ns):
        return round(n / (ns / 1e9), 2) if n and ns else None
    return {"gen_tps": rate(usage_raw.get("eval_count"), usage_raw.get("eval_duration")),
            "prompt_tps": rate(usage_raw.get("prompt_eval_count"), usage_raw.get("prompt_eval_duration")),
            "total_s": round((usage_raw.get("total_duration") or 0) / 1e9, 3)}
