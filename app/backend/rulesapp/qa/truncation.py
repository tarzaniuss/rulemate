"""No-LLM check that an answer was cut off (max_completion hit, broken JSON salvaged, model stopped mid-sentence).

signals(text, finish_reason) -> list of short reason codes; empty = the answer looks complete."""
from __future__ import annotations

import re

_TERMINAL = tuple(".!?…;)]»”\"'*`")
_LIST_ITEM = re.compile(r"^\s*(?:\d{1,2}[.)]|[-*•])\s+\S")
# words a finished sentence / item never ends with (uk / ru / en / pl / de / fr / es)
_DANGLING = set("""
та і й або чи а але що щоб який яка яке які якщо коли де з із зі у в на до для від по за при про між через без над під
и или но что чтобы который если когда с со к от для при про между через без
and or but the a an of to in on at for with from by as if that which when where is are be
i oraz lub ale że do na w z ze dla od po przez
und oder aber der die das ein eine zu von mit für
et ou mais le la les un une de du des à en pour avec
y o pero el los las una del con para
""".split())


def _words(s: str) -> list[str]:
    return re.findall(r"[^\W\d_]+", s.lower())


def _ends_open(line: str) -> bool:
    s = line.rstrip()
    if not s:
        return False
    if s[-1] in ",:—–-/&(":
        return True
    w = _words(s)
    return bool(w) and w[-1] in _DANGLING


def signals(text: str | None, finish_reason: str | None = None) -> list[str]:
    out: list[str] = []
    if finish_reason == "length":
        out.append("finish_length")
    t = (text or "").rstrip()
    if not t:
        return out
    lines = [l for l in t.split("\n") if l.strip()]
    last = lines[-1].rstrip()
    items = [l.rstrip() for l in lines if _LIST_ITEM.match(l)]
    for it in items[:-1] if last in items else items:         # a list item that stops in the middle, then the next one starts
        if _ends_open(it):
            out.append("open_item")
            break
    if last[-1] not in _TERMINAL:
        if _ends_open(last):
            out.append("ends_open")
        elif last in items:
            ended = [i for i in items[:-1] if i[-1] in _TERMINAL]
            if ended and len(ended) * 2 > len(items) - 1:            # the other items end with punctuation, this one does not
                out.append("last_item_unfinished")
        elif len(last) >= 40 and not re.search(r"\d$", last):         # prose without a final stop
            out.append("no_final_stop")
    if t.count("**") % 2:
        out.append("unbalanced_bold")
    if t.count("(") > t.count(")") or t.count("«") > t.count("»"):
        out.append("unbalanced_brackets")
    return out


def truncated(text: str | None, finish_reason: str | None = None) -> bool:
    return bool(signals(text, finish_reason))
