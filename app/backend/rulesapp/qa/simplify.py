"""Optional stage 2 of the answer (TWO_STAGE_ANSWER): one `service`-role call rewrites the verified stage-1 answer in
plain, natural language. Input = the stage-1 answer + its verified quotes only. Stage 3 is a code check (no LLM); any
failure -> None and the caller keeps the stage-1 answer. Citations are never touched."""
from __future__ import annotations

import json
import re
from typing import Any, Sequence

from ragrules.llm.router import estimate_tokens

from . import generation, quote_translation as qt

PROMPT_VERSION = "app-simplify-v1"
OPERATION = "app_simplify"
ROLE = "service"
MAX_COMPLETION = 1200
LEN_MIN, LEN_MAX = 0.5, 1.6
_STEP = re.compile(r"^\s*(?:\d{1,2}|[A-ZА-Я])[.)]\s+", re.M)

SYSTEM = (
    f"[{PROMPT_VERSION}] You edit an answer about board game rules. You get a DRAFT answer and the verified quotes it "
    "rests on. Rewrite the draft as plain, natural, logically ordered text in {lang}, as an experienced player would "
    "explain it at the table.\n"
    "Rules: use ONLY the draft and the quotes; add NO new rules, facts, numbers or names; drop nothing important; "
    "keep game terms exactly as in the draft (and in the known translations, if listed); if the draft has numbered "
    "steps, keep all of them in the same order and numbering; do not write document ids or page numbers; no fixed "
    "template, no headings unless the draft has them; do not mention the draft or the quotes.\n"
    'Reply with ONE JSON object: {{"answer": string}}.')


def build_messages(answer: str, quotes: Sequence[str], lang: str, known: dict | None) -> list[dict] | None:
    system = SYSTEM.format(lang=generation.lang_name(lang))
    qs = [q for q in quotes if q]
    while True:
        kn = ("\n\nKnown term translations: " + "; ".join(f"{o} = {t}" for o, t in list((known or {}).items())[:15])
              ) if known else ""
        user = ("DRAFT ANSWER:\n" + answer.strip() + "\n\nVERIFIED QUOTES:\n"
                + ("\n".join(f"- {q}" for q in qs) or "(none)") + kn)
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        if estimate_tokens(msgs) + MAX_COMPLETION <= generation.MAX_REQUEST_TOKENS:
            return msgs
        if not qs:
            return None
        qs.pop()


def _stems(text: str) -> set[str]:
    return {w.lower()[:5] for w in qt._TOKEN.findall(text or "")}


def check(rewrite: str, original: str, sources: Sequence[str], known: dict | None) -> bool:
    """Stage 3. sources = verified quotes and their translations."""
    r, o = " ".join((rewrite or "").split()), " ".join((original or "").split())
    if not r or not o or not (LEN_MIN <= len(r) / len(o) <= LEN_MAX):
        return False
    if generation.strip_internal_refs(rewrite) != rewrite.strip():
        return False
    mem = " ".join(f"{k} {v}" for k, v in (known or {}).items())
    pool = "\n".join([original, *sources, mem])
    if not qt.numbers(strip := qt.strip_numerators(rewrite), True) <= qt.numbers(pool, True):
        return False
    stems = _stems(pool)
    for name in qt.proper_names(strip.replace("\n", ". ")):
        if name.lower()[:5] not in stems:
            return False
    if len(_STEP.findall(rewrite)) < len(_STEP.findall(original)):
        return False
    return True


def simplify(router, ans: Any, lang: str, known: dict | None = None) -> str | None:
    """Rewritten answer text, or None (stage-1 answer stays). Never raises."""
    try:
        if ans.refusal or ans.parse_failed or not (ans.answer or "").strip():
            return None
        ver = [c for c in ans.citations if c.verified]
        quotes = [c.quote for c in ver]
        sources = quotes + [c.quote_translation for c in ver if c.quote_translation]
        msgs = build_messages(ans.answer, quotes, lang, known)
        if msgs is None:
            return None
        r = router.complete(router.model_for(ROLE), msgs, MAX_COMPLETION, OPERATION, temperature=0,
                            reasoning_effort="low", response_format=generation.JSON_MODE)
        out = json.loads(r.text)["answer"]
        if not isinstance(out, str):
            return None
        out = out.strip()
        return out if check(out, ans.answer, sources, known) else None
    except Exception:  # noqa: BLE001  (call failure, bad JSON, limits: silent fallback)
        return None
