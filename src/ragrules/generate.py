"""P10: answer generation from pre-built contexts (prompt, size guard, call, contexts.jsonl validator).

contexts.jsonl format (one JSON object per line, one line per question):
  {"question_id": "ag_wingspan_01",
   "contexts": [{"chunk_id": "...", "document_id": "wingspan", "page": 2,
                 "section_path": ["Setup"], "text": "..."}, ...]}      # ordered, best first
`page` is 1-based (page of the chunk; for multi-page chunks the first page). Unanswerable questions
also get contexts (whatever retrieval returned). The file holds rule text: keep it out of git.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ragrules.llm.router import estimate_tokens

PROMPT_VERSION = "p10-answer-v1"
MAX_REQUEST_TOKENS = 6000
DEFAULT_MAX_COMPLETION = 1600          # P4: rag_answer at reasoning_effort=medium needs >= 1600
REFUSAL_MARKER = "[NO_ANSWER_IN_CONTEXT]"
LANG_NAME = {"en": "English", "uk": "Ukrainian"}
CTX_KEYS = ("chunk_id", "document_id", "page", "section_path", "text")

SYSTEM_TEMPLATE = (
    "You answer questions about board game rules. Use ONLY the numbered rule excerpts provided by the "
    "user; do not use outside knowledge.\n"
    "Rules for the answer:\n"
    "1. Answer in {lang}.\n"
    "2. Support every claim with a citation in the format [doc, p.N], where doc and N are the document id "
    "and page shown in the header of the excerpt you used. Quote short phrases from the excerpt in their "
    "original language (do not translate the quoted phrase).\n"
    "3. If the excerpts do not contain the answer, do not guess. Begin your reply with the exact marker "
    + REFUSAL_MARKER + " and then say briefly, in {lang}, that the provided rules do not answer the question "
    "(and, if useful, what related information they do contain).\n"
    "4. If the excerpts answer only part of the question, answer that part and state what is missing.\n"
    "5. Be concise: a direct answer first, then the supporting citation(s)."
)


@dataclass
class AnswerPrompt:
    messages: list[dict]
    used_chunk_ids: list[str]
    context_tokens: int
    context_truncated: bool          # some excerpt was shortened or dropped to fit the 6000-token cap
    est_prompt_tokens: int
    max_completion_tokens: int


@dataclass
class GenResult:
    answer: str
    usage: dict                      # prompt, completion, reasoning, cached
    latency_s: float
    finish_reason: str | None
    truncated: bool                  # finish_reason == "length"
    model: str
    provider: str
    cached: bool = False
    refusal: bool = False
    extra: dict = field(default_factory=dict)


def count_tokens(text: str) -> int:
    return estimate_tokens([{"role": "user", "content": text}])


def is_refusal(answer: str | None) -> bool:
    return bool(answer) and REFUSAL_MARKER in answer


def format_context(i: int, c: dict) -> str:
    sec = " > ".join(c.get("section_path") or []) or "-"
    return f"[{i}] doc: {c['document_id']} | page: {c['page']} | section: {sec}\n{c['text'].strip()}"


def _messages(question_text: str, ctx_blocks: list[str], lang: str) -> list[dict]:
    system = SYSTEM_TEMPLATE.format(lang=LANG_NAME.get(lang, "English"))
    body = "Rule excerpts:\n\n" + ("\n\n".join(ctx_blocks) if ctx_blocks else "(none)")
    user = f"{body}\n\nQuestion: {question_text}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def build_answer_prompt(question, contexts: list[dict], lang: str | None = None,
                        max_completion_tokens: int = DEFAULT_MAX_COMPLETION,
                        max_request_tokens: int = MAX_REQUEST_TOKENS) -> AnswerPrompt:
    """question: Question or object with .text/.language. contexts: ordered list of CTX dicts.
    Trims the context (shortens the last excerpt by 25% at a time, then drops it) until
    estimated prompt + max_completion_tokens <= max_request_tokens."""
    lang = lang or getattr(question, "language", "en")
    qtext = question.text
    items = [dict(c) for c in contexts]
    truncated = False
    while True:
        blocks = [format_context(i + 1, c) for i, c in enumerate(items)]
        msgs = _messages(qtext, blocks, lang)
        est = estimate_tokens(msgs)
        if est + max_completion_tokens <= max_request_tokens:
            break
        if not items:
            raise ValueError("question + system prompt alone exceed the request cap")
        truncated = True
        last = items[-1]
        if len(last["text"]) > 300:
            last["text"] = last["text"][: int(len(last["text"]) * 0.75)].rstrip() + " ..."
        else:
            items.pop()
    ctx_tokens = count_tokens("\n\n".join(blocks)) if blocks else 0
    return AnswerPrompt(messages=msgs, used_chunk_ids=[c["chunk_id"] for c in items], context_tokens=ctx_tokens,
                        context_truncated=truncated, est_prompt_tokens=est,
                        max_completion_tokens=max_completion_tokens)


def generate_answer(router, model: str, prompt: AnswerPrompt, reasoning_effort: str | None = None,
                    operation: str = "p10_answer", use_cache: bool = True) -> GenResult:
    """One LLM call through the router (use a Router(mode="experiment") so the model is never swapped)."""
    r = router.complete(model, prompt.messages, prompt.max_completion_tokens, operation,
                        temperature=0, reasoning_effort=reasoning_effort, use_cache=use_cache,
                        allow_fallback=False)
    return GenResult(
        answer=r.text or "", latency_s=r.latency_s, finish_reason=r.finish_reason,
        truncated=(r.finish_reason == "length"), model=r.model, provider=r.provider, cached=r.cached,
        usage={"prompt": r.prompt_tokens, "completion": r.completion_tokens,
               "reasoning": r.reasoning_tokens, "cached": r.cached_tokens},
        refusal=is_refusal(r.text))


# ---- contexts.jsonl validator

def load_contexts(path) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        d = json.loads(line)
        qid = d.get("question_id")
        if not qid or qid in out:
            raise ValueError(f"line {n}: missing or duplicate question_id {qid!r}")
        out[qid] = d.get("contexts", [])
    return out


def validate_contexts(ctxs: dict[str, list[dict]], question_ids: list[str]) -> list[str]:
    """Return a list of human-readable problems (empty = OK)."""
    errs: list[str] = []
    for qid in question_ids:
        if qid not in ctxs:
            errs.append(f"{qid}: no contexts line")
    for qid, lst in ctxs.items():
        if not isinstance(lst, list):
            errs.append(f"{qid}: contexts is not a list")
            continue
        for i, c in enumerate(lst):
            miss = [k for k in CTX_KEYS if k not in c]
            if miss:
                errs.append(f"{qid}[{i}]: missing keys {miss}")
                continue
            if not isinstance(c["page"], int) or c["page"] < 1:
                errs.append(f"{qid}[{i}]: page must be int >= 1")
            if not isinstance(c["section_path"], list):
                errs.append(f"{qid}[{i}]: section_path must be a list")
            if not isinstance(c["text"], str) or not c["text"].strip():
                errs.append(f"{qid}[{i}]: empty text")
    return errs
