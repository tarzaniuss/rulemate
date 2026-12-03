"""Cheap no-LLM check that an answer is written in the requested language (no new dependency).

Two signals on the text WITHOUT parentheses, quotes, inline code and known term originals (those are legitimately in
another language):
  * script: Cyrillic vs Latin letters (uk/ru/bg... expect Cyrillic, en/fr/de/... expect Latin);
  * for Latin-script languages and for uk vs ru: share of common function words / language-specific letters.
Returns 'ok' | 'wrong' | 'unsure' | 'skip'. 'wrong' only when clearly wrong; 'unsure' = weak but real signals of another
language (the caller may spend ONE cheap retry); 'skip' only when the target language is unknown or there is nothing to
judge. An unusual target language is never a reason to skip: the script and the 'not the target' signals still apply."""
from __future__ import annotations

import re
from typing import Iterable

MIN_LETTERS = 40
MIN_HARD = 8                  # below this many letters nothing is judged

CYRILLIC_LANGS = {"uk", "ru", "bg", "be", "sr", "mk"}
_STOP = {
    "en": "the and of to a in is that it you are for with on as be this by or if each your player players his her then "
          "they from at an not have can may will must when after before all one two place take put".split(),
    "fr": "le la les des du de un une et est en que qui dans pour pas sur au aux avec vous ce se sont par ou ses leur "
          "chaque puis joueur joueurs votre vos nous il elle".split(),
    "de": "der die das und ist ein eine einen nicht mit auf für den dem des von zu sich im wird werden oder jeder "
          "spieler dann wenn sie er es als auch nach".split(),
    "es": "el la los las de del un una y es en que por para con no se su sus al como cada jugador jugadores luego "
          "si lo o más pero".split(),
    "it": "il lo la i gli le di del della un una e è in che per con non si suo sua al come ogni giocatore giocatori "
          "poi se o ma".split(),
    "pl": "i w z na do nie to się że jest jak dla po przez każdy gracz gracze potem lub oraz ale który która które "
          "swoje swój".split(),
    "pt": "o a os as de do da um uma e é em que por para com não se seu sua ao como cada jogador jogadores depois ou "
          "mas".split(),
}
_STOP = {k: set(v) for k, v in _STOP.items()}
_UK_ONLY = set("їєіґЇЄІҐ")
_KK_ONLY = set("әғқңөұүһӘҒҚҢӨҰҮҺ")      # Kazakh (and other Turkic Cyrillic) letters; never in uk/ru/bg/sr/mk text
_RU_ONLY = set("ыэъёЫЭЪЁ")
_STRIP = [
    re.compile(r"\([^)]*\)"), re.compile(r"\[[^\]]*\]"), re.compile(r"«[^»]*»"), re.compile(r"“[^”]*”"),
    re.compile(r'"[^"]*"'), re.compile(r"`[^`]*`"), re.compile(r"\*\*|__"),
]
_CYR = re.compile(r"[Ѐ-ӿ]")
_LAT = re.compile(r"[A-Za-zÀ-ɏ]")
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def clean(text: str, ignore: Iterable[str] = ()) -> str:
    t = text or ""
    for rx in _STRIP:
        t = rx.sub(" ", t)
    for term in sorted({s for s in ignore if s}, key=len, reverse=True):
        t = re.sub(re.escape(term), " ", t, flags=re.IGNORECASE)
    return t


def _stop_scores(words: list[str]) -> dict[str, float]:
    n = max(1, len(words))
    return {lg: sum(w in sw for w in words) / n for lg, sw in _STOP.items()}


def _foreign_sentence_share(t: str, target_cyr: bool = True) -> float:
    """Share of all letters that sit in sentences of >= 5 words written mostly in the other script (a mixed answer
    with copied source text). target_cyr=True: Latin-dominated sentences are foreign; False: Cyrillic ones."""
    total = bad = 0
    for sent in re.split(r"(?<=[.!?;:])\s+|\n+", t):
        c, l = len(_CYR.findall(sent)), len(_LAT.findall(sent))
        total += c + l
        if len(_WORD.findall(sent)) < 5:
            continue
        if target_cyr and l and c / (c + l) < 0.3:
            bad += l
        elif not target_cyr and c and l / (c + l) < 0.3:
            bad += c
    return bad / total if total else 0.0


def mixed_script_words(text: str) -> list[str]:
    """Words that mix Cyrillic and Latin letters (homoglyph glitches such as a Latin 'a' inside a Cyrillic word).
    A general script test on every letter run: no word lists."""
    out = []
    for w in _WORD.findall(text or ""):
        if _CYR.search(w) and _LAT.search(w):
            out.append(w)
    return out


def check(text: str, lang: str | None, ignore: Iterable[str] = ()) -> str:
    lang = (lang or "").lower()
    if not lang or lang == "unknown":
        return "skip"
    if mixed_script_words(text):
        return "unsure"          # callers spend one retry on 'unsure'
    t = clean(text, ignore)
    cyr, lat = len(_CYR.findall(t)), len(_LAT.findall(t))
    if cyr + lat < MIN_HARD:
        return "skip"
    short = cyr + lat < MIN_LETTERS
    cyr_share = cyr / (cyr + lat)
    kk = sum(c in _KK_ONLY for c in t)
    if lang in CYRILLIC_LANGS:
        if cyr_share < 0.5:
            return "wrong"
        if kk >= 2 or (kk == 1 and not short):          # Kazakh / Turkic letters in a Slavic answer
            return "wrong"
        if lang == "uk":
            uk, ru = sum(c in _UK_ONLY for c in t), sum(c in _RU_ONLY for c in t)
            if ru >= 2 and ru > 2 * uk:
                return "wrong"
        if short:
            return "ok"
        share = _foreign_sentence_share(t)
        if share >= 0.15:                                # whole sentences copied from the source language
            return "wrong"
        return "unsure" if (share >= 0.05 or kk) else "ok"
    if cyr_share > 0.5:
        return "wrong"
    if short:
        return "ok"
    share = _foreign_sentence_share(t, target_cyr=False)
    if share >= 0.15:
        return "wrong"
    words = [w.lower() for w in _WORD.findall(t) if _LAT.match(w)]
    if len(words) < 12:
        return "unsure" if share >= 0.05 else "ok"
    sc = _stop_scores(words)
    best = max(sc, key=sc.get)
    if lang not in _STOP:                                 # unlisted target language: only a strong known other language counts
        return "wrong" if sc[best] >= 0.25 else "ok"
    mine = sc[lang]
    if best != lang and sc[best] >= 0.12 and sc[best] >= 2 * mine + 0.04:
        return "wrong"
    if best != lang and sc[best] >= 0.10 and sc[best] > mine + 0.03 or share >= 0.05:
        return "unsure"
    return "ok"
