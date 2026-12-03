"""Machine translation of citation quotes into the user's language: a code-only (no LLM) check.

The original quote stays verbatim and is the only thing that is verified/highlighted. The translation is shown only if
(1) the set of numbers is the same, (2) proper names of the original are present (or have a remembered translation),
(3) its length is within 0.5-2.0 of the original. Otherwise it is dropped (`translation_checked=false`)."""
from __future__ import annotations

import re

LEN_MIN, LEN_MAX = 0.5, 2.0
MISSING_NAMES_SHORT_RATIO = 0.85   # translation shorter than 85% of the original while most names are missing => dropped content

_NUM = re.compile(r"\d+(?:[.,]\d+)?")
_TOKEN = re.compile(r"[^\W\d_]+(?:['’ʼ][^\W\d_]+)*", re.U)
_EN_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
             "twice": 2}
# word-number stems of the translation languages (uk / pl / en); "one" is skipped everywhere (article / pronoun use)
_UK_STEMS = [("дво", 2), ("два", 2), ("дві", 2), ("двох", 2), ("двом", 2), ("три", 3), ("трьох", 3), ("трьом", 3),
             ("чотир", 4), ("п'ят", 5), ("п’ят", 5), ("пʼят", 5), ("шіст", 6), ("шест", 6), ("сім", 7), ("сем", 7),
             ("вісім", 8), ("вісьм", 8), ("восьм", 8), ("дев'ят", 9), ("дев’ят", 9), ("десят", 10),
             ("dwa", 2), ("dwie", 2), ("dwóch", 2), ("trzy", 3), ("trzech", 3), ("cztery", 4), ("czterech", 4),
             ("pięć", 5), ("pięciu", 5), ("sześć", 6), ("siedem", 7), ("osiem", 8), ("dziewięć", 9), ("dziesięć", 10)]


# leading list/step numerators ("1 Place", "C1 Place", "2) ...", "Step 3:", "Крок 2."); a bare "3 cards" is NOT one
_NUM_PUNCT = re.compile(r"^\s*(?:(?:step|крок|krok)\s+\d{1,2}\s*[.):]?|[A-ZА-Я]{1,2}\d{1,2}[.):]?|\d{1,2}[.):])\s+", re.I)
_NUM_BARE = re.compile(r"^\s*\d{1,2}\s+(?=[A-ZА-ЯІЇЄҐ])")
# a punctuated step numerator right after a sentence end inside a line ("... гравців. 3. Перетасуйте", "... table. 5b) ..."):
# models often join numbered steps into one line, so the number is no longer at a line start
_NUM_INLINE = re.compile(r"(?<=[.!?:;])(\s+)(?:[A-ZА-Я]{1,2}\d{1,2}|\d{1,2}[a-zа-я]?)[.):]\s+(?=\S)")


def strip_numerators(text: str) -> str:
    """Drop list/step numerators at the start of the text and of each line, and punctuated ones right after a sentence
    end (numerators may vanish or move in translation)."""
    out = []
    for line in (text or "").splitlines() or [""]:
        m = _NUM_PUNCT.match(line) or _NUM_BARE.match(line)
        line = line[m.end():] if m else line
        out.append(_NUM_INLINE.sub(r"\1", line))
    return "\n".join(out)


def _num_val(s: str) -> str:
    s = s.replace(",", ".")
    return str(int(float(s))) if float(s) == int(float(s)) else s


def numbers(text: str, translated: bool) -> set[str]:
    """Set of numeric values: digits plus easily recognised word-numbers (2-10)."""
    out = {_num_val(x) for x in _NUM.findall(text or "")}
    for w in (t.lower() for t in _TOKEN.findall(text or "")):
        if w in _EN_WORDS:
            out.add(str(_EN_WORDS[w]))
        elif translated:
            for stem, v in _UK_STEMS:
                if w == stem or (len(stem) >= 4 and w.startswith(stem) and len(w) <= len(stem) + 3):
                    out.add(str(v))
                    break
    return out


def proper_names(text: str) -> list[str]:
    """Capitalised words that are not at the start of a sentence (the first word of the quote is skipped)."""
    out: list[str] = []
    prev_end = True
    for m in re.finditer(r"\S+", text or ""):
        tok = m.group(0)
        words = _TOKEN.findall(tok)
        if words:
            w = words[0]
            if not prev_end and len(w) >= 3 and w[0].isupper():
                out.append(w)
        prev_end = bool(re.search(r"[.!?:]['\")»”]*$", tok))
    return out


def _stem(w: str) -> str:
    return w.lower()[:5]


def _present(name: str, tr_low: str, tr_stems: set[str], memory: dict[str, str] | None) -> bool:
    if name.lower() in tr_low:
        return True
    for o, t in (memory or {}).items():
        if name.lower() in o.lower().split() or name.lower() in o.lower():
            ts = [_stem(x) for x in _TOKEN.findall(t)]
            if ts and all(s in tr_stems for s in ts):
                return True
    return False


def check_translation(original: str, translation: str, memory: dict[str, str] | None = None) -> bool:
    o, t = " ".join((original or "").split()), " ".join((translation or "").split())
    if not o or not t:
        return False
    if not (LEN_MIN <= len(t) / len(o) <= LEN_MAX):
        return False
    if numbers(strip_numerators(original or ""), True) != numbers(strip_numerators(translation or ""), True):
        return False
    tl = t.lower()
    stems = {_stem(x) for x in _TOKEN.findall(t)}
    names = proper_names(strip_numerators(original or ""))
    if not names:
        return True
    missing = [n for n in names if not _present(n, tl, stems, memory)]
    # Capitalised game terms (card types, phases) are normally TRANSLATED, so a missing name alone is not an error.
    # It signals dropped content only when most names are missing AND the translation is clearly shorter than usual.
    return not (len(missing) / len(names) > 0.6 and len(t) / len(o) < MISSING_NAMES_SHORT_RATIO)


def finalize(quote: str, translation, *, skip: bool, memory: dict[str, str] | None = None
             ) -> tuple[str | None, bool | None]:
    """(quote_translation, translation_checked). skip=True (answer language = document language) or no translation
    given -> (None, None); a translation that fails the check -> (None, False); passes -> (text, True)."""
    if skip or not isinstance(translation, str) or not translation.strip():
        return None, None
    if check_translation(quote, translation, memory):
        return " ".join(translation.split()), True
    return None, False


# ------------------------------------------------------------------ translating quotes that the model did not cite
PROMPT_VERSION = "app-quote-translate-v1"
OPERATION = "app_quote_translate"
MAX_COMPLETION = 1500
SYSTEM = (
    f"[{PROMPT_VERSION}] You translate quotes from board game rules. Translate every quote below into {{lang}}. The translation "
    "must be faithful in meaning and EXACT in numbers, names and game terms: do not add or drop any content, do not "
    "paraphrase or summarise. Do not translate names of cards, factions, characters or of the game. Use the known "
    'translations of game terms when listed. Reply with ONE JSON object: {{"translations": [string, ...]}} with exactly one '
    "translation per quote, in the same order.")


def translate_quotes(router, model: str, quotes: list[str], lang_name: str, known: dict | None = None) -> list[str | None]:
    """One call: translations of `quotes` into the answer language (None per quote on any failure). The caller runs
    `finalize` on each result (the same code check as for the translations the answer model writes)."""
    import json

    if not quotes:
        return []
    kn = ("Known term translations: " + "; ".join(f"{o} = {t}" for o, t in list((known or {}).items())[:20])) if known else ""
    user = json.dumps({"quotes": list(quotes)}, ensure_ascii=False) + ("\n\n" + kn if kn else "")
    try:
        r = router.complete(model, [{"role": "system", "content": SYSTEM.format(lang=lang_name)},
                                    {"role": "user", "content": user}], MAX_COMPLETION, OPERATION, temperature=0,
                            response_format={"type": "json_object"})
        out = json.loads(r.text)["translations"]
        if not isinstance(out, list) or len(out) != len(quotes):
            return [None] * len(quotes)
        return [x if isinstance(x, str) and x.strip() else None for x in out]
    except Exception:  # noqa: BLE001  (call failure / bad JSON / limits: no translation = the passage is not added)
        return [None] * len(quotes)
