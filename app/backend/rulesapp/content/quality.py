"""Quality gate for background content jobs: is a result complete, and ONE retry on the alternative model if not."""
from __future__ import annotations

import re
from typing import Any, Callable

from pydantic import BaseModel

from .. import schemas_api as S

MIN_OVERVIEW_SECTIONS = 4
MIN_CHECKLIST_ITEMS = 6
MIN_QUIZ_QUESTIONS = 5
MAX_DROPPED_SHARE = 0.15    # a card with a larger share of unsupported sentences left after repair fails the gate. Chosen
#   from reports/system/card_support_check_before.md: 13.7% of all sentences of the stored cards (205 judged) were below the
#   support threshold, per-card median 9.5%, p75 26.7%; after repair the remaining (dropped) share must be at most this
TEXT_CHECKS = True          # language / truncation / homoglyph checks in the gate (tests with canned fake text switch it off)
MIN_BUDGET_LEFT = 0.25      # skip the retry when the alternative model has less of its daily budget left
RETRY_MAX_WAIT_S = 70.0     # background retry may wait for the per-minute limit window (interactive default: yaml)
MODEL_GEMINI = "gemini-3.5-flash-lite"
MODEL_GEMINI_31 = "gemini-3.1-flash-lite"
MODEL_GPT_OSS = "openai/gpt-oss-120b"

_GOAL = re.compile(r"мет[аиуі]|ціл[ьі]|перемог|goal|object|aim|purpose|win", re.I)
# end-of-game stems: "перемо[гж]" covers перемога/переможець/переможцем, "вигра"/"програ" cover виграти/виграв/програш/програти
_END = re.compile(r"кін[ец]|заверш|закін|фінал|перемо[гж]|поразк|вигра|програ|end|finish|final|win|lose|defeat", re.I)
_TURN = re.compile(r"хід|ходу|ходів|раунд|фаз|етап|підготов|розстанов|turn|round|phase|setup|set up|preparation", re.I)


def alternative_models(first_model: str | None) -> list[str]:
    """Models for the quality-gate retry, best first: the OTHER Gemini (own daily quota), gpt-oss only as a last resort."""
    f = first_model or ""
    if f == MODEL_GEMINI_31:
        return [MODEL_GEMINI, MODEL_GPT_OSS]
    if f.startswith("gemini"):
        return [MODEL_GEMINI_31, MODEL_GPT_OSS]
    return [MODEL_GEMINI_31, MODEL_GEMINI]


def alternative_model(first_model: str | None) -> str:
    return alternative_models(first_model)[0]


def _label(p: Any) -> str:
    return f"{p.heading or ''} {(p.text or '')[:90]}"


def visible_text(kind: str, content) -> str:
    """All text a reader sees in a card that the model wrote (texts, headings, quiz explanations)."""
    from . import support
    content = support.coerce(kind, content)
    texts = [support.card_text(kind, content)]
    if kind == "overview":
        texts += [p.heading or "" for p in content.paragraphs]
    elif kind == "quiz":
        texts += [q.explanation or "" for q in content.questions]
    return "\n".join(texts)


def text_problems(kind: str, content, lang: str | None, corpus: str | None = None, title: str | None = None) -> dict:
    """Language / truncation / support / foreign-word findings of a card (empty dict = nothing wrong). No LLM.
    `corpus`: text of the rules fragments the card was built from; without it the foreign-word check is skipped."""
    from . import support
    from ..qa import foreign
    content = support.coerce(kind, content)       # stored JSON (dict) works as well as a content model
    out: dict = {}
    if lang and TEXT_CHECKS:
        verdict, sig = support.language_truncation(kind, content, lang)
        if verdict == "wrong":
            out["language"] = verdict
        mixed = support.card_mixed_script(kind, content)
        if mixed:
            out["homoglyphs"] = mixed[:10]
        if sig:
            out["truncation"] = sig
        if corpus is not None:
            leaks = foreign.check(visible_text(kind, content), corpus, trusted=[title or ""]).leaks
            if leaks:
                out["foreign"] = leaks[:10]
    sup = getattr(content, "support", None)
    # a quiz drops unsupported QUESTIONS one by one and the gate counts what is left (MIN_QUIZ_QUESTIONS): its share is not a defect
    if kind != "quiz" and sup is not None and sup.dropped_share > MAX_DROPPED_SHARE + 1e-9:
        out["unsupported_share"] = sup.dropped_share
    return out


def assess(kind: str, content: BaseModel | dict, lang: str | None = None, corpus: str | None = None,
           title: str | None = None) -> tuple[bool, int]:
    """(complete, number of verified sections/items). Works on a content model or on stored JSON (old rows).
    With `lang` the card must also pass the language/truncation checks and the unsupported-share limit."""
    if isinstance(content, dict):
        model_cls = {"checklist": S.ChecklistContent, "quiz": S.QuizContent}.get(kind, S.OverviewContent)
        content = model_cls.model_validate(content)
    bad = bool(text_problems(kind, content, lang, corpus, title))
    if kind == "checklist":
        n = len(content.items)
        return n >= MIN_CHECKLIST_ITEMS and not bad, n
    if kind == "quiz":
        n = len(content.questions)
        return n >= MIN_QUIZ_QUESTIONS and not bad, n
    paras = [p for p in content.paragraphs if p.sources]       # verified = has a confirmed source page
    heads = [_label(p) for p in paras]     # the prompt puts the goal first: the first section counts as the goal
    covers = (bool(heads) and any(_END.search(h) for h in heads)
              and any(_TURN.search(h) for h in heads))
    return len(paras) >= MIN_OVERVIEW_SECTIONS and covers and not bad, len(paras)


def budget_left(router, model: str) -> float:
    try:
        return router.daily_remaining_fraction(model)
    except Exception:  # noqa: BLE001 - unknown model / unreadable usage: be conservative
        return 0.0


def gate(kind: str, router, gen: Callable[..., tuple[Any, Any, Any]], *, attempts: int = 1,
         lang: str | None = None, corpus_for: Callable[[Any], str] | None = None,
         title: str | None = None) -> tuple[Any, Any, Any, dict]:
    """gen(model=None, max_wait_s=None) -> (content, generated, scope). Runs it once; if the result is incomplete and the
    alternative model has >= 25% of its daily budget, ONE retry on that model (wait up to 70 s for the minute window).
    Keeps the result with more verified sections (tie: the first). Returns (content, generated, scope, quality)."""
    content, g, scope = gen()
    corpus = corpus_for(scope) if corpus_for else None      # fragments of the scope: names that may stay in another script
    complete, n = assess(kind, content, lang, corpus, title)
    retried = False
    if not complete:
        alt = next((a for a in alternative_models(g.model) if budget_left(router, a) >= MIN_BUDGET_LEFT), None)
        if alt is not None:
            retried = True
            try:
                c2, g2, s2 = gen(model=alt, max_wait_s=RETRY_MAX_WAIT_S)
                corpus2 = corpus_for(s2) if corpus_for else None
                ok2, n2 = assess(kind, c2, lang, corpus2, title)
                if (ok2, n2) > (complete, n):        # complete beats incomplete, then more verified sections
                    content, g, scope, complete, n, corpus = c2, g2, s2, ok2, n2, corpus2
            except Exception:  # noqa: BLE001 - a failed retry never loses the first result
                pass
    q = {"complete": complete, "sections": n, "retried": retried, "attempts": attempts}
    problems = text_problems(kind, content, lang, corpus, title)
    if problems:
        q["problems"] = problems
    return content, g, scope, q
