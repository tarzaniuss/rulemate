"""Shared pieces: cache key, JSON generation with one retry, request-size guard."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any, Sequence

from pydantic import BaseModel, ValidationError

from ragrules.eval.evidence_check import quote_coverage
from ragrules.llm.router import SmallerRequestNeeded, TransportError, estimate_tokens
from ragrules.textnorm import words

from .. import budget as caps

MAX_REQUEST_TOKENS = 6000    # default cap; the cap of the model that is called (budget.model_cap) can be bigger
REQUEST_SAFETY = 80          # same margin as qa/generation.py: the router's estimate may differ slightly from ours
QUOTE_THRESHOLD = 0.8
MIN_QUOTE_WORDS = 3
GUARD_COMPLETION = 1600      # largest max_completion_tokens in the content chain (gpt-oss)
CONTEXT_BUDGET = 3500        # tokens of rule fragments in one generation request
JSON_MODE = {"type": "json_object"}


STYLE_RULE = (
    "STYLE: explain in plain, natural {lang}, like an experienced player telling a friend at the table. Use short "
    "sentences and your own simple words; do NOT copy or calque the wording of the rules (no word-for-word "
    "translation). The text must be grammatically correct {lang} (check agreement of gender, number and case). "
    "Keep game terms as the rules use them. FACTS come ONLY from the excerpts: do not add, generalise or guess. "
    "TERMINOLOGY: when the language of your text differs from the language of the excerpts, write game terms "
    "(components, actions, phases, states, names of rules) as one natural {lang} translation and use the SAME variant "
    "every time; NEVER add the original term in parentheses. Never invent different translations of one term. If the "
    "excerpts contain an established translation (the document is in {lang}), use it. Do not translate proper names "
    "of cards, factions or characters: keep them as in the original. "
    "Quotes (\"quote\") always stay verbatim in the original language."
)
QUOTE_RULE = (
    '"quote": the COMPLETE supporting passage (whole step or sentence(s), as long as needed) copied VERBATIM, character by character, from the '
    "excerpt that supports the statement, in the language of the excerpt (never translate or paraphrase it). "
    '"document_id" and "page" are copied from that excerpt\'s header [doc=<id> page=<n>]. If you cannot copy a '
    "phrase exactly, set quote to null."
)

QUOTE_RULE_SHORT = (
    '"quote": the COMPLETE passage of the excerpt that fully supports the statement, copied VERBATIM, character by '
    "character, in the language of the excerpt (never translate or paraphrase it): for a step of a numbered or lettered "
    "list the WHOLE step including its follow-up sentences, otherwise the sentence or paragraph; as long as needed, never "
    "cut before a number, condition or exception that the statement uses. "
    "\"document_id\" and \"page\" are copied from that excerpt's header [doc=<id> page=<n>]. If you cannot copy a "
    "phrase exactly, set quote to null."
)

TRANSLATION_RULE = (
    '"quote_translation": a translation of "quote" into {lang}. It must be faithful in meaning and EXACT in numbers, '
    "names and game terms: do not add or drop any content, do not paraphrase or summarise. Use the known translations "
    "of game terms (the same {lang} variants as in your text); do not translate names of cards, factions, characters or "
    'of the game. If {lang} is the language of the excerpt (no translation needed) or "quote" is null, set it to null.'
)


_PAREN = re.compile(r"\s*\(([^()]{1,60})\)")
_WORD = re.compile(r"\w+", re.UNICODE)


def _same_root(a: str, b: str) -> bool:
    """Two word forms of one word: a common beginning of >= 3 letters covering >= 60% of the shorter one."""
    a, b = a.lower(), b.lower()
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    return n >= 3 and n >= 0.6 * min(len(a), len(b))


def drop_echo_parens(text: str) -> str:
    """Remove a parenthesis that only repeats the words right before it ("суді (суд)"): the "original term in
    parentheses" rule is for documents in another language; for a document in the text language it adds nothing.
    Parentheses that say something new ("Чорна команда (мафія)") stay. Call only when the sources are in the text language."""
    def repl(m: re.Match) -> str:
        inner = _WORD.findall(m.group(1))
        before = _WORD.findall(text[max(0, m.start() - 80):m.start()])[-4:]
        if inner and before and all(any(_same_root(w, p) for p in before) for w in inner):
            return ""
        return m.group(0)
    return _PAREN.sub(repl, text) if text else text


_FOREIGN_PAREN = re.compile(r"\s*\(([^()\n]{1,120})\)")


def drop_foreign_parens(text: str) -> str:
    """Remove parentheses whose letters are all in another script than the text ("жетон (power counter)" ->
    "жетон"): content shows translated terms only, the originals are in the rule quotes. Parentheses with digits only
    or in the text's own script stay."""
    from ..qa.origterms import _scripts, dominant_script
    own = dominant_script(text or "")
    if not text or not own:
        return text
    def repl(m: re.Match) -> str:
        sc = _scripts(m.group(1))
        return "" if sc and own not in sc else m.group(0)
    return _FOREIGN_PAREN.sub(repl, text)


def translation_context(db, game_id: int, used: Sequence[Any], lang: str) -> tuple[set[str], dict]:
    """(documents already in `lang` -> no translation, remembered term translations of the game)."""
    from sqlalchemy import select
    from .. import models as m
    from ..qa import terms
    same = {d.id for d in db.scalars(select(m.Document).where(m.Document.id.in_({c.document_id for c in used})))
            if d.language == lang}
    return same, terms.load_memory(db, game_id, lang)


def verify_quote(quote: str | None, document_id: str | None, page: int | None, chunks: Sequence[Any]
                 ) -> tuple[str, str, int] | None:
    """Verified quote -> (quote, document_id, page): coverage >= 80% of quote words in a fragment of the same document
    (any document if document_id is unknown); the page is corrected to a page of the matching fragment. Else None."""
    if not quote or len(words(quote)) < MIN_QUOTE_WORDS:
        return None
    best, best_c = 0.0, None
    for c in chunks:
        if document_id is not None and c.document_id != document_id:
            continue
        cov = quote_coverage(quote, c.text)
        if cov > best + 1e-9 or (abs(cov - best) <= 1e-9 and best_c is not None and page in c.pages
                                 and page not in best_c.pages):
            best, best_c = cov, c
    if best_c is None or best < QUOTE_THRESHOLD - 1e-9:
        return None
    return quote.strip(), best_c.document_id, (page if page in best_c.pages else min(best_c.pages or [1]))


class ContentGenerationError(Exception):
    """Invalid JSON / schema twice in a row."""


def cache_key(game_id: int, kind: str, docs_sorted: Sequence[str], params: dict[str, Any] | None, lang: str,
              prompt_version: str) -> str:
    """Stable sha256 hex key (SPEC 7): game, kind, sorted document set, parameters, language, prompt version."""
    payload = {"game_id": game_id, "kind": kind, "docs": sorted(docs_sorted), "params": params or {},
               "lang": lang, "prompt_version": prompt_version}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


@dataclass
class Generated:
    obj: BaseModel
    model: str
    provider: str
    fallback_used: bool
    retried: bool
    prompt_tokens: int
    completion_tokens: int
    request_tokens: int
    salvaged: bool = False    # the JSON was cut off (finish_reason=length) and only the complete elements were kept
    info: dict = field(default_factory=dict)    # generator-specific statistics (quiz: calls, dropped questions)


_TRAILING_COMMA = re.compile(r",(\s*[}\]])")
_BARE_MEMBER = re.compile(r'"[^"\n]{1,40}"\s*:')     # `"question": ...` where an object should start


def _extract_json(text: str) -> Any:
    """Strict-first parse with lenient repair of the known failure classes: a code fence, reasoning / prose around the
    object, trailing commas. (Truncated or structurally broken JSON is handled by salvage_list.)"""
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[4:] if t.lower().startswith("json") else t
    t = t.strip()
    try:
        return json.loads(t)
    except ValueError as first:
        a, b = t.find("{"), t.rfind("}")
        cand = t[a:b + 1] if 0 <= a < b else t
        for c in (cand, _TRAILING_COMMA.sub(r"\1", cand)):
            try:
                return json.loads(c)
            except ValueError:
                continue
        raise first


def _list_key(schema: type[BaseModel]) -> str | None:
    for name, f in schema.model_fields.items():
        if getattr(f.annotation, "__origin__", None) is list:
            return name
    return None


def salvage_list(text: str, schema: type[BaseModel]) -> BaseModel | None:
    """Truncated / broken JSON: keep every COMPLETE element of the schema's main list (paragraphs/items/questions).
    Returns the validated object (elements that fail validation are dropped) or None if nothing complete was found."""
    key = _list_key(schema)
    if key is None:
        return None
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[4:] if t.lower().startswith("json") else t
    mt = re.search(r'"%s"\s*:\s*\[' % re.escape(key), t)
    if not mt:
        return None
    dec, pos, elems = json.JSONDecoder(), mt.end(), []
    while True:
        while pos < len(t) and t[pos] in " \t\r\n,":
            pos += 1
        if pos >= len(t) or t[pos] == "]":
            break
        try:
            if t[pos] != "{" and _BARE_MEMBER.match(t, pos):
                # an object that lost its opening brace (`}, "question": ...`): put it back, continue after the object
                el, end = dec.raw_decode("{" + t[pos:])
                pos += end - 1
            else:
                el, pos = dec.raw_decode(t, pos)
        except ValueError:
            break       # the cut-off (incomplete) element
        if isinstance(el, dict):     # a stray string / number between the objects is skipped
            elems.append(el)
    good = []
    for el in elems:
        try:
            schema.model_validate({key: [el]})
            good.append(el)
        except ValidationError:
            continue
    return schema.model_validate({key: good}) if good else None


def sanitize(obj: BaseModel) -> BaseModel:
    """Garbled model output (U+FFFD in a translation) is dropped to null instead of being shown."""
    key = _list_key(type(obj))
    for el in (getattr(obj, key, []) if key else []):
        qt = getattr(el, "quote_translation", None)
        if qt and "�" in qt:
            el.quote_translation = None
    return obj


def generate_json(router, role: str, messages: list[dict], schema: type[BaseModel], operation: str,
                  max_completion: int = GUARD_COMPLETION, model: str | None = None,
                  max_wait_s: float | None = None, cap: int | None = None, exclude: Sequence[str] = ()) -> Generated:
    """One router call (role model or `model`, fallback on, per-model params); invalid JSON/schema -> ONE retry -> error.
    `model`/`max_wait_s` are used by the quality-gate retry (alternative model, longer per-minute wait)."""
    pinned = model is not None
    model = model or router.model_for(role)
    cap = MAX_REQUEST_TOKENS if cap is None else cap
    if estimate_tokens(messages) + max_completion + REQUEST_SAFETY > cap:
        raise ValueError(f"content request exceeds the {cap}-token cap")

    def call(msgs, use_cache):
        # reasoning_effort=low explicitly (not the per-model medium from the yaml): with medium, gpt-oss-120b spends the
        # whole 1600-token completion on reasoning and Groq answers 400 json_validate_failed (S4 smoke, 10.10.2026)
        return router.complete(model, msgs, max_completion, operation, temperature=0, reasoning_effort="low",
                               response_format=JSON_MODE, use_cache=use_cache, allow_fallback=True,
                               use_model_params=False, max_wait_s=max_wait_s,
                               prefer_available=False if pinned else None, exclude=list(exclude))

    pt = ct = 0
    err = ""
    cut = False       # the previous attempt hit the completion cap (finish_reason=length)
    for attempt in (0, 1):
        msgs = messages if attempt == 0 else messages + [{"role": "user", "content": (
            "Your previous reply was cut off before the JSON object was complete. Reply again with ONLY the JSON object, "
            "shorter: fewer items and shorter texts, so that it fits." if cut else
            "Your previous reply was not a valid JSON object of the required shape. "
            "Reply again with ONLY that JSON object.")}]
        try:
            r = call(msgs, attempt == 0)
        except TransportError as e:
            if e.status != 400:      # provider could not produce valid JSON: counts as an invalid attempt
                raise
            err = str(e)[:300]
            continue
        pt += r.prompt_tokens
        ct += r.completion_tokens
        cut = r.finish_reason == "length"
        try:
            obj, salvaged = schema.model_validate(_extract_json(r.text)), False
        except (ValueError, ValidationError) as e:   # json.JSONDecodeError is a ValueError
            err = str(e)[:300]
            obj, salvaged = salvage_list(r.text, schema), True      # cut-off JSON: keep all complete elements
            if obj is None:
                continue
        return Generated(sanitize(obj), r.model, r.provider, r.fallback_from is not None, attempt == 1, pt, ct,
                         estimate_tokens(msgs), salvaged)
    raise ContentGenerationError(f"model returned invalid JSON twice: {err}")


@dataclass
class CapState:
    cap: int
    exclude: list[str]
    completion: int


def generate_capped(router, role: str, model: str | None, build, schema: type[BaseModel], operation: str,
                    max_wait_s: float | None = None) -> tuple[Generated, Any, list[dict], CapState]:
    """generate_json for a request built for the cap of the model that is called. `build(cap)` -> (messages, used,
    max_completion). If that model fails and only fallbacks with a smaller cap are left, the request is rebuilt for the
    smaller cap (lowest-priority fragments trimmed) and sent to the remaining candidates. Returns (generated, used,
    messages, state)."""
    cap = caps.model_cap(router, model, role)
    exclude: list[str] = []
    while True:
        msgs, used, completion = build(cap)
        try:
            g = generate_json(router, role, msgs, schema, operation, completion, model=model, max_wait_s=max_wait_s,
                              cap=cap, exclude=exclude)
        except SmallerRequestNeeded as e:
            if e.cap >= cap:
                raise (e.cause or e)
            cap = e.cap
            exclude.extend(t for t in e.tried if t not in exclude)
            continue
        return g, used, msgs, CapState(cap, exclude, completion)
