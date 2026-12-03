"""Follow-up question suggestions shown under an answer (chips).

ONE small service-model call per answer, made on demand after the answer is shown (it never delays the answer). Input:
the game title, the question, the answer and the texts of the cited rule passages, so the suggestions point to things
the rules cover. Output (validated): up to 3 short questions in the answer language. The result is stored in the
assistant message (`answer_json["followups"]`), so repeated requests are free. Any failure -> [] (no chips)."""
from __future__ import annotations

import json
import re
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from ragrules.llm.router import estimate_tokens

from .. import models as m
from . import generation

PROMPT_VERSION = "app-followups-v1"
OPERATION = "app_followups"
ROLE = "service"
MAX_COMPLETION = 500
MAX_REQUEST = 2600
N = 3
MAX_CHARS = 110
MAX_CHUNKS = 6
QUESTION_CLIP, ANSWER_CLIP, CHUNK_CLIP = 400, 1400, 700

SYSTEM = (
    f"[{PROMPT_VERSION}] You suggest follow-up questions for a board game rules chat. A player asked a question and "
    "got the answer below, based on the rule passages below. Write {n} questions this player would naturally ask NEXT "
    "about the rules.\n"
    "- Each question must be about something the rule passages below actually cover (another condition, an exception, "
    "a related number or step, what happens next), so that it can be answered from the rules.\n"
    "- Do not repeat what the answer already says; do not rephrase the original question.\n"
    "- Short (at most 12 words), concrete, one question each, asked as the player would ask it.\n"
    "- Write in {lang}; keep game terms as the answer writes them; no quotes, no numbering, no markdown.\n"
    "- Never ask about the rulebook, pages or the assistant itself.\n"
    'Reply with ONE JSON object: {{"questions": [string, ...]}}')


def _clip(s: str, n: int) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def build_messages(game_title: str, question: str, answer: str, passages: Sequence[str], lang: str) -> list[dict] | None:
    """Within MAX_REQUEST - MAX_COMPLETION tokens: passages are dropped from the end first; None if still too large."""
    ps = [_clip(p, CHUNK_CLIP) for p in passages[:MAX_CHUNKS]]
    while True:
        body = "\n\n".join(f"[{i + 1}] {p}" for i, p in enumerate(ps)) or "(none)"
        msgs = [{"role": "system", "content": SYSTEM.format(n=N, lang=generation.lang_name(lang))},
                {"role": "user", "content": f"Game: {_clip(game_title, 80)}\n\nQuestion: {_clip(question, QUESTION_CLIP)}\n\n"
                                            f"Answer: {_clip(answer, ANSWER_CLIP)}\n\nRule passages:\n{body}"}]
        if estimate_tokens(msgs) + MAX_COMPLETION <= MAX_REQUEST:
            return msgs
        if not ps:
            return None
        ps.pop()


def _norm(s: str) -> str:
    return re.sub(r"[^\w]+", " ", s.lower()).strip()


def parse(text: str, question: str) -> list[str]:
    """Up to N distinct questions; each a single line, <= MAX_CHARS, ending with '?'; the asked question is skipped."""
    try:
        qs = json.loads(text).get("questions")
    except Exception:  # noqa: BLE001
        return []
    if not isinstance(qs, list):
        return []
    out, seen = [], {_norm(question)}
    for q in qs:
        if not isinstance(q, str):
            continue
        q = re.sub(r"^\s*(?:\d+[.)]|[-•*])\s*", "", " ".join(q.split())).strip().strip('"«»')
        if not q or len(q) > MAX_CHARS or not q.endswith("?") or _norm(q) in seen:
            continue
        seen.add(_norm(q))
        out.append(q)
    return out[:N]


def _context(db: Session, msg: m.Message) -> tuple[str, str, str, list[str]] | None:
    """(game title, question, lang, cited passages) of an assistant message; None if it is not a rules answer."""
    aj = msg.answer_json or {}
    if msg.role != m.MessageRole.assistant or aj.get("refusal") or not (msg.text or "").strip():
        return None
    prev = db.scalars(select(m.Message).where(m.Message.conversation_id == msg.conversation_id,
                                              m.Message.id < msg.id, m.Message.role == m.MessageRole.user)
                      .order_by(m.Message.id.desc()).limit(1)).first()
    if prev is None:
        return None
    ids = list(dict.fromkeys(c.get("chunk_id") for c in aj.get("citations") or [] if c.get("chunk_id")))[:MAX_CHUNKS]
    texts = {c.id: c.text for c in db.scalars(select(m.Chunk).where(m.Chunk.id.in_(ids)))} if ids else {}
    passages = [texts[i] for i in ids if i in texts]
    if not passages:                                   # no chunk ids stored: the verbatim quotes still show the topic
        passages = [c.get("quote") for c in aj.get("citations") or [] if c.get("quote")][:MAX_CHUNKS]
    game = msg.conversation.game
    return (game.title if game else ""), (aj.get("understood_as") or prev.text), (msg.lang or prev.lang or "uk"), passages


def suggest(db: Session, router, message_id: int) -> list[str] | None:
    """Stored suggestions, or one call to make them; None if the message does not exist."""
    msg = db.get(m.Message, message_id)
    if msg is None:
        return None
    aj = msg.answer_json or {}
    if isinstance(aj.get("followups"), list) and aj.get("followups_version") == PROMPT_VERSION:
        return list(aj["followups"])
    ctx = _context(db, msg)
    if ctx is None:
        return []
    title, question, lang, passages = ctx
    msgs = build_messages(title, question, msg.text, passages, lang)
    if msgs is None:
        return []
    try:
        r = router.complete(router.model_for(ROLE), msgs, MAX_COMPLETION, OPERATION, temperature=0,
                            reasoning_effort="low", response_format=generation.JSON_MODE)
    except Exception:  # noqa: BLE001  (limits, transport: no chips, nothing stored so a later request may retry)
        return []
    qs = parse(r.text, question)
    if qs:
        msg.answer_json = {**aj, "followups": qs, "followups_version": PROMPT_VERSION}
        flag_modified(msg, "answer_json")
        db.commit()
    return qs
