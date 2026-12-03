"""P5: document type detection (standalone / expansion / appendix / standalone_compatible) with an LLM.

Step 1: first pages -> JSON {kind, base_game, evidence:{page, quote}}.
Step 2: short check "does the quote support kind=Y?" -> {supports, reason, corrected_kind}.
Step 3: match base_game to the corpus / rule-book.org API (aliases, exact slug, else LLM picks among <=5).
All LLM calls go through the router (<= 6000 tokens per request incl. max_completion_tokens).
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Callable, Iterable

from ragrules.eval.evidence_check import quote_coverage
from ragrules.llm.router import estimate_tokens

KINDS = ("standalone", "expansion", "appendix", "standalone_compatible")
MAX_REQUEST = 6000
TEXT_TOKENS = 3500
MCT_STEP1, MCT_STEP2, MCT_STEP3 = 1500, 800, 600

# normalized base-game name (as a model may write it) -> api id. Extend as needed.
ALIASES: dict[str, str] = {
    "the settlers of catan": "catan",
    "settlers of catan": "catan",
    "catan": "catan",
    "die siedler von catan": "catan",
    "babel": "7-wonders-babel",
    "7 wonders babel": "7-wonders-babel",
    "seven wonders": "7-wonders",
    "seven wonders duel": "7-wonders-duel",
    "the cure": "pandemic-the-cure",
}

DEFINITIONS = """Document types:
- standalone: a complete game that is played on its own (it may be part of a series, but needs no other game).
- expansion: needs a base game to be played; adds cards/rules/components to it.
- appendix: a supplement to a game or expansion (card/icon glossary, solo mode, promo, clarifications); it is not played by itself.
- standalone_compatible: a complete game that can be played on its own AND can be combined with a base game (for example the text says it can be played "with the base game or on its own")."""


def _json_obj(text: str) -> dict | None:
    """Parse a JSON object from a model reply (tolerates ```json fences and surrounding text)."""
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I)
    try:
        v = json.loads(t)
        return v if isinstance(v, dict) else None
    except ValueError:
        pass
    i, j = t.find("{"), t.rfind("}")
    if i >= 0 and j > i:
        try:
            v = json.loads(t[i:j + 1])
            return v if isinstance(v, dict) else None
        except ValueError:
            return None
    return None


def norm_kind(v) -> str | None:
    if not isinstance(v, str):
        return None
    k = v.strip().lower().replace("-", "_").replace(" ", "_")
    return k if k in KINDS else None


def slugify(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def norm_name(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(rulebook|rule book|rules|rulebooks)\b", " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def truncate_tokens(text: str, max_tokens: int) -> str:
    import tiktoken

    enc = tiktoken.get_encoding("o200k_base")
    ids = enc.encode(text, disallowed_special=())
    return text if len(ids) <= max_tokens else enc.decode(ids[:max_tokens])


def _fit(messages_fn: Callable[[str], list[dict]], text: str, mct: int) -> list[dict]:
    """Shrink text until estimated prompt + max_completion_tokens <= 6000."""
    limit = TEXT_TOKENS
    while True:
        msgs = messages_fn(truncate_tokens(text, limit))
        if estimate_tokens(msgs) + mct <= MAX_REQUEST or limit < 200:
            return msgs
        limit = int(limit * 0.9)


def step1_messages(title: str, text: str) -> list[dict]:
    sys_p = ("You classify board-game rulebooks. Read the first pages of a rulebook and decide the document type.\n"
             + DEFINITIONS +
             '\nAnswer with JSON only: {"kind": one of standalone|expansion|appendix|standalone_compatible, '
             '"base_game": name of the game it extends/belongs to, or null for standalone, '
             '"evidence": {"page": int, "quote": a VERBATIM sentence copied from the text that supports your decision}}.')
    user = f"Document title: {title}\n\nFirst pages (text layer):\n{text}"
    return [{"role": "system", "content": sys_p}, {"role": "user", "content": user}]


def step2_messages(title: str, kind: str, quote: str) -> list[dict]:
    sys_p = (DEFINITIONS + '\nCheck a classification. Answer with JSON only: {"supports": true|false, "reason": short string, '
             '"corrected_kind": standalone|expansion|appendix|standalone_compatible or null}. '
             "Set corrected_kind only when the quote does not support the kind.")
    user = f'Document title: {title}\nQuote: "{quote}"\nDoes this quote support the conclusion kind={kind}?'
    return [{"role": "system", "content": sys_p}, {"role": "user", "content": user}]


def step3_messages(base_game: str, candidates: list[tuple[str, str]]) -> list[dict]:
    lst = "\n".join(f"{i}: {t} ({a})" for i, (a, t) in enumerate(candidates))
    sys_p = ('Pick which candidate is the board game named by the query (the base game itself, not an expansion '
             'of it, unless the query names that expansion). Answer with JSON only: {"choice": index or null, '
             '"confident": true|false}. Use null if none matches.')
    return [{"role": "system", "content": sys_p},
            {"role": "user", "content": f"Query: {base_game}\nCandidates:\n{lst}"}]


class Usage:
    def __init__(self) -> None:
        self.prompt = self.completion = self.reasoning = self.calls = 0
        self.latency = 0.0
        self.models: set[str] = set()

    def add(self, r) -> None:
        self.prompt += r.prompt_tokens
        self.completion += r.completion_tokens
        self.reasoning += r.reasoning_tokens
        self.latency += r.latency_s
        self.calls += 1
        self.models.add(r.model)

    def as_dict(self) -> dict:
        return {"prompt": self.prompt, "completion": self.completion, "reasoning": self.reasoning,
                "calls": self.calls, "latency_s": round(self.latency, 3), "models": sorted(self.models)}


def _ask(router, model, messages, mct, op, effort, usage: Usage) -> dict | None:
    r = router.complete(model, messages, mct, op, reasoning_effort=effort,
                        response_format={"type": "json_object"})
    usage.add(r)
    return _json_obj(r.text)


def check_quote(quote: str, pages: list[str]) -> tuple[bool, int | None, float]:
    """Verbatim check against the text layer: coverage >= 0.8 on some page. Returns (ok, page_no, coverage)."""
    if not quote or not quote.strip():
        return False, None, 0.0
    best, best_i = 0.0, None
    for i, p in enumerate(pages):
        try:
            c = quote_coverage(quote, p)
        except ValueError:
            return False, None, 0.0
        if c > best:
            best, best_i = c, i + 1
    return best >= 0.8 - 1e-9, best_i, best


def cached_search(query: str, cache_dir: str | Path = "cache/api_search", search_fn=None) -> list:
    """rule-book.org search with a file cache; returns list of (api_id, title)."""
    cache_dir = Path(cache_dir)
    p = cache_dir / (hashlib.sha256(query.lower().encode()).hexdigest()[:20] + ".json")
    if p.exists():
        return [tuple(x) for x in json.loads(p.read_text(encoding="utf-8"))]
    if search_fn is None:
        from ragrules.corpus import api

        search_fn = api.search
    res = [(e.api_id, e.title) for e in search_fn(query)]
    cache_dir.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    return res


def match_base(base_game: str | None, doc_id: str, router, model: str, usage: Usage,
               search_fn: Callable[[str], list] | None = None, known_ids: Iterable[str] = (),
               effort: str | None = None, cache_dir="cache/api_search") -> tuple[dict | None, str]:
    """Return (match {api_id,title,how} | None, reason)."""
    if not base_game or not base_game.strip():
        return None, "no base_game"
    known = set(known_ids)
    nm = norm_name(base_game)
    want = ALIASES.get(nm) or slugify(base_game)
    how = "alias" if nm in ALIASES else "slug"
    try:
        cands: list[tuple[str, str]] = []
        for q in dict.fromkeys([base_game, want]):
            for a, t in cached_search(q, cache_dir, search_fn):
                if a != doc_id and (a, t) not in cands:
                    cands.append((a, t))
        api_err = None
    except Exception as e:  # noqa: BLE001  a network failure must not break classification
        cands, api_err = [], f"{type(e).__name__}: {str(e)[:100]}"
    ids = {a: t for a, t in cands}
    if want in ids:
        return {"api_id": want, "title": ids[want], "how": how}, "ok"
    if want in known and want != doc_id:
        return {"api_id": want, "title": want, "how": how + "_registry"}, "ok"
    for a, t in cands:
        if norm_name(t) == nm:
            return {"api_id": a, "title": t, "how": "title"}, "ok"
    if not cands:
        return None, f"no candidates ({api_err or 'empty search'})"
    top = cands[:5]
    d = _ask(router, model, step3_messages(base_game, top), MCT_STEP3, "doctype_step3", effort, usage)
    if not d or d.get("choice") is None:
        return None, "llm: no candidate matches"
    try:
        a, t = top[int(d["choice"])]
    except (ValueError, TypeError, IndexError):
        return None, "llm: invalid choice"
    if d.get("confident") is False:
        return None, f"llm: not confident (best {a})"
    return {"api_id": a, "title": t, "how": "llm"}, "ok"


def classify_document(doc: dict, first_pages_text: list[str] | str, router, model: str,
                      reasoning_effort: str | None = "low", search_fn=None, known_ids: Iterable[str] = (),
                      cache_dir="cache/api_search") -> dict:
    """doc: needs `id` and `title`. first_pages_text: list of page texts (preferred) or one string."""
    pages = [first_pages_text] if isinstance(first_pages_text, str) else list(first_pages_text)
    joined = "\n\n".join(f"[Page {i + 1}]\n{p}" for i, p in enumerate(pages))
    title = doc.get("title") or doc["id"]
    usage = Usage()
    out: dict = {"document_id": doc["id"], "kind": None, "base_game": None, "evidence": None,
                 "evidence_not_found": True, "check": None, "final_kind": None, "base_match": None,
                 "base_reason": None, "base_document_id": None, "error": None}

    msgs = _fit(lambda t: step1_messages(title, t), joined, MCT_STEP1)
    d = _ask(router, model, msgs, MCT_STEP1, "doctype_step1", reasoning_effort, usage)
    kind = norm_kind((d or {}).get("kind"))
    if d is None or kind is None:
        out["error"] = "step1: unparseable or invalid kind"
        out["usage"] = usage.as_dict()
        return out
    ev = d.get("evidence") if isinstance(d.get("evidence"), dict) else {}
    quote = str(ev.get("quote") or "")
    ok, found_page, cov = check_quote(quote, pages)
    out.update(kind=kind, base_game=d.get("base_game") or None,
               evidence={"page": found_page or ev.get("page"), "quote": quote, "coverage": round(cov, 3)},
               evidence_not_found=not ok)

    final = kind
    d2 = _ask(router, model, step2_messages(title, kind, quote), MCT_STEP2, "doctype_step2",
              reasoning_effort, usage)
    if d2 is None:
        out["check"] = {"supports": None, "reason": "step2 unparseable", "corrected_kind": None}
    else:
        sup = d2.get("supports")
        corr = norm_kind(d2.get("corrected_kind"))
        out["check"] = {"supports": sup if isinstance(sup, bool) else None,
                        "reason": str(d2.get("reason") or "")[:300], "corrected_kind": corr}
        if sup is False and corr and corr != kind:
            final = corr
    out["final_kind"] = final

    if final != "standalone" and out["base_game"]:
        m, why = match_base(out["base_game"], doc["id"], router, model, usage, search_fn, known_ids,
                            reasoning_effort, cache_dir)
        out["base_match"], out["base_reason"] = m, why
        out["base_document_id"] = m["api_id"] if m else None
    elif final != "standalone":
        out["base_reason"] = "no base_game in answer"
    out["usage"] = usage.as_dict()
    return out
