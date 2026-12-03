"""BGG XML API 2 search/thing with Bearer token, 5 s spacing, disk cache cache/bgg, and a daily request budget.
The token comes from env BGG_API_TOKEN (loaded from .env by the script) and is never logged or cached."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Callable

from ragrules.forum.common import HttpClient, require_env

from . import match

BASE = "https://boardgamegeek.com/xmlapi2"
CACHE = Path(__file__).resolve().parents[4] / "cache" / "bgg"


class BudgetExceeded(RuntimeError):
    pass


def _default_transport(method, url, params, headers, body, timeout=30):
    import requests
    r = requests.request(method, url, params=params, headers=headers, timeout=timeout)
    return r.status_code, r.text, dict(r.headers)


class BggFetcher:
    def __init__(self, token: str | None = None, transport: Callable | None = None, cache_dir: Path = CACHE,
                 min_interval_s: float = 5.0, max_requests_per_day: int = 60, sleep=None, count_file: Path | None = None):
        self.token = token if token is not None else require_env(["BGG_API_TOKEN"], "BoardGameGeek XML API 2")["BGG_API_TOKEN"]
        self.cache_dir = Path(cache_dir)
        self.max = max_requests_per_day
        self.count_file = Path(count_file) if count_file is not None else self.cache_dir / "requests_count.json"
        kw = {"sleep": sleep} if sleep else {}
        self.http = HttpClient(cache_dir=self.cache_dir, min_interval_s=min_interval_s,
                               transport=self._counting(transport or _default_transport), **kw)

    def _counting(self, inner):
        def t(method, url, params, headers, body, *a, **k):
            n = self._count() + 1
            if n > self.max:
                raise BudgetExceeded(f"daily BGG request budget {self.max} reached")
            self._save(n)
            return inner(method, url, params, headers, body, *a, **k)
        return t

    def _count(self) -> int:
        try:
            d = json.loads(self.count_file.read_text())
            return int(d["n"]) if d.get("date") == str(date.today()) else 0
        except (OSError, ValueError, KeyError):
            return 0

    def _save(self, n: int) -> None:
        self.count_file.parent.mkdir(parents=True, exist_ok=True)
        self.count_file.write_text(json.dumps({"date": str(date.today()), "n": n}))

    def _get(self, path: str, params: dict, ns: str) -> str:
        return self.http.request("GET", f"{BASE}/{path}", params=params,
                                 headers={"Authorization": f"Bearer {self.token}"}, namespace=ns)

    def search(self, query: str, exact: bool) -> list[dict]:
        p = {"query": query, "type": "boardgame"}
        if exact:
            p["exact"] = "1"
        return match.parse_search_xml(self._get("search", p, "search"))

    def things(self, ids: list[int], stats: bool = True) -> list[dict]:
        if not ids:
            return []
        p = {"id": ",".join(str(i) for i in ids)}
        if stats:
            p["stats"] = "1"
        return match.parse_thing_xml(self._get("thing", p, "thing"))


def find_candidates(fetcher: BggFetcher, title: str, limit: int = 3) -> list[dict]:
    """search exact -> (if nothing) non-exact; then ONE thing call for the top `limit` ids. -> thing dicts."""
    q = match.clean_title(title)
    hits = fetcher.search(q, exact=True)
    if not hits:
        hits = fetcher.search(q, exact=False)
    ids: list[int] = []
    for h in hits:
        if h["id"] not in ids:
            ids.append(h["id"])
    return fetcher.things(ids[:limit])
