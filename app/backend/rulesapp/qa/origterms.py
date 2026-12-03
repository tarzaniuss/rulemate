"""No-LLM check of inline "original term" parentheses in an answer, e.g. "жетон (power counter)".

The model is told to add the original term in parentheses only for terms that occur in the excerpts. A weak model
sometimes writes such terms from its own memory of another edition of the game. Generic test, no word lists:
a parenthesised phrase written in a DIFFERENT script from the answer (Latin letters in a Cyrillic answer and vice versa,
or any non-Latin script in a Latin answer) is an "original term"; it is supported only if it occurs (case-insensitive,
normalised) in the excerpts / quotes given to the model or is a known original from the game's term memory. Unsupported
ones are removed together with their parentheses (the translated word before them stays). Parentheses with digits,
with no letters, or written in the answer's own script are never touched (numbers, "(sic)", ordinary asides).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Iterable

RETRY_SHARE = 0.15          # removed characters / answer length from which the answer is regenerated once instead
_PAREN = re.compile(r"\s*\(([^()\n]{2,120})\)")
_SPLIT = re.compile(r"\s*[,;/]\s*")
_PUNCT = re.compile(r"[^\w\s]+", re.UNICODE)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower().replace("’", "'").replace("`", "'")
    return " ".join(_PUNCT.sub(" ", s.replace("'", "")).split())


def _script(ch: str) -> str | None:
    if not ch.isalpha():
        return None
    try:
        return unicodedata.name(ch).split()[0]          # LATIN | CYRILLIC | GREEK | CJK ...
    except ValueError:
        return None


def _scripts(s: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for ch in s:
        k = _script(ch)
        if k:
            out[k] = out.get(k, 0) + 1
    return out


def dominant_script(text: str) -> str | None:
    """Script of the answer's own letters (parenthesised parts excluded)."""
    sc = _scripts(_PAREN.sub(" ", text or ""))
    return max(sc, key=sc.get) if sc else None


@dataclass
class Report:
    text: str
    unsupported: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)          # foreign-script parentheses that are supported
    removed_share: float = 0.0
    changed: bool = False

    def to_dict(self, action: str | None = None) -> dict:
        d = {"unsupported": self.unsupported, "share": round(self.removed_share, 3)}
        if action:
            d["action"] = action
        return d


def _abbrev(p: str) -> bool:
    """Short all-capital token ('VP', 'HP', 'PDF'): an abbreviation, not a translated game term."""
    p = p.strip()
    return 2 <= len(p) <= 5 and p.isalpha() and p.isupper()


def _corpus(sources: Iterable[str], memory: dict | None) -> str:
    parts = list(sources)
    parts += [str(k) for k in (memory or {}).keys()]
    return " " + norm(" ".join(parts)) + " "


def check(text: str, sources: Iterable[str], memory: dict | None = None) -> Report:
    """sources: texts of the excerpts and quotes the model saw. Returns the text with unsupported originals removed."""
    text = text or ""
    own = dominant_script(text)
    if own is None:
        return Report(text)
    corpus = _corpus(sources, memory)
    unsupported: list[str] = []
    kept: list[str] = []
    removed = 0

    def fix(mt: re.Match) -> str:
        nonlocal removed
        inner = mt.group(1)
        if any(c.isdigit() for c in inner):
            return mt.group(0)
        sc = _scripts(inner)
        if not sc or not any(k != own for k in sc):              # no letters or in the answer's own script
            return mt.group(0)
        parts = [p for p in _SPLIT.split(inner) if p.strip() and not _abbrev(p)]     # abbreviations are not terms
        if not parts:
            return mt.group(0)
        good = [p for p in parts if (n := norm(p)) and (f" {n} " in corpus or f" {n}s " in corpus)]
        bad = [p for p in parts if p not in good]
        if not bad:
            kept.append(inner.strip())
            return mt.group(0)
        pre = mt.string[:mt.start()]
        if not pre.strip() or pre.rstrip()[-1:] in "\n":          # nothing to attach to: leave it, caller may retry
            return mt.group(0)
        unsupported.extend(p.strip() for p in bad)
        removed += len(mt.group(0))
        return f" ({', '.join(p.strip() for p in good)})" if good else ""

    new = _PAREN.sub(fix, text)
    rep = Report(new, unsupported, kept, removed / max(1, len(text)), new != text)
    return rep


def process(text: str, sources: Iterable[str], memory: dict | None = None) -> tuple[Report, bool]:
    """(report, retry_needed). retry_needed: so much of the answer was invented originals that regenerating is better."""
    rep = check(text, list(sources), memory)
    return rep, bool(rep.unsupported) and rep.removed_share >= RETRY_SHARE
