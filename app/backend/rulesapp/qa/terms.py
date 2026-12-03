"""Term-meaning questions ("що таке X?", "what is X?", "co to jest X?"): rule-based detector (no LLM), one short
service-model call for search-term equivalents in the language of the rules, multi-query retrieval (term mode only)."""
from __future__ import annotations

import json
import re
from typing import Sequence

from sqlalchemy.orm import Session

from . import generation

OPERATION = "app_terms"
ROLE = "service"
MAX_COMPLETION = 300
MAX_REQUEST = 400                 # request + completion <= 400 tokens (task limit for this call)
MAX_TERM_WORDS = 6
MAX_VARIANTS = 3
N_CAND = 30

_PREFIX = (r"^\s*(?:(?:а|і|ну|please|поясни|скажи|підкажи|explain|tell\s+me|wyjaśnij|powiedz)\s+(?:мені\s+|me\s+|mi\s+)?)?")
_PATTERNS = [
    # uk
    _PREFIX + r"що\s+(?:таке|означає|значить|за)\s+(?P<t>.+)$",
    _PREFIX + r"що\s+(?:воно\s+)?(?P<t>.+?)\s+(?:означає|значить)$",
    _PREFIX + r"що\s+(?P<t>.+?)\s+таке$",
    # en
    _PREFIX + r"what\s+(?:is|are|'s)\s+meant\s+by\s+(?P<t>.+)$",
    _PREFIX + r"what\s+(?:does|do)\s+(?P<t>.+?)\s+mean$",
    _PREFIX + r"what(?:\s+is|\s+are|'s)\s+(?:an?\s+|the\s+)?(?P<t>.+)$",
    r"^\s*(?:explain|define)\s+(?:the\s+(?:term|word)\s+|what\s+(?:is\s+)?)?(?:an?\s+|the\s+)?(?P<t>.+)$",
    # pl
    _PREFIX + r"co\s+to\s+(?:jest|są|znaczy)\s+(?P<t>.+)$",
    _PREFIX + r"co\s+(?:znaczy|oznacza)\s+(?P<t>.+)$",
    _PREFIX + r"co\s+(?P<t>.+?)\s+(?:znaczy|oznacza)$",
    _PREFIX + r"wyjaśnij\s+(?:pojęcie\s+)?(?P<t>.+)$",
]
_RES = [re.compile(p, re.I | re.U) for p in _PATTERNS]
# candidates that are not a game term ("what is the maximum ...", "what happens", "what is in the box")
_BAD_START = re.compile(r"^(?:in\s+the\s+box|(?:the\s+)?(?:maximum|minimum|number|difference|best|first|order)|"
                        r"how\b|when\b|why\b|if\b|це\b|цей\b|ця\b|у\s+коробці|в\s+коробці|"
                        r"різниця|максимальн|мінімальн|кількість)", re.I | re.U)


def detect_term_question(q: str) -> str | None:
    """Term candidate (text after the pattern, <= MAX_TERM_WORDS words) or None. Pure regexes."""
    q = (q or "").strip()
    q = re.sub(r"[?!.…\s]+$", "", q)
    if not q:
        return None
    for rx in _RES:
        mt = rx.match(q)
        if not mt:
            continue
        t = mt.group("t").strip(" \"'«»“”„`,:;")
        t = re.sub(r"^(?:a|an|the|термін|слово|поняття|pojęcie|termin)\s+", "", t, flags=re.I).strip(" \"'«»“”„`")
        n = len(re.findall(r"\w+", t, re.U))
        if t and n <= MAX_TERM_WORDS and not _BAD_START.match(t):
            return t
    return None


_SYSTEM = (
    "Board game rules search helper. Given a game term from a user question, give equivalent terms for searching "
    "the rulebook, written in {lang}: the official game term and up to 3 variants (e.g. counter / marker / track / "
    "token). Short noun phrases only, no explanations. "
    'Reply with ONE JSON object: {{"search_terms": [string]}}.')


def parse_search_terms(text: str) -> list[str]:
    try:
        v = json.loads(text)["search_terms"]
    except Exception:  # noqa: BLE001
        return []
    out, seen = [], set()
    for x in v if isinstance(v, list) else []:
        if isinstance(x, str):
            x = " ".join(x.split())
            if x and len(x) <= 60 and x.lower() not in seen:
                seen.add(x.lower())
                out.append(x)
    return out[:MAX_VARIANTS]


_CYR_FAMILY = {"uk", "ru", "bg", "be", "sr", "mk"}
_COMMON = {"en", "uk", "ru", "pl", "de", "fr", "es", "it", "pt", "cs", "nl", "sv", "bg", "be", "sr", "mk", "ro", "hu", "tr"}


def guess_lang(text: str, qlang: str) -> str:
    """Language of the question = language of the answer. lingua code when it is plausible; otherwise a script-based
    guess (short questions are often 'unknown'; lingua also mislabels short Ukrainian as Kazakh/Mongolian/...):
    Cyrillic text -> uk (ru with ы э ъ ё and no uk letters), Polish letters -> pl, otherwise en."""
    text = text or ""
    cyr, lat = len(re.findall(r"[Ѐ-ӿ]", text)), len(re.findall(r"[A-Za-zÀ-ɏ]", text))
    if cyr > lat:
        if qlang in _CYR_FAMILY:
            return qlang
        has_ru = re.search(r"[ыэъёЫЭЪЁ]", text) and not re.search(r"[їєіґЇЄІҐ]", text)
        return "ru" if has_ru else "uk"
    if qlang in _COMMON and qlang not in _CYR_FAMILY:
        return qlang
    return "pl" if re.search(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", text) else "en"


def doc_language_mismatch(db: Session, doc_ids: Sequence[str], qlang: str, text: str = "") -> str | None:
    """Language code of the rules when the question language differs from it (base document first), else None."""
    from .. import models as m
    qlang = guess_lang(text, qlang)
    langs = [db.get(m.Document, d).language for d in doc_ids]
    langs = [l for l in langs if l and l != "unknown"]
    if not langs or all(l == qlang for l in langs):
        return None
    return next((l for l in langs if l != qlang), None)


def search_terms(router, term: str, doc_lang: str) -> list[str]:
    """One service-model call; any error -> []."""
    msgs = [{"role": "system", "content": _SYSTEM.format(lang=generation.lang_name(doc_lang))},
            {"role": "user", "content": f"Term: {term}"}]
    try:
        r = router.complete(router.model_for(ROLE), msgs, MAX_COMPLETION, OPERATION, temperature=0,
                            reasoning_effort="low", response_format=generation.JSON_MODE)
        return parse_search_terms(r.text)
    except Exception:  # noqa: BLE001
        return []


def queries_for(question: str, variants: Sequence[str]) -> list[str]:
    """Dense queries: the original question, each variant, and '<variant> meaning definition how it works'."""
    out = [question]
    for v in variants:
        out += [v, f"{v} meaning definition how it works"]
    seen, uniq = set(), []
    for q in out:
        if q.lower() not in seen:
            seen.add(q.lower())
            uniq.append(q)
    return uniq


def rerank_queries(question: str, variants: Sequence[str]) -> list[str]:
    return [question] + [f"{v} meaning definition how it works" for v in variants]


# ---- term memory of a game (translations the assistant used in earlier answers; stored in answer_json["terms"]) ----
def _key(s: str) -> tuple[str, ...]:
    """Crude stem: lower-cased words cut to 5 letters ('маркери' / 'маркер' / 'маркера' -> 'марке')."""
    return tuple(w[:5] for w in re.findall(r"\w+", (s or "").lower(), re.U))


def _entry_lang(t: dict, msg_lang: str | None) -> str:
    """Language of a stored translation: its own `lang`; old records -> messages.lang; if that is unknown -> script guess."""
    l = t.get("lang")
    if isinstance(l, str) and l and l != "unknown":
        return l
    if msg_lang and msg_lang != "unknown":
        return msg_lang
    return guess_lang(str(t.get("translation") or ""), "unknown")


def load_memory(db: Session, game_id: int, lang: str, limit: int = 300) -> dict[str, str]:
    """{original: most frequent translation} over earlier assistant answers of this game, ONLY translations written in
    `lang` (most frequent first). Memory of another language is never mixed in."""
    from collections import Counter
    from sqlalchemy import select
    from .. import models as m
    rows = db.execute(select(m.Message.answer_json, m.Message.lang)
                      .join(m.Conversation, m.Conversation.id == m.Message.conversation_id)
                      .where(m.Conversation.game_id == game_id, m.Message.role == m.MessageRole.assistant)
                      .order_by(m.Message.id.desc()).limit(limit)).all()
    cnt: Counter = Counter()
    for aj, mlang in rows:
        for t in (aj or {}).get("terms") or []:
            if isinstance(t, dict) and t.get("original") and t.get("translation") and _entry_lang(t, mlang) == lang:
                cnt[(t["original"], t["translation"])] += 1
    out: dict[str, str] = {}
    for (o, tr), _ in cnt.most_common():
        out.setdefault(o, tr)
    return out


def lookup_memory(memory: dict[str, str], term: str) -> str | None:
    """Original term whose remembered translation matches the user's term (stemmed; all words of the shorter one
    must occur in the other); an exact original match returns the original itself."""
    kt = set(_key(term))
    if not kt:
        return None
    for o, tr in memory.items():
        if _key(o) == _key(term):
            return o
    best = None
    for o, tr in memory.items():
        kr = set(_key(tr))
        if kr and (kt == kr or (kt <= kr) or (kr <= kt and len(kr) >= 1)):
            if best is None or abs(len(kr) - len(kt)) < abs(len(_key(memory[best])) - len(kt)):
                best = o
    return best


def partial_memory(memory: dict[str, str], term: str, limit: int = 2) -> list[str]:
    """Originals whose remembered translation shares a full-length stem (5 letters) with the term, e.g. the user's
    'маркер привабливості' and the remembered 'лічильник привабливості' share 'прива'. Used as extra search variants."""
    kt = {w for w in _key(term) if len(w) >= 5}
    scored = sorted(((len(kt & set(_key(tr))), o) for o, tr in memory.items()), reverse=True)
    return [o for n, o in scored if n > 0][:limit]
