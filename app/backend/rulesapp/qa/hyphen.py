"""Display-only cleanup of line-break hyphenation in quoted source text ('две- рей' -> 'дверей').

The verbatim quote (verification, highlight matching) is never changed; only the text shown to the reader is cleaned.
General rule, no word lists: a letter, a hyphen, whitespace, then a LOWERCASE letter means the word was broken at the
end of a line, so the pieces are joined. A continuation that starts with a capital or a digit is kept as it is."""
from __future__ import annotations

import re

_BREAK = re.compile(r"(?<=[^\W\d_])-[ \t]*\n?[ \t]+(?=[^\W\d_])|(?<=[^\W\d_])-\n(?=[^\W\d_])", re.U)


def dehyphenate(text: str | None) -> str | None:
    if not text:
        return text
    return _BREAK.sub(lambda m: "" if _lower_next(text, m.end()) else m.group(0), text)


def _lower_next(text: str, pos: int) -> bool:
    return pos < len(text) and text[pos].islower()
