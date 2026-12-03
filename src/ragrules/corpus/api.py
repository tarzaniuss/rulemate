"""rule-book.org API client.

Real format (checked 2026-10-07):
  GET https://api.rule-book.org/games?search=<text>  ->  {"results": [{"id": <slug>, "name": str,
      "link": <PDF url on cdn.1j1ju.com>, "language": "en"}, ...]}
  - `search` is required (400 "Search is required" otherwise); the match is fuzzy, results are not
    only exact hits, and the search term may be a slug.
  - There is NO get-by-id endpoint (GET /games/<slug> -> 404), so get(api_id) = search(api_id) and
    take the result whose `id` equals api_id exactly.
  - `language` is unreliable (French/other rulebooks are labelled "en"); we detect language ourselves.
Politeness: timeout, at most 1 request/second, retries on 5xx / network errors.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import requests

BASE_URL = "https://api.rule-book.org/games"
MIN_INTERVAL_S = 1.0
TIMEOUT_S = 30
RETRIES = 3
_last_call = 0.0


@dataclass
class GameEntry:
    api_id: str
    title: str
    pdf_url: str | None
    api_language: str | None


def throttle() -> None:
    global _last_call
    wait = MIN_INTERVAL_S - (time.monotonic() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.monotonic()


def request_with_retry(url: str, session=requests, **kw) -> requests.Response:
    """GET with throttle, timeout and retries on 5xx / connection errors."""
    last_exc: Exception | None = None
    for attempt in range(RETRIES):
        throttle()
        try:
            r = session.get(url, timeout=TIMEOUT_S, **kw)
            if r.status_code < 500:
                return r
            last_exc = requests.HTTPError(f"HTTP {r.status_code}")
        except requests.RequestException as e:
            last_exc = e
        time.sleep(2 ** attempt)
    raise RuntimeError(f"request failed after {RETRIES} tries: {last_exc}")


def parse_results(payload: dict) -> list[GameEntry]:
    out = []
    for it in (payload or {}).get("results", []) or []:
        if not isinstance(it, dict) or not it.get("id"):
            continue
        out.append(GameEntry(api_id=it["id"], title=it.get("name") or it["id"],
                             pdf_url=it.get("link") or None, api_language=it.get("language")))
    return out


def search(query: str, session=requests) -> list[GameEntry]:
    r = request_with_retry(BASE_URL, session=session, params={"search": query})
    r.raise_for_status()
    return parse_results(r.json())


def get(api_id: str, session=requests) -> GameEntry | None:
    for e in search(api_id, session=session):
        if e.api_id == api_id:
            return e
    return None
