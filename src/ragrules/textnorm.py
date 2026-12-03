"""Text normalisation shared by parsers, evidence matching and metrics."""
from __future__ import annotations

import re
import unicodedata

_APOS = re.compile(r"[\u2019\u02bc\u2018`'\u00b4]")  # apostrophe variants are dropped inside words
_NON_WORD = re.compile(r"[^\w\s]|_", re.UNICODE)
_WS = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Lowercase, drop punctuation, collapse whitespace. Keeps letters of any script."""
    t = unicodedata.normalize("NFKC", text).lower()
    t = _APOS.sub("", t)
    t = _NON_WORD.sub(" ", t)
    return _WS.sub(" ", t).strip()


def words(text: str) -> list[str]:
    n = normalize(text)
    return n.split(" ") if n else []


_LINE_HYPH = re.compile(r"(\w)[-\u2010\u2011\u2012\u00ad][ \t]*\r?\n\s*(\w)")
_QUOTES = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u02bc": "'", "`": "'", "\u00b4": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u00ab": '"', "\u00bb": '"',
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2015": "-", "\u2212": "-",
    "\u00ad": None,
})


def prenormalize(text: str) -> str:
    """Cleanup before word comparison (quote vs page/chunk text).

    NFKC (ligatures), join line-break hyphenation, unify quotes/apostrophes/dashes, drop soft hyphens,
    collapse whitespace. Not used by `normalize`/`words`, so parser coverage metrics are unaffected.
    """
    t = unicodedata.normalize("NFKC", text)
    t = _LINE_HYPH.sub(r"\1\2", t)
    t = t.translate(_QUOTES)
    return _WS.sub(" ", t).strip()
