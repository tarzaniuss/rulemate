"""Answer critic (experiments/answer_critic.yaml, variant B). ONE extra call on the `content` role model (own daily quota)
reads the question, the draft answer and the SAME excerpts the generator saw (numbered; plus the V3 notes if there are
any) and returns {"ok", "issues", "revised"}. ok / failed call / invalid JSON / quota -> the draft stays, silently.
A usable `revised` replaces the draft BEFORE the normal post-processing (textclean, citation refinement, coverage).
Everything here is general: no word lists, no per-game or per-question rules. Switched by Settings.ANSWER_CRITIC (off)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

from ragrules.eval.citation_parse import loads_lenient
from ragrules.llm.router import estimate_tokens

from .. import budget

PROMPT_VERSION = "critic2"
ROLE = "content"
OPERATION = "app_answer_critic"
ISSUE_TYPES = ("not_direct", "missing_condition", "wrong", "missing_fact", "unsupported")
MAX_COMPLETION = 1800
SAFETY = 80
MAX_GROWTH = 3.0          # a revision longer than this multiple of the draft (+ 300 chars) is not used

SYSTEM = (
    "You are a strict reviewer of answers about board-game rules. You get the asker's QUESTION, a DRAFT answer and the "
    "numbered rule EXCERPTS the draft was written from (the only source of truth; \"Game notes\", if present, only help "
    "you understand the game and are not rules text). Check the draft and, only if needed, rewrite it.\n"
    "Check:\n"
    "1. DIRECT: the first sentence answers exactly what was asked (the number, yes/no, the name, the step asked for), "
    "not a related or more general question. If the rules do not state it, the first sentence says so plainly.\n"
    "2. CONDITIONS: every rule the draft states carries the conditions, limits and exceptions that the excerpts attach "
    "to it (who, when, how many, only after/if/unless). A rule stated without its condition is wrong. When the "
    "excerpts give DIFFERENT versions of the same rule for different states (a basic and an upgraded/flipped side, a "
    "player count, a game mode or difficulty, a beginner or full game), the answer must say which version gives which "
    "result; stating only one version as if it always applied is wrong.\n"
    "3. CONSISTENT: nothing in the draft contradicts the excerpts, and every number and name in it occurs in the excerpts.\n"
    "4. COMPLETE: add only facts the question needs and the excerpts give (including the contrast or the other case "
    "when the question asks for a difference or a choice). Do not add anything else.\n"
    "Reply with ONLY this JSON object: {\"ok\": boolean, \"issues\": [{\"type\": \"not_direct\"|\"missing_condition\"|"
    "\"wrong\"|\"missing_fact\"|\"unsupported\", \"detail\": string (one short sentence), \"excerpt\": integer|null "
    "(the number of the excerpt that shows it)}], \"revised\": string|null}.\n"
    "If the draft is fine: {\"ok\": true, \"issues\": [], \"revised\": null}. Otherwise ok=false, list the issues and "
    "give in \"revised\" the COMPLETE corrected answer. Rules for \"revised\": same language as the draft; same plain "
    "style and format (keep the draft's wording wherever it is correct); do not lengthen without need; do NOT write "
    "citation markers, document ids, page numbers or excerpt numbers in it (the draft has none; the citations are "
    "handled separately); state only what the excerpts support."
)


def _get(o: Any, k: str):
    return o.get(k) if isinstance(o, dict) else getattr(o, k, None)


@dataclass
class CriticResult:
    status: str                              # ok | revised | issues_only | invalid | error | skipped
    issues: list[dict] = field(default_factory=list)
    revised: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0
    model: str | None = None
    detail: str | None = None

    def to_dict(self) -> dict:
        return {"status": self.status, "used_revision": self.status == "revised", "issues": self.issues,
                "model": self.model, "latency_s": round(self.latency_s, 3), "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens, **({"detail": self.detail} if self.detail else {})}


def build_messages(question: str, draft: str, excerpts: Sequence[Any], hrag: Any = None) -> list[dict]:
    parts = []
    notes = (getattr(hrag, "notes", None) or {}) if hrag is not None else {}
    for i, c in enumerate(excerpts, 1):
        pages = _get(c, "pages") or [1]
        note = notes.get(_get(c, "id"))
        head = f"[{i}] (document {_get(c, 'document_id')}, page {pages[0]})"
        parts.append(head + (f"\nNote (not rules text): {note}" if note else "") + "\n" + (_get(c, "text") or "").strip())
    body = "EXCERPTS:\n\n" + ("\n\n".join(parts) if parts else "(none)")
    block = getattr(hrag, "block", "") if hrag is not None else ""
    if block:
        body += "\n\n" + block
    user = f"{body}\n\nQUESTION: {question}\n\nDRAFT ANSWER:\n{draft}"
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def parse(text: str, draft: str) -> tuple[str, list[dict], str | None]:
    """(status, issues, revised) of a raw reply. status invalid -> the caller keeps the draft."""
    try:
        d = loads_lenient(text)
    except Exception:  # noqa: BLE001
        return "invalid", [], None
    if not isinstance(d, dict) or not isinstance(d.get("ok"), bool):
        return "invalid", [], None
    issues = []
    for it in d.get("issues") or []:
        if isinstance(it, dict) and it.get("type") in ISSUE_TYPES:
            ex = it.get("excerpt")
            issues.append({"type": it["type"], "detail": str(it.get("detail") or "")[:300],
                           "excerpt": ex if isinstance(ex, int) and not isinstance(ex, bool) else None})
    if d["ok"]:
        return "ok", issues, None
    rev = d.get("revised")
    if not isinstance(rev, str) or not rev.strip():
        return "issues_only", issues, None
    rev = rev.strip()
    if len(rev) > MAX_GROWTH * len(draft) + 300 or rev == draft.strip():
        return "issues_only", issues, None
    return "revised", issues, rev


def review(router, question: str, draft: str, excerpts: Sequence[Any], hrag: Any = None) -> CriticResult:
    """One critic call; never raises. The caller uses `.revised` only when status == "revised"."""
    try:
        model = router.model_for(ROLE)
        msgs = build_messages(question, draft, excerpts, hrag)
        cap = budget.model_cap(router, model, ROLE)
        comp = min(MAX_COMPLETION, cap - estimate_tokens(msgs) - SAFETY)
        if comp < 400:
            return CriticResult("skipped", model=model, detail="no_room")
        r = router.complete(model, msgs, comp, OPERATION, temperature=0, response_format={"type": "json_object"},
                            use_cache=True, allow_fallback=False, use_model_params=True)
    except Exception as e:  # noqa: BLE001  (limit, transport, too large: the draft stays)
        return CriticResult("error", detail=type(e).__name__)
    status, issues, revised = parse(r.text, draft)
    return CriticResult(status, issues, revised, r.prompt_tokens, r.completion_tokens, r.latency_s, r.model)
