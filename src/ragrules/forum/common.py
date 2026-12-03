"""Shared helpers of the forum experiment: env check, HTTP with rate limit + disk cache, HTML cleaning, chunking.

Secrets: values come only from the environment (python-dotenv is loaded by the scripts). They are never part of
cache keys, error messages or logs; only variable NAMES are ever printed."""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import time
from pathlib import Path
from typing import Callable

CACHE_DIR = Path("cache/forum")


class MissingConfig(RuntimeError):
    """Required environment variables are absent. Message lists NAMES only."""

    def __init__(self, names: list[str], what: str):
        self.names = list(names)
        super().__init__(f"{what}: missing environment variable(s) in .env: {', '.join(self.names)}")


def require_env(names: list[str], what: str, env=None) -> dict[str, str]:
    env = os.environ if env is None else env
    missing = [n for n in names if not (env.get(n) or "").strip()]
    if missing:
        raise MissingConfig(missing, what)
    return {n: env[n].strip() for n in names}


class ForumHTTPError(RuntimeError):
    def __init__(self, status: int, where: str):
        self.status = status
        super().__init__(f"HTTP {status} from {where}")


def _default_transport(method, url, params, headers, body, timeout=30):
    import requests
    r = requests.request(method, url, params=params, headers=headers, json=body, timeout=timeout)
    return r.status_code, r.text, dict(r.headers)


class HttpClient:
    """GET/POST with per-host minimum interval, retry on 202/429/5xx, and a disk cache of 200 responses.

    transport(method, url, params, headers, json_body) -> (status, text, response_headers); injectable for tests.
    `secret_params` / `headers` are sent but excluded from the cache key."""

    def __init__(self, cache_dir=CACHE_DIR, min_interval_s: dict | float = 1.0, transport: Callable | None = None,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic,
                 max_attempts: int = 4):
        self.cache_dir = Path(cache_dir)
        self.min_interval = min_interval_s
        self.transport = transport or _default_transport
        self.sleep, self.clock = sleep, clock
        self.max_attempts = max_attempts
        self._last: dict[str, float] = {}
        self.n_network = 0
        self.n_cached = 0

    def _interval(self, host: str) -> float:
        if isinstance(self.min_interval, dict):
            return float(self.min_interval.get(host, self.min_interval.get("default", 1.0)))
        return float(self.min_interval)

    def _wait(self, host: str) -> None:
        gap = self._interval(host) - (self.clock() - self._last.get(host, -1e9))
        if gap > 0:
            self.sleep(gap)
        self._last[host] = self.clock()

    def request(self, method: str, url: str, params: dict | None = None, secret_params: dict | None = None,
                headers: dict | None = None, json_body: dict | None = None, namespace: str = "http") -> str:
        host = re.sub(r"^https?://", "", url).split("/")[0]
        key = hashlib.sha1(json.dumps([method, url, sorted((params or {}).items()), json_body],
                                      sort_keys=True, default=str).encode()).hexdigest()
        path = self.cache_dir / namespace / f"{key}.txt"
        if path.exists():
            self.n_cached += 1
            return path.read_text(encoding="utf-8")
        allp = {**(params or {}), **(secret_params or {})}
        for attempt in range(1, self.max_attempts + 1):
            self._wait(host)
            self.n_network += 1
            status, text, rh = self.transport(method, url, allp or None, headers or {}, json_body)
            if status == 200:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
                return text
            if status in (202, 429, 500, 502, 503, 504) and attempt < self.max_attempts:
                ra = (rh or {}).get("Retry-After") or (rh or {}).get("retry-after")
                try:
                    wait = min(float(ra), 120.0)
                except (TypeError, ValueError):
                    wait = min(5.0 * 2 ** (attempt - 1), 60.0)
                self.sleep(wait)
                continue
            raise ForumHTTPError(status, host)
        raise ForumHTTPError(0, host)


# ---- text helpers ----------------------------------------------------------------------------------------
_TAG = re.compile(r"<[^>]+>")
_BR = re.compile(r"<\s*(br\s*/?|/p|/li|/div|/blockquote|/h\d)\s*>", re.I)
_WS = re.compile(r"[ \t\r\f\v ]+")


def html_to_text(s: str | None) -> str:
    """HTML (SE bodies, BGG bodies with entities) -> plain text; code blocks kept as text; links dropped."""
    if not s:
        return ""
    s = html.unescape(s)                 # BGG bodies are double-encoded: &lt;br/&gt; -> <br/>
    s = _BR.sub("\n", s)
    s = _TAG.sub("", s)
    s = html.unescape(s)
    lines = [_WS.sub(" ", ln).strip() for ln in s.split("\n")]
    out = "\n".join(ln for ln in lines if ln)
    return out.strip()


def chunk_words(text: str, max_words: int = 150, overlap: int = 25) -> list[str]:
    """Word-window chunks of at most max_words words (overlap between neighbours); paragraphs are not split mid-word."""
    words = text.split()
    if not words:
        return []
    if len(words) <= max_words:
        return [" ".join(words)]
    step = max(1, max_words - overlap)
    out = []
    for i in range(0, len(words), step):
        out.append(" ".join(words[i:i + max_words]))
        if i + max_words >= len(words):
            break
    return out


def parse_excluded_ids(source_thread_id: str | None, source_url: str | None = None) -> dict[str, set[str]]:
    """Ids to drop from forum results: {'bgg': {thread ids}, 'se': {question ids}}.
    'bgg:123' / 'se:456' are source-specific; a bare number is excluded from both sources (conservative).
    Thread/question ids in source_url are added too."""
    ex: dict[str, set[str]] = {"bgg": set(), "se": set()}
    v = (source_thread_id or "").strip()
    if v:
        m = re.fullmatch(r"(bgg|se)\s*[:/-]\s*(\d+)", v, re.I)
        if m:
            ex[m.group(1).lower()].add(m.group(2))
        elif re.fullmatch(r"\d+", v):
            ex["bgg"].add(v)
            ex["se"].add(v)
        else:
            for m in re.finditer(r"/thread/(\d+)", v):
                ex["bgg"].add(m.group(1))
    u = source_url or ""
    for m in re.finditer(r"boardgamegeek\.com/thread/(\d+)", u):
        ex["bgg"].add(m.group(1))
    for m in re.finditer(r"stackexchange\.com/(?:q|questions)/(\d+)", u):
        ex["se"].add(m.group(1))
    return ex


# ---- keyword queries (forum search engines AND all terms: a whole sentence finds nothing on Stack Exchange) ----
_STOP = frozenset("""a about above after again all also am an and any are as at be because been before being between both
but by can could did do does doing done don down during each either else even ever every few for from further get gets
had has have having he her here hers him his how i if in into is it its itself just may me might more most much must my
no nor not of off on once only or other our out over own per same shall she should so some such than that the their them
then there these they this those through to too under until up upon us use used using very was we were what when where
whether which while who whom whose why will with within without would you your yours""".split())


def question_keywords(text: str, game: str = "", max_words: int = 6) -> list[str]:
    """Content words of a question (no stopwords, no game-name words), original order, unique, longest-first on cut."""
    from ragrules.textnorm import normalize
    skip = set(normalize(game).split())
    seen: list[str] = []
    for w in normalize(text).split():
        if w in _STOP or w in skip or len(w) < 3 or w.isdigit() or w in seen:
            continue
        seen.append(w)
    if len(seen) > max_words:                      # keep the longest (most specific) words, in original order
        keep = set(sorted(seen, key=lambda w: (-len(w), seen.index(w)))[:max_words])
        seen = [w for w in seen if w in keep]
    return seen


def name_in_text(game: str, text: str) -> bool:
    """Normalized game name occurs as a whole-word phrase in text."""
    from ragrules.textnorm import normalize
    g = normalize(game)
    return bool(g) and f" {g} " in f" {normalize(text)} "
