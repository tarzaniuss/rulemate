"""No-LLM check for foreign-script leaks in an answer or card written in a non-Latin-script language.

A Latin-script run (words separated by blanks) in running Cyrillic text, outside (...), [...], quotes and `code`, is
either a proper name / term taken from the rules, or a leak (a stray English function word such as "the", an untranslated
phrase or a whole copied sentence). Parenthesised originals are handled by qa/origterms.py, mixed-script glitches
("кубиk") by langcheck.mixed_script_words; neither is looked at here.

Rule (general, no word lists; derived from the data in reports/system/foreign_words_check.md):
  * a run of capital-letter tokens only (VP, X, II, UNO ...) is an abbreviation / label / numeral: legitimate;
  * otherwise the run is legitimate only if it occurs in the excerpts / quotes the model saw (or in the game's term
    memory) AND looks like a name there: every word starts with a capital letter in at least one occurrence (short
    lower-case joiners between two capitalised words, "Game of Thrones", are allowed) and, for a single word, the word is
    capitalised in at least half of its occurrences in the middle of a sentence (so "the" / "The" are not names, because
    the excerpts mostly write them in lower case, while "Militia" is);
  * everything else is a leak, including every run that is not found in the excerpts.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

from . import origterms

LAT = "A-Za-zÀ-ɏ"
_WORD = f"[{LAT}](?:[{LAT}0-9]|['’\\-])*"
_RUN = re.compile(f"{_WORD}(?:[ \\t]+{_WORD})*")
_CYR = re.compile("[Ѐ-ӿ]")
_STRIP = [re.compile(p) for p in (r"\[[^\[\]]*\]", r"«[^»]*»", r"“[^”]*”", r'"[^"\n]*"', r"`[^`]*`")]
_PAREN = re.compile(r"\([^()]*\)")
MAX_JOINER = 3              # lower-case words up to this length may sit between capitalised words ("of", "the", "de")
MIN_CAP_SHARE = 0.5         # single word: share of capitalised mid-sentence occurrences in the excerpts


@dataclass
class Report:
    leaks: list[str] = field(default_factory=list)          # distinct leaked fragments, in order of appearance
    legit: list[str] = field(default_factory=list)
    why: dict[str, str] = field(default_factory=dict)

    def to_dict(self, action: str = "none") -> dict:
        return {"leaks": self.leaks, "action": action}


def mask(text: str) -> str:
    """Text with the parts that may legitimately hold another script replaced by blanks (same length)."""
    t = (text or "").replace("**", "  ").replace("__", "  ")
    for _ in range(3):
        t = _PAREN.sub(lambda m: " " * len(m.group(0)), t)
    for rx in _STRIP:
        t = rx.sub(lambda m: " " * len(m.group(0)), t)
    return t


def latin_runs(text: str) -> list[str]:
    """Latin-script runs of the running text. Runs that touch a Cyrillic letter (mixed words) are skipped."""
    t = mask(text)
    out = []
    for m in _RUN.finditer(t):
        a, b = m.start(), m.end()
        if (a > 0 and _CYR.match(t[a - 1])) or (b < len(t) and _CYR.match(t[b])):
            continue
        out.append(m.group(0).strip())
    return out


def _is_caps(tok: str) -> bool:
    letters = [c for c in tok if c.isalpha()]
    return bool(letters) and all(c.isupper() for c in letters) and len(letters) <= 6


def _cap(tok: str) -> bool:
    return tok[:1].isupper()


def _pattern(words: list[str]) -> re.Pattern:
    sep = r"[\s\-]+"
    return re.compile(r"(?<![^\W\d_])" + sep.join(re.escape(w) for w in words) + r"(?![^\W\d_])", re.IGNORECASE)


def _sentence_start(corpus: str, pos: int) -> bool:
    j = pos - 1
    while j >= 0 and (corpus[j].isspace() or corpus[j] in "\"'«“•*-–—(["):
        j -= 1
    return j < 0 or corpus[j] in ".!?"


def _words_ok(tokens: list[str]) -> bool:
    """Every word capitalised; short lower-case joiners allowed between capitalised words."""
    if not tokens or not _cap(tokens[0]) or not _cap(tokens[-1]):
        return False
    return all(_cap(w) or (len(w) <= MAX_JOINER and 0 < i < len(tokens) - 1) for i, w in enumerate(tokens))


def name_like(run: str, corpus: str) -> bool:
    """True if the run occurs in the corpus (raw excerpt text) written like a name / term."""
    words = [w for w in re.split(r"[\s]+", run.strip()) if w]
    if not words:
        return False
    rx = _pattern([p for w in words for p in w.split("-") if p])
    found = list(rx.finditer(corpus))
    if not found:
        return False
    if len(words) > 1:
        return any(_words_ok(m.group(0).split()) for m in found)
    mid = [m for m in found if not _sentence_start(corpus, m.start())]
    if not mid:
        return False
    caps = sum(_cap(m.group(0)) for m in mid)
    return caps >= 1 and caps / len(mid) >= MIN_CAP_SHARE


def corpus_text(sources: Iterable[str], memory: dict | None = None) -> str:
    return "\n".join([s for s in sources if s] + [str(k) for k in (memory or {})])


def check(text: str, sources: Iterable[str] | str, memory: dict | None = None, trusted: Iterable[str] = ()) -> Report:
    """Leaks of a text whose own script is not Latin. `sources`: texts of the excerpts / quotes the model saw;
    `trusted`: texts written by the user or known to be names (the question, the game title): any run they contain is legitimate."""
    rep = Report()
    sc = origterms._scripts(mask(text))        # the answer's own script: letters outside (...), quotes, brackets, code
    own = max(sc, key=sc.get) if sc else None
    if own in (None, "LATIN"):
        return rep
    corpus = sources if isinstance(sources, str) else corpus_text(sources, memory)
    given = " " + origterms.norm(" ".join(t for t in trusted if t)) + " "
    seen: set[str] = set()
    for run in latin_runs(text):
        key = origterms.norm(run)
        if not key or key in seen:
            continue
        seen.add(key)
        toks = run.split()
        if all(_is_caps(t) for t in toks):
            rep.legit.append(run)
            rep.why[run] = "abbreviation"
        elif f" {key} " in given:
            rep.legit.append(run)
            rep.why[run] = "given by the user"
        elif name_like(run, corpus):
            rep.legit.append(run)
            rep.why[run] = "name in excerpts"
        else:
            rep.leaks.append(run)
            rep.why[run] = "not a name in excerpts" if origterms.norm(run) in origterms.norm(corpus) else "not in excerpts"
    return rep


def retry_instruction(leaks: list[str], lang_name: str) -> str:
    frags = "; ".join(f'"{x}"' for x in leaks[:12])
    return (f"Your previous reply left text that is not in {lang_name} inside the {lang_name} text: {frags}. Reply again with "
            f"ONLY the same JSON object, translating these fragments into {lang_name} or removing them; keep every fact, "
            f"number and citation. Keep a name only if it is written exactly so in the excerpts.")
