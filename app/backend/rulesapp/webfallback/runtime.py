"""Real network objects of the web fallback: Tavily with DB credit reservation, BGG / Stack Exchange clients, reranker.
Tests replace `get_deps_factory` with fakes; nothing here runs when the switch is off."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Callable

from ragrules.webfb.client import STOP_STATUS, URL, WebTavily
from ragrules.webfb.pipeline import Deps

from ..config import get_settings
from .limits import RequestCredits

# Frozen "final" scheme of reports/web_fallback_research.md (experiments/web_fallback.yaml, version `final`).
FINAL_CFG = {"name": "final", "mode": "web_only", "queries": ["{game} {q}"], "expand_llm": 1, "retry_weak": True,
             "depth": "basic", "raw": True, "window_words": 150, "overlap_words": 30, "k_windows": 6, "per_page": 3,
             "context_tokens": 2400, "api_enrich": True, "drop_digital": True, "max_completion": 1200}
HTTP_TIMEOUT_S = 30
CACHE_TTL_S = 7 * 86400


class AppTavily(WebTavily):
    """Tavily search for the application: disk cache with TTL, credits RESERVED in the DB before each network call
    (refunded when Tavily answered with an error), 30 s timeout, no retries."""

    def __init__(self, key: str, cache_dir, credits: RequestCredits, transport: Callable | None = None,
                 sleep: Callable[[float], None] | None = None, min_interval_s: float = 0.0):
        super().__init__(key, cache_dir, 10 ** 9, transport=transport or self._http, sleep=sleep,
                         min_interval_s=min_interval_s)
        self.rc = credits

    @staticmethod
    def _http(method, url, headers, body):
        import requests
        r = requests.request(method, url, headers=headers, json=body, timeout=HTTP_TIMEOUT_S)
        return r.status_code, r.text

    def _post(self, endpoint: str, body: dict, cost: int) -> dict:
        key = hashlib.sha1(json.dumps([endpoint, body], sort_keys=True).encode()).hexdigest()
        path = Path(self.dir) / "api" / f"{key}.json"
        if path.exists() and time.time() - path.stat().st_mtime < CACHE_TTL_S:
            self.n_cached += 1
            return json.loads(path.read_text(encoding="utf-8"))
        self.rc.reserve(cost)                                  # BEFORE the request
        self.n_network += 1
        # a transport exception (timeout) keeps the reservation: the request may have been charged
        status, text = self.transport("POST", f"{URL}/{endpoint}", {"Authorization": f"Bearer {self.key}",
                                                                   "Content-Type": "application/json"}, body)
        if status != 200:
            self.rc.release(cost)                              # an error response is not charged
            from ragrules.webfb.client import TavilyStop
            if status in STOP_STATUS:
                raise TavilyStop(f"Tavily HTTP {status}")
            raise RuntimeError(f"Tavily HTTP {status}")
        data = json.loads(text)
        spent = (data.get("usage") or {}).get("credits")
        if spent is not None and int(spent) > cost:
            self.rc.extra(int(spent) - cost)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return data


def _scorer(rerank):
    if rerank is not None:
        return rerank
    from ..qa import retrieval
    return retrieval.default_rerank()


def make_deps_factory():
    """-> factory(router, credits, rerank) -> Deps. Keys from Settings (.env), never logged."""
    def factory(router, credits: RequestCredits, rerank=None) -> Deps:
        from ragrules.forum.bgg import BggClient
        from ragrules.forum.common import HttpClient
        from ragrules.forum.se import SEClient
        s = get_settings()
        if not s.TAVILY_API_KEY.strip():
            raise RuntimeError("TAVILY_API_KEY is not set")
        base = Path(s.CACHE_DIR) / "webfb_app"
        http = HttpClient(base / "http", min_interval_s={"boardgamegeek.com": 5.0, "default": 1.0},
                          max_attempts=2)
        bgg = BggClient(http, env={"BGG_API_TOKEN": s.BGG_API_TOKEN}) if s.BGG_API_TOKEN.strip() else None
        se = SEClient(http, env={"STACKEXCHANGE_KEY": s.STACKEXCHANGE_KEY})
        tav = AppTavily(s.TAVILY_API_KEY.strip(), base, credits)
        model = router.model_for("chat")
        return Deps(router=router, generator=model, rewrite_model=model, scorer=_scorer(rerank), tav=tav, bgg=bgg, se=se,
                    max_completion=FINAL_CFG["max_completion"], allow_fallback=True)
    return factory
