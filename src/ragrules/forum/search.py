"""Web search API clients (tavily [default] | brave | serper | google_cse). Only thread numbers are taken from the
result URLs; search result content is never used as an answer source.

Keys come from the environment: tavily -> TAVILY_API_KEY (SEARCH_API_PROVIDER optional); other providers ->
SEARCH_API_PROVIDER + SEARCH_API_KEY (+ SEARCH_CSE_CX for google_cse). Tavily: POST https://api.tavily.com/search,
Authorization: Bearer, search_depth "basic" = 1 credit per request; a persistent request counter enforces max_requests."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from ragrules.forum.common import HttpClient, question_keywords, require_env

PROVIDERS = ("tavily", "brave", "serper", "google_cse")
_THREAD_RE = re.compile(r"boardgamegeek\.com/thread/(\d+)", re.I)


def required_env(provider: str) -> list[str]:
    if provider == "tavily":
        return ["TAVILY_API_KEY"]
    return ["SEARCH_API_KEY"] + (["SEARCH_CSE_CX"] if provider == "google_cse" else [])


def default_provider(env) -> str:
    return (env.get("SEARCH_API_PROVIDER") or "tavily").strip().lower()


def thread_ids_from_urls(urls: list[str]) -> list[str]:
    """Unique BGG thread ids in order of appearance (only `/thread/<id>` URLs; everything else is ignored)."""
    out: list[str] = []
    for u in urls:
        m = _THREAD_RE.search(u or "")
        if m and m.group(1) not in out:
            out.append(m.group(1))
    return out


class SearchClient:
    def __init__(self, http: HttpClient, provider: str | None = None, env=None, max_requests: int | None = None):
        env = os.environ if env is None else env
        self.max_requests = max_requests
        self.provider = (provider or default_provider(env)).strip().lower()
        if self.provider not in PROVIDERS:
            raise ValueError(f"SEARCH_API_PROVIDER must be one of {PROVIDERS}, got {self.provider!r}")
        self.secrets = require_env(required_env(self.provider), f"web search ({self.provider})", env)
        self.http = http

    def _counter(self) -> Path:
        return self.http.cache_dir / f"{self.provider}_requests.json"

    def requests_used(self) -> int:
        c = self._counter()
        return int(json.loads(c.read_text())["n"]) if c.exists() else 0

    def search_urls(self, query: str, n: int = 10, include_domain: str | None = None) -> list[str]:
        before = self.http.n_network
        used = self.requests_used()
        if self.max_requests is not None and used >= self.max_requests:
            raise ValueError(f"search request budget exhausted ({used}/{self.max_requests})")
        try:
            return self._search(query, n, include_domain)
        finally:
            made = self.http.n_network - before          # cached answers cost nothing; retries count
            if made:
                c = self._counter()
                c.parent.mkdir(parents=True, exist_ok=True)
                c.write_text(json.dumps({"n": used + made}))

    def _search(self, query: str, n: int, include_domain: str | None) -> list[str]:
        p, k = self.provider, self.secrets
        if p == "tavily":
            body = {"query": query, "max_results": n, "search_depth": "basic"}
            if include_domain:
                body["include_domains"] = [include_domain]
            text = self.http.request(
                "POST", "https://api.tavily.com/search", json_body=body,
                headers={"Authorization": f"Bearer {k['TAVILY_API_KEY']}", "Content-Type": "application/json"},
                namespace="search_tavily")
            return [r.get("url", "") for r in json.loads(text).get("results", [])]
        if p == "brave":
            text = self.http.request(
                "GET", "https://api.search.brave.com/res/v1/web/search", params={"q": query, "count": n},
                headers={"X-Subscription-Token": k["SEARCH_API_KEY"], "Accept": "application/json"},
                namespace="search_brave")
            return [r.get("url", "") for r in (json.loads(text).get("web") or {}).get("results", [])]
        if p == "serper":
            text = self.http.request(
                "POST", "https://google.serper.dev/search", json_body={"q": query, "num": n},
                headers={"X-API-KEY": k["SEARCH_API_KEY"], "Content-Type": "application/json"},
                namespace="search_serper")
            return [r.get("link", "") for r in json.loads(text).get("organic", [])]
        text = self.http.request(
            "GET", "https://www.googleapis.com/customsearch/v1", params={"q": query, "num": min(n, 10)},
            secret_params={"key": k["SEARCH_API_KEY"], "cx": k["SEARCH_CSE_CX"]}, namespace="search_cse")
        return [r.get("link", "") for r in json.loads(text).get("items", [])]

    def bgg_thread_ids(self, game: str, question_en: str, n: int = 10) -> list[str]:
        """Two queries: '<game> <whole question>' and '<game> <keywords>' (2 credits); hits interleaved, unique."""
        kw = " ".join(question_keywords(question_en, game, 6))
        queries = [f"{game} {question_en}"[:300]] + ([f"{game} {kw}"] if kw else [])
        lists = []
        for q in queries:
            if self.provider == "tavily":
                lists.append(thread_ids_from_urls(self.search_urls(q, n, "boardgamegeek.com")))
            else:
                lists.append(thread_ids_from_urls(self.search_urls(f"site:boardgamegeek.com {q}"[:300], n)))
        out: list[str] = []
        for i in range(max((len(x) for x in lists), default=0)):
            for lst in lists:
                if i < len(lst) and lst[i] not in out:
                    out.append(lst[i])
        return out
