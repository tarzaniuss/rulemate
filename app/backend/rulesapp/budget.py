"""Per-model request caps and the context budgets derived from them (DECISIONS 34).

Experiments keep 6000 tokens per request. In the system the cap is per model (limits_system.yaml `max_request_tokens`):
a big-context model (Gemini, 16000) gets bigger completion and context budgets; Groq/local models stay at 6000 (and are
used as fallbacks with a request rebuilt for their cap). Every number here is computed from the cap; at BASE_CAP the old
values are returned unchanged."""
from __future__ import annotations

BASE_CAP = 6000            # experiments, Groq (tpm 8000), local model
BIG_CAP = 12000            # from this cap the larger completion is used
REQUEST_SAFETY = 80        # the router's token estimate may differ slightly from ours
PROMPT_RESERVE = 2200      # system prompt + question + settings in the answer request (measured 1700-2100)

ANSWER_COMPLETION = 1600
ANSWER_COMPLETION_BIG = 4000     # long verbatim quotes + their translations (DECISIONS 34)
PLAIN_CONTEXT = 2500       # general / plain questions at BASE_CAP
PLAIN_CONTEXT_MAX = 9000
SECTION_CONTEXT = 3800     # whole-section expansion at BASE_CAP
SECTION_CONTEXT_MAX = 8000
N_CANDIDATES = 30          # retrieval + rerank candidates at BASE_CAP
N_CANDIDATES_BIG = 40
CONTENT_CONTEXT = 3500     # overview / checklist / quiz fragments at BASE_CAP
CONTENT_CONTEXT_MAX = 7000
CONTENT_PROMPT_RESERVE = 1500


def model_cap(router, model: str | None = None, role: str = "chat") -> int:
    """Cap of `model` (default: the primary model of `role`). Routers without caps (stubs) -> BASE_CAP."""
    try:
        return int(router.request_cap(model or router.model_for(role)))
    except Exception:  # noqa: BLE001
        return BASE_CAP


def answer_completion(cap: int) -> int:
    return ANSWER_COMPLETION_BIG if cap >= BIG_CAP else ANSWER_COMPLETION


def _room(cap: int, completion: int, reserve: int) -> int:
    return cap - completion - reserve - REQUEST_SAFETY


def plain_context(cap: int) -> int:
    """Tokens of fragments for a general / plain question."""
    if cap <= BASE_CAP:
        return PLAIN_CONTEXT
    return max(PLAIN_CONTEXT, min(_room(cap, answer_completion(cap), PROMPT_RESERVE), PLAIN_CONTEXT_MAX))


def section_context(cap: int) -> int:
    """Tokens for a whole setup / turn section plus anchors."""
    if cap <= BASE_CAP:
        return SECTION_CONTEXT
    return max(SECTION_CONTEXT, min(_room(cap, answer_completion(cap), PROMPT_RESERVE), SECTION_CONTEXT_MAX))


def n_candidates(cap: int) -> int:
    return N_CANDIDATES_BIG if cap > BASE_CAP else N_CANDIDATES


def content_completion(cap: int, base: int, big: int) -> int:
    return big if cap > BASE_CAP else base


def content_context(cap: int, completion: int) -> int:
    if cap <= BASE_CAP:
        return CONTENT_CONTEXT
    return max(CONTENT_CONTEXT, min(_room(cap, completion, CONTENT_PROMPT_RESERVE), CONTENT_CONTEXT_MAX))
