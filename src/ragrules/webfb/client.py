"""Tavily client for the web-fallback research: search with all useful parameters, disk cache, credit counter.

Cost per request (Tavily docs, 2026): search basic/fast/ultra-fast = 1 credit, advanced = 2; include_raw_content costs
nothing extra; extract = 1 credit per 5 successful URLs (basic); research = per request variable (not used by default).
The counter counts only requests that really went to the network. No retries. 401/403/429/432/433 raise TavilyStop."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Callable

COST = {"basic": 1, "fast": 1, "ultra-fast": 1, "advanced": 2}
STOP_STATUS = (401, 403, 429, 432, 433)
URL = "https://api.tavily.com"


class TavilyStop(RuntimeError):
    """Run must stop: auth/quota error or own credit budget exhausted."""


def _default_transport(method: str, url: str, headers: dict, body: dict | None):
    import requests
    r = requests.request(method, url, headers=headers, json=body, timeout=90)
    return r.status_code, r.text


class WebTavily:
    def __init__(self, key: str, cache_dir="cache/webfb", max_credits: int = 450, transport: Callable | None = None,
                 sleep: Callable[[float], None] | None = None, min_interval_s: float = 1.0):
        import time
        self.key, self.max_credits = key, max_credits
        self.dir = Path(cache_dir)
        self.transport = transport or _default_transport
        self.sleep = sleep or time.sleep
        self.min_interval_s = min_interval_s
        self._last = 0.0
        self.n_network = 0
        self.n_cached = 0

    # ---- counter
    def _cpath(self) -> Path:
        return self.dir / "credits.json"

    def credits(self) -> dict:
        p = self._cpath()
        return json.loads(p.read_text()) if p.exists() else {"credits": 0, "requests": 0}

    def credits_used(self) -> int:
        return int(self.credits()["credits"])

    def _add(self, n: int) -> None:
        c = self.credits()
        self.dir.mkdir(parents=True, exist_ok=True)
        self._cpath().write_text(json.dumps({"credits": c["credits"] + n, "requests": c["requests"] + 1}))

    # ---- core
    def _post(self, endpoint: str, body: dict, cost: int) -> dict:
        key = hashlib.sha1(json.dumps([endpoint, body], sort_keys=True).encode()).hexdigest()
        path = self.dir / "api" / f"{key}.json"
        if path.exists():
            self.n_cached += 1
            return json.loads(path.read_text(encoding="utf-8"))
        if self.credits_used() + cost > self.max_credits:
            raise TavilyStop(f"own credit budget exhausted ({self.credits_used()}/{self.max_credits}, need {cost})")
        import time
        gap = self.min_interval_s - (time.monotonic() - self._last)
        if gap > 0:
            self.sleep(gap)
        self._last = time.monotonic()
        self.n_network += 1
        status, text = self.transport("POST", f"{URL}/{endpoint}", {"Authorization": f"Bearer {self.key}",
                                                                   "Content-Type": "application/json"}, body)
        if status in STOP_STATUS:
            raise TavilyStop(f"Tavily HTTP {status} (stopped, no retry)")
        if status != 200:
            raise RuntimeError(f"Tavily HTTP {status}")
        data = json.loads(text)
        spent = (data.get("usage") or {}).get("credits")
        self._add(int(spent) if spent is not None else cost)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return data

    def search(self, query: str, *, depth: str = "basic", max_results: int = 6, raw: bool = False,
               include_domains: list[str] | None = None, exclude_domains: list[str] | None = None,
               topic: str = "general", chunks_per_source: int | None = None, include_answer: bool = False) -> list[dict]:
        body: dict = {"query": query[:380], "search_depth": depth, "max_results": max_results, "topic": topic,
                      "include_answer": include_answer, "include_raw_content": "text" if raw else False,
                      "include_usage": True}
        if include_domains:
            body["include_domains"] = include_domains
        if exclude_domains:
            body["exclude_domains"] = exclude_domains
        if chunks_per_source and depth == "advanced":
            body["chunks_per_source"] = chunks_per_source
        data = self._post("search", body, COST.get(depth, 1))
        return [{"url": r.get("url", ""), "title": r.get("title", ""), "content": r.get("content", ""),
                 "raw": r.get("raw_content") or "", "score": r.get("score"), "date": r.get("published_date") or ""}
                for r in data.get("results", [])]

    def extract(self, urls: list[str], depth: str = "basic") -> dict[str, str]:
        body = {"urls": urls[:5], "extract_depth": depth, "format": "text", "include_usage": True}
        data = self._post("extract", body, max(1, (len(urls) + 4) // 5) * (2 if depth == "advanced" else 1))
        return {r["url"]: r.get("raw_content") or "" for r in data.get("results", [])}
