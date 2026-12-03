"""Parsers for model answers with citations and quote verification (system S2.3 / E1).

Two formats:
- `app-answer-v1` JSON: {"answer", "refusal", "citations": [{"doc", "page", "quote"}]}
  (tolerates ```json fences and text around the object);
- pilot text format (P10): `"quote" [N, p. 7]` / `[doc: name, p.7]` / `[name, p.7]`, with straight,
  curly or guillemet quotes and `[..]` or `【..】` brackets.

Verification reuses `evidence_check.quote_coverage` (>= 80% of quote words in ONE context chunk).
Additive module: nothing existing is changed.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from ragrules.eval.evidence_check import quote_coverage
from ragrules.textnorm import words

REFUSAL_MARKER = "[NO_ANSWER_IN_CONTEXT]"


@dataclass
class Citation:
    quote: str
    doc: str | None = None   # document id, or context number as string ("1") in the pilot text format
    page: int | None = None


@dataclass
class ParsedAnswer:
    answer: str
    refusal: bool = False
    citations: list[Citation] = field(default_factory=list)
    parse_error: str | None = None
    fmt: str = "json"        # "json" | "text"


_ESC_OK = set('"\\/bfnrt')
_HEX = set("0123456789abcdefABCDEF")


def repair_json(s: str) -> str:
    r"""Fix typical invalid JSON of LLMs (string-aware): a lone backslash before a non-JSON char (`\s`, `\d`, `\-`)
    becomes `\\`; raw control characters inside strings are escaped; trailing commas before } / ] are dropped.
    Valid JSON is returned unchanged."""
    out, i, n, in_str = [], 0, len(s), False
    while i < n:
        ch = s[i]
        if in_str:
            if ch == "\\":
                nxt = s[i + 1] if i + 1 < n else ""
                if nxt and nxt in _ESC_OK:
                    out.append(ch + nxt)
                    i += 2
                    continue
                if nxt == "u" and all(c in _HEX for c in s[i + 2:i + 6]) and len(s) >= i + 6:
                    out.append(s[i:i + 6])
                    i += 6
                    continue
                out.append("\\\\")
            elif ch == '"':
                in_str = False
                out.append(ch)
            elif ord(ch) < 0x20:
                out.append({"\n": "\\n", "\r": "\\r", "\t": "\\t"}.get(ch, "\\u%04x" % ord(ch)))
            else:
                out.append(ch)
        else:
            if ch == '"':
                in_str = True
            elif ch == ",":
                j = i + 1
                while j < n and s[j] in " \t\r\n":
                    j += 1
                if j < n and s[j] in "}]":
                    i += 1
                    continue
            out.append(ch)
        i += 1
    return "".join(out)


def _loads_dict(cand: str) -> str | None:
    """`cand` itself or its repaired form, whichever json-loads to a dict."""
    for t in (cand, None):
        t = cand if t is not None else repair_json(cand)
        try:
            if isinstance(json.loads(t), dict):
                return t
        except ValueError:
            pass
    return None


def loads_lenient(raw: str | None) -> dict | None:
    """First JSON object of `raw` (fences / prose around it, invalid escapes, trailing commas tolerated) or None."""
    cand = _find_json_object(raw or "")
    return json.loads(cand) if cand is not None else None


def _find_json_object(s: str) -> str | None:
    """First balanced {...} that json-loads (after repair_json if needed) to a dict (string-aware).
    Returns the text that loads."""
    start = s.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(s)):
            ch = s[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    cand = s[start:i + 1]
                    ok = _loads_dict(cand)
                    if ok is not None:
                        return ok
                    break
        start = s.find("{", start + 1)
    return None


def parse_json_answer(raw: str | None) -> ParsedAnswer:
    """Parse an `app-answer-v1` response. Invalid output -> parse_error set (caller decides on retry)."""
    if not raw or not raw.strip():
        return ParsedAnswer(answer=raw or "", parse_error="empty output")
    cand = _find_json_object(raw)
    if cand is None:
        return ParsedAnswer(answer=raw.strip(), parse_error="no JSON object found")
    obj = json.loads(cand)
    ans = obj.get("answer")
    if not isinstance(ans, str):
        return ParsedAnswer(answer=raw.strip(), parse_error="missing or non-string 'answer'")
    refusal = obj.get("refusal", False)
    if not isinstance(refusal, bool):
        return ParsedAnswer(answer=ans, parse_error="'refusal' is not a boolean")
    cits_raw = obj.get("citations", [])
    if cits_raw is None:
        cits_raw = []
    if not isinstance(cits_raw, list):
        return ParsedAnswer(answer=ans, refusal=refusal, parse_error="'citations' is not a list")
    cits: list[Citation] = []
    for i, c in enumerate(cits_raw):
        if not isinstance(c, dict) or not isinstance(c.get("quote"), str) or not c["quote"].strip():
            return ParsedAnswer(answer=ans, refusal=refusal, parse_error=f"citation {i}: bad or missing 'quote'")
        page = c.get("page")
        if isinstance(page, str) and page.strip().isdigit():
            page = int(page.strip())
        if page is not None and (isinstance(page, bool) or not isinstance(page, int)):
            return ParsedAnswer(answer=ans, refusal=refusal, parse_error=f"citation {i}: bad 'page'")
        doc = c.get("doc")
        cits.append(Citation(quote=c["quote"].strip(), doc=None if doc is None else str(doc), page=page))
    return ParsedAnswer(answer=ans, refusal=refusal, citations=cits)


# ---- pilot text format -------------------------------------------------------------------------
_QUOTE_RE = re.compile(r'"([^"\n]+?)"|“([^”“]+?)”|«([^»«]+?)»', re.S)
_BRACKET_RE = re.compile(r"[\[【]([^\[\]【】]{1,80})[\]】]")
_GAP_RE = re.compile(r"^[\s  ,.;:)—–\-*_]{0,6}")
_PAGE_RE = re.compile(r"\bp(?:age)?\.?[\s  ]*(\d+)", re.I)


def _parse_bracket(inner: str) -> tuple[str | None, int | None] | None:
    """`1, p. 7` / `doc: carcassonne, p.3, section: X` / ` wingspan, p.7 ` -> (doc, page). None if not a citation."""
    inner = inner.replace(" ", " ").replace(" ", " ").strip()
    if inner.upper().startswith("NO_ANSWER"):
        return None
    pm = _PAGE_RE.search(inner)
    page = int(pm.group(1)) if pm else None
    head = re.split(r",", inner, 1)[0].strip()
    head = re.sub(r"^doc:\s*", "", head, flags=re.I)
    if pm is None and not re.fullmatch(r"\d+(\s*,\s*\d+)*", inner):
        return None
    if not head or head.lower().startswith("p.") or head.lower().startswith("p "):
        head = ""
    return (head or None), page


def parse_text_answer(raw: str | None) -> ParsedAnswer:
    """Pilot format. Quotes are `"..."` / curly / guillemets; a bracket right after a quote is its source.

    Quotes without a following bracket are kept (doc/page None). Never sets parse_error: plain text is valid.
    """
    text = raw or ""
    refusal = REFUSAL_MARKER in text
    plain = text.replace("**", "")
    cits: list[Citation] = []
    for m in _QUOTE_RE.finditer(plain):
        q = next(g for g in m.groups() if g is not None).strip()
        if not words(q):
            continue
        rest = plain[m.end():]
        rest = rest[_GAP_RE.match(rest).end():]
        doc = page = None
        bm = _BRACKET_RE.match(rest)
        if bm:
            parsed = _parse_bracket(bm.group(1))
            if parsed:
                doc, page = parsed
        cits.append(Citation(quote=q, doc=doc, page=page))
    return ParsedAnswer(answer=text.strip(), refusal=refusal, citations=cits, fmt="text")


def parse_answer(raw: str | None) -> ParsedAnswer:
    """JSON if it parses, otherwise pilot text format (parse_error stays set so the caller may retry)."""
    j = parse_json_answer(raw)
    if j.parse_error is None:
        return j
    t = parse_text_answer(raw)
    t.parse_error = j.parse_error
    return t


# ---- verification ------------------------------------------------------------------------------
@dataclass
class QuoteCheck:
    quote: str
    verified: bool
    coverage: float
    chunk_index: int | None   # index in `contexts` of the best-matching chunk
    n_words: int


def verify_quote(quote: str, contexts: list[dict], threshold: float = 0.8) -> QuoteCheck:
    """Verified if >= `threshold` of the quote's words occur in a single context chunk (evidence_check rule)."""
    n = len(words(quote))
    best, bi = 0.0, None
    if n:
        for i, c in enumerate(contexts):
            cov = quote_coverage(quote, c["text"])
            if cov > best:
                best, bi = cov, i
    return QuoteCheck(quote, bool(n) and best >= threshold - 1e-9, best, bi, n)


def verify_citations(cits: list[Citation], contexts: list[dict], min_words: int = 1,
                     threshold: float = 0.8) -> list[QuoteCheck]:
    """Checks every citation whose quote has >= min_words words (shorter ones are term mentions, skipped)."""
    out = [verify_quote(c.quote, contexts, threshold) for c in cits]
    return [q for q in out if q.n_words >= min_words]


_ANSWER_STR = re.compile(r'"answer"\s*:\s*"((?:[^"\\]|\\.)*)"', re.S)


def salvage_answer(raw: str | None) -> str | None:
    """Answer text of a truncated / broken JSON reply (the `"answer": "..."` string is complete) or None."""
    m = _ANSWER_STR.search(raw or "")
    if not m:
        return None
    try:
        t = json.loads('"' + repair_json('"' + m.group(1) + '"')[1:-1] + '"')
    except ValueError:
        return None
    return t.strip() or None
