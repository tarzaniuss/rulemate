"""Quiz (F11, S4.3): 5-10 multiple-choice questions (4 options, one correct) about the game rules. The correct answer of
every question carries document_id + page + a VERBATIM quote that is verified against the provided fragments
(textnorm, >= 80% of quote words); questions without a verified quote are dropped. Options are shuffled on the client."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ragrules.eval.evidence_check import quote_coverage
from ragrules.llm.router import estimate_tokens
from ragrules.textnorm import words

from .. import models as m
from .. import schemas_api as S
from ..qa import generation, ordering, quote_translation, retrieval, terms
from .common import (CONTEXT_BUDGET, MAX_REQUEST_TOKENS, caps, generate_capped, REQUEST_SAFETY, ContentGenerationError, Generated)
from .common import STYLE_RULE, drop_echo_parens, drop_foreign_parens
from .overview import anchor_chunks

GUARD_COMPLETION = 2600     # one call of 5 questions with translated quotes on a model with a 6000 cap (Groq / local)
BIG_COMPLETION = 5000       # model with a bigger cap (Gemini): gemini-3.1-flash-lite spends 1600-1900 tokens on hidden
#   thinking BEFORE the answer and counts them in max_completion_tokens (cache/ledger.jsonl: 1620-1921 reasoning of 1986 at
#   the former cap of 2000 -> the reply was cut off after 0-1 questions = "invalid JSON twice")

KIND = "quiz"
PROMPT_VERSION = "app-quiz-v10"   # v10: bank of 16 per level (more calls); prompt text as v9
OPERATION = "app_quiz"
ROLE = "content"
# one query per rule section so that the fragments come from different parts of the rulebook
QUERIES = ["goal of the game, how to win", "game setup, preparation, starting resources",
           "turn structure, what a player does on a turn", "end of the game, final scoring, tie",
           "special rules, exceptions, restrictions, limits"]
# difficulty levels (experiments/quiz_levels.yaml): own rule queries and an own block of instructions per level
LEVELS = ("basic", "standard", "expert")
DEFAULT_LEVEL = "basic"
LEVEL_QUERIES = {
    "basic": QUERIES,
    "standard": ["what a player can do on a turn, actions and their costs", "conditions and requirements to take an action",
                 "how an action is resolved, what the player gets", "end of a round, what happens between rounds",
                 "scoring details, how points are counted"],
    "expert": ["exceptions, cannot, unless, except", "limits, maximum, minimum, runs out, not enough",
               "timing: immediately, at the end of, before, after, when is it checked", "ties, tie-breaker, simultaneous",
               "special cases, clarifications, interaction of two rules"],
}
LEVEL_RULES = {
    "basic": ("LEVEL: beginner. Ask what a person needs before the first game: the goal, what a player does on a turn, "
              "the main actions and what they give, how a round and the game end, how points are scored. One fact per "
              "question. Do not ask about component counts, setup quantities or other numbers that do not change how "
              "one plays."),
    "standard": ("LEVEL: player. EVERY question is a short concrete game SITUATION (1-2 sentences in the second person: "
                 "what the player has, wants to do or what has just happened) followed by a question about what "
                 "happens, what is allowed or what the player gets. Answering must need a rule TOGETHER WITH its "
                 "condition, cost or limit. No definitions and no bare numbers to recall."),
    "expert": ("LEVEL: expert. Ask about edge cases: an exception to a general rule, a limit or cap, the exact moment "
               "something happens or is checked, what happens when something runs out, ties, how two rules interact. "
               "Prefer a short situation (1-2 sentences). The wrong options are the typical misreadings: the general "
               "rule without its exception, the wrong moment, a limit off by one, a similar rule from another part of "
               "the excerpts."),
}
LEVEL_BANK = {"basic": 16, "standard": 16, "expert": 16}   # 2 runs of 8 without repeats (Vadym, 2026-11-30)


def norm_level(level: str | None) -> str:
    return level if level in LEVELS else DEFAULT_LEVEL


PER_QUERY_BUDGET = 800
ANCHOR_BUDGET = 500
MIN_QUESTIONS = 5
MAX_QUESTIONS = 16          # bank per level; the client draws a run of 8 from it
ASK_QUESTIONS = 8           # questions asked when the whole context goes into one call
GROUPS = 3                  # calls over different parts of the rules (split_groups)
ASK_PER_CALL = 5            # questions asked per call when the context is split (2 x 5 = up to MAX_QUESTIONS)
MIN_CHUNKS_PER_GROUP = 2
TOPUP_BELOW = 14            # fewer valid questions than this after the main calls -> top-up call(s)
TOPUP_ASK = 4
MAX_TOPUPS = 4
MAX_CALLS = 7               # model calls per quiz (main + top-up); each call has its own invalid-JSON retry inside
DUPLICATE_JACCARD = 0.8     # two questions sharing this share of their words are duplicates ...
SAME_QUOTE_JACCARD = 0.5    # ... and with the same quote already from this share (two phrasings of one fact)
MIN_QUOTE_WORDS = 4
THRESHOLD = 0.8


class LLMQuestion(BaseModel):
    question: str
    options: list[str]
    correct_index: int
    explanation: str | None = None
    document_id: str
    page: int
    quote: str
    quote_translation: str | None = None


class LLMQuiz(BaseModel):
    questions: list[dict]


SYSTEM_TEMPLATE = (
    "You write a multiple-choice QUIZ about the rules of a board game for a rules assistant, using ONLY the rule "
    "excerpts from the user. Do not use outside knowledge.\n"
    "Reply with ONE JSON object and nothing else, of this shape:\n"
    '{{"questions": [{{"question": string, "options": [string, string, string, string], "correct_index": integer, '
    '"explanation": string, "document_id": string, "page": integer, "quote": string, "quote_translation": string '
    'or null}}]}}\n'
    "Rules:\n"
    "1. Write {n} questions, each with exactly 4 options and exactly one correct option (correct_index is 0-3). Wrong "
    "options must be clearly wrong according to the excerpts but PLAUSIBLE to someone who read the rules carelessly "
    "(a neighbouring number, the rule without its condition, a similar rule from elsewhere in the excerpts, the wrong "
    "moment of the turn). Never write joke or absurd options; all 4 options have the same form and similar length.\n"
    "2. Ask about the GAME RULES (goal, setup, actions, turn order, scoring, end of game, special rules, numbers and "
    "limits). Never ask about authors, publisher, layout, page numbers or the document itself. Ask about the normal "
    "game: skip rules that apply only to a solo mode, an automated opponent or an optional variant, unless the "
    "excerpts contain nothing else.\n"
    "3. Questions must be unambiguous and answerable from the excerpts alone. Spread the questions over DIFFERENT parts "
    "of the rules. Do not name the game in the questions (say \"the game\" if needed).\n"
    '4. "quote" is a VERBATIM copy (no changes, no translation) of the COMPLETE passage of ONE excerpt that proves '
    'the correct option (whole sentence(s) or step, as long as needed; never cut before a number or condition). "document_id" and "page" are copied from that excerpt\'s header [doc=<id> page=<n>].\n'
    '5. "explanation" is one or two short sentences saying why the correct option is right (and, if useful, why the '
    'most tempting wrong option is wrong).\n'
    "6. Write question, options and explanation in {lang}, but keep the quote exactly as in the excerpt "
    "(in its original language).\n"
    "7. No markdown.\n"
    "8. " + STYLE_RULE + "\n"
    "9. {level_rule}"
)


def select_fragments(db: Session, game_id: int, selected: Sequence[str], *, embed=None, rerank=None, qdrant=None,
                     budget: int = CONTEXT_BUDGET, cap: int = MAX_REQUEST_TOKENS,
                     queries: Sequence[str] = QUERIES) -> tuple[list[retrieval.RetrievedChunk], list[str]]:
    """One retrieval per rules section, interleaved by rank (every section is represented), plus a few anchors."""
    scope = retrieval.scope_for(db, game_id, selected)
    game = db.get(m.Game, game_id)
    ordered = sorted(scope, key=lambda d: (d != game.base_document_id, d))
    per_query = [[c for c in retrieval.retrieve(db, game_id, selected, q, embed=embed, rerank=rerank, qdrant=qdrant,
                                    budget_tokens=int(PER_QUERY_BUDGET * budget / CONTEXT_BUDGET), scope=scope,
                                    n_candidates=caps.n_candidates(cap)).chunks
                  if not retrieval.is_figdesc(c)] for q in queries]   # quotes are rules text, never a figure description
    chosen: list[retrieval.RetrievedChunk] = []
    seen: set[str] = set()
    used = 0

    def add(c) -> None:
        nonlocal used
        t = int(c.tokens or 0) or max(1, len(c.text) // 4)
        if c.id in seen or used + t > budget:
            return
        seen.add(c.id)
        used += t
        chosen.append(c)

    for i in range(max((len(x) for x in per_query), default=0)):
        for lst in per_query:
            if i < len(lst):
                add(lst[i])
    for c in anchor_chunks(db, ordered, budget=ANCHOR_BUDGET):
        add(c)
    return chosen, scope


def build_messages(chunks: Sequence[Any], lang: str, n: int = ASK_QUESTIONS, doc_rank: dict[str, int] | None = None,
                   cap: int = MAX_REQUEST_TOKENS, completion: int = GUARD_COMPLETION,
                   avoid: Sequence[str] = (), level: str = DEFAULT_LEVEL) -> tuple[list[dict], list[Any]]:
    """`avoid`: texts of questions that are already written (top-up call): the model must ask about something else."""
    system = SYSTEM_TEMPLATE.format(lang=generation.lang_name(lang), n=n, level_rule=LEVEL_RULES[norm_level(level)])
    tail = "Write the quiz now."
    if avoid:
        tail = ("Questions that are ALREADY written (do not repeat or rephrase them, ask about other rules):\n"
                + "\n".join(f"- {a}" for a in avoid) + "\n\nWrite the new questions now.")
    used = list(chunks)
    while True:
        shown = ordering.sort_chunks(used, doc_rank)   # trim by priority first, the model sees document order
        body = "Rule excerpts:\n\n" + "\n\n".join(generation.format_fragment(c) for c in shown)
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": f"{body}\n\n{tail}"}]
        if estimate_tokens(msgs) + completion + REQUEST_SAFETY <= cap:
            return msgs, shown
        if not used:
            raise ValueError("quiz prompt alone exceeds the request cap")
        used.pop()


def _qkey(text: str) -> str:
    return " ".join(words(text))


def _is_duplicate(q: Any, kept: Sequence[Any]) -> bool:
    """Same question (word-for-word), or one that shares >= DUPLICATE_JACCARD of its words with a kept question
    (>= SAME_QUOTE_JACCARD when both rest on the same quote)."""
    a, qa = set(words(q.question)), _qkey(q.quote)
    for k in kept:
        b = set(words(k.question))
        if a == b:
            return True
        if a and b:
            j = len(a & b) / len(a | b)
            if j >= DUPLICATE_JACCARD or (j >= SAME_QUOTE_JACCARD and qa == _qkey(k.quote)):
                return True
    return False


def split_groups(chunks: Sequence[Any], doc_rank: dict[str, int] | None, groups: int = GROUPS) -> list[list[Any]]:
    """Distinct source passages per call: the chunks in document order cut into `groups` contiguous parts of about equal
    size in tokens (setup and goal fall into the first part, scoring and the end into the last). Inside a part the original
    priority order is kept (the request builder trims the end first). Too few chunks -> one group."""
    ordered = ordering.sort_chunks(chunks, doc_rank)
    if groups <= 1 or len(ordered) < groups * MIN_CHUNKS_PER_GROUP:
        return [list(chunks)]
    toks = [int(c.tokens or 0) or max(1, len(c.text) // 4) for c in ordered]
    total, acc, parts, cur = sum(toks), 0, [], []
    for c, t in zip(ordered, toks):
        if len(parts) < groups - 1 and acc >= total * (len(parts) + 1) / groups and cur:
            parts.append(cur)
            cur = []
        cur.append(c)
        acc += t
    parts.append(cur)
    prio = {c.id: i for i, c in enumerate(chunks)}
    return [sorted(p, key=lambda c: prio.get(c.id, 0)) for p in parts if p]


def verify_questions(raw: Sequence[Any], chunks: Sequence[Any], no_translate_docs: set[str] | None = None,
                     memory: dict | None = None) -> tuple[list[S.QuizQuestion], int]:
    """Keep only well-formed questions whose quote is found (>= 80% of words, one fragment of the same document).
    Per question: 4 distinct non-empty options, a valid correct_index, a non-empty explanation, a verified quote. A bad
    question is dropped, never the whole quiz. The page is corrected to a page of the matching fragment.
    Returns (questions, number dropped)."""
    out: list[S.QuizQuestion] = []
    dropped = 0
    seen_q: set[str] = set()
    for item in raw:
        try:
            q = LLMQuestion.model_validate(item)
        except ValidationError:
            dropped += 1
            continue
        opts = [o.strip() for o in q.options]
        ok = (len(opts) == 4 and all(opts) and len({_qkey(o) for o in opts}) == 4 and 0 <= q.correct_index < 4
              and bool(q.question.strip()) and _qkey(q.question) not in seen_q
              and bool((q.explanation or "").strip())
              and len(words(q.quote)) >= MIN_QUOTE_WORDS)
        best, best_c = 0.0, None
        if ok:
            for c in chunks:
                if c.document_id != q.document_id:
                    continue
                cov = quote_coverage(q.quote, c.text)
                if cov > best + 1e-9 or (abs(cov - best) <= 1e-9 and best_c is not None and q.page in c.pages
                                         and q.page not in best_c.pages):
                    best, best_c = cov, c
        if not ok or best_c is None or best < THRESHOLD - 1e-9:
            dropped += 1
            continue
        page = q.page if q.page in best_c.pages else min(best_c.pages or [1])
        seen_q.add(_qkey(q.question))
        qt, qc = quote_translation.finalize(q.quote, q.quote_translation,
                                            skip=q.document_id in (no_translate_docs or set()), memory=memory)
        if q.document_id in (no_translate_docs or set()):     # source already in the text language
            q.question, q.explanation = drop_echo_parens(q.question), drop_echo_parens(q.explanation or "")
            opts = [drop_echo_parens(o) for o in opts]
        q.question, q.explanation = drop_foreign_parens(q.question), drop_foreign_parens(q.explanation or "")
        opts = [drop_foreign_parens(o) for o in opts]
        out.append(S.QuizQuestion(question=q.question.strip(), options=opts, correct_index=q.correct_index,
                                  explanation=(q.explanation or "").strip() or None, document_id=q.document_id,
                                  page=page, quote=q.quote.strip(), quote_translation=qt, translation_checked=qc))
    return out[:MAX_QUESTIONS], dropped


def text_problems_of(q: S.QuizQuestion, lang: str | None, corpus: str | None, title: str | None) -> dict:
    """Mixed-script, cut-off and foreign-word findings of ONE question (the quality-gate checks, no LLM); the language
    verdict is judged on the whole quiz by the gate (a single question is too short for it)."""
    from . import quality
    if not (lang and quality.TEXT_CHECKS):
        return {}
    p = quality.text_problems("quiz", S.QuizContent(questions=[q]), lang, corpus, title)
    p.pop("language", None)
    return p


@dataclass
class QuizStats:
    calls: int = 0              # model calls that returned something usable or not (generate_json attempts are inside)
    batches: list[dict] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    raw: int = 0                # questions the model wrote
    dropped_shape: int = 0      # no verified quote / bad options / no explanation
    dropped_duplicate: int = 0
    dropped_text: int = 0       # mixed script, cut off, foreign words
    dropped_support: int = 0    # answer not supported by the quote / ambiguous
    explanations_dropped: int = 0
    support_reports: list[dict] = field(default_factory=list)
    translated: int = 0         # quotes translated afterwards (translate_missing) and passing the check
    translation_failed: int = 0

    def asdict(self) -> dict:
        return dict(self.__dict__)


def _merge_generated(gens: Sequence[Generated]) -> Generated:
    g0 = gens[0]
    return Generated(g0.obj, g0.model, g0.provider, any(g.fallback_used for g in gens), any(g.retried for g in gens),
                     sum(g.prompt_tokens for g in gens), sum(g.completion_tokens for g in gens),
                     max(g.request_tokens for g in gens), any(g.salvaged for g in gens))


TRANSLATE_BATCH = 6         # quotes per translation call (keeps the reply well under quote_translation.MAX_COMPLETION)


def translate_missing(router, model: str, questions: list[S.QuizQuestion], same_docs: set[str], lang: str,
                      memory: dict | None) -> tuple[list[S.QuizQuestion], int, int]:
    """The quiz model keeps quotes in the original language; quotes from documents in another language than `lang`
    that still have no translation get one here: the same translation call and code check as in the assistant
    (quote_translation.translate_quotes + finalize). Failed or rejected translations leave the original quote.
    Returns (questions, translated, failed)."""
    need = [i for i, q in enumerate(questions) if q.document_id not in same_docs and not q.quote_translation]
    out, ok, bad = list(questions), 0, 0
    for k in range(0, len(need), TRANSLATE_BATCH):
        part = need[k:k + TRANSLATE_BATCH]
        trs = quote_translation.translate_quotes(router, model, [questions[i].quote for i in part],
                                                 generation.lang_name(lang), memory)
        for i, tr in zip(part, trs):
            qt, chk = quote_translation.finalize(questions[i].quote, tr, skip=False, memory=memory)
            if qt:
                out[i] = questions[i].model_copy(update={"quote_translation": qt, "translation_checked": chk})
                ok += 1
            else:
                bad += 1
    return out, ok, bad


def generate_quiz(db: Session, router, game_id: int, selected: Sequence[str], lang: str, *, embed=None, rerank=None,
                  qdrant=None, model=None, max_wait_s=None, level: str | None = None) -> tuple[S.QuizContent, Generated, list[str]]:
    """Several small calls over DIFFERENT parts of the rules (split_groups), every question validated on its own
    (shape, verbatim quote, text checks, support of the answer by the quote), duplicates removed, a top-up call if too
    few valid questions are left. The statistics are in `Generated.info`."""
    from . import quality, support
    level = norm_level(level)
    cap = caps.model_cap(router, model, ROLE)
    chunks, scope = select_fragments(db, game_id, selected, embed=embed, rerank=rerank, qdrant=qdrant,
                                     budget=caps.content_context(cap, caps.content_completion(cap, GUARD_COMPLETION, BIG_COMPLETION)),
                                     cap=cap, queries=LEVEL_QUERIES[level])
    if not chunks:
        raise RuntimeError("no rule fragments found (the game is not indexed)")
    ranks = ordering.document_ranks(db, game_id)
    groups = split_groups(chunks, ranks)
    ask = ASK_PER_CALL if len(groups) > 1 else ASK_QUESTIONS
    game = db.get(m.Game, game_id)
    title = game.title if game else None
    corpus = "\n".join(db.scalars(select(m.Chunk.text).where(m.Chunk.document_id.in_(list(scope)), m.Chunk.method != "figdesc")))
    same = {d.id for d in db.scalars(select(m.Document).where(m.Document.id.in_({c.document_id for c in chunks})))
            if d.language == lang}
    memory = terms.load_memory(db, game_id, lang)
    state = {"cap": cap, "exclude": []}
    stats, gens, questions = QuizStats(), [], []
    sup_parts: list[S.ContentSupport] = []
    errors: list[Exception] = []

    def one_call(group: list[Any], n: int, avoid: Sequence[str]) -> None:
        def build(c):
            comp = caps.content_completion(c, GUARD_COMPLETION, BIG_COMPLETION)
            m_, u_ = build_messages(group, lang, n, ranks, cap=c, completion=comp, avoid=avoid, level=level)
            return m_, u_, comp

        stats.calls += 1
        try:
            g, used, _msgs, st = generate_capped(router, ROLE, model, build, LLMQuiz, OPERATION, max_wait_s)
        except Exception as e:  # noqa: BLE001 - one bad call must not lose the questions of the others
            errors.append(e)
            stats.failures.append(f"{type(e).__name__}: {str(e)[:200]}")
            return
        gens.append(g)
        raw = g.obj.questions
        stats.raw += len(raw)
        valid, dropped = verify_questions(raw, used, same, memory)
        stats.dropped_shape += dropped
        fresh: list[S.QuizQuestion] = []
        for q in valid:
            if _is_duplicate(q, questions + fresh):
                stats.dropped_duplicate += 1
            elif text_problems_of(q, lang, corpus, title):
                stats.dropped_text += 1
            else:
                fresh.append(q)
        n_text = len(fresh)
        if support.ENABLED and fresh:
            fresh, summary, rep = support.check_quiz(fresh, support_encoder())
            sup_parts.append(summary)
            stats.support_reports += rep
            stats.dropped_support += sum(1 for r in rep if r["verdict"] != "ok")
            stats.explanations_dropped += sum(1 for r in rep if r["explanation"] == "dropped")
        questions.extend(fresh)
        stats.batches.append(dict(model=g.model, asked=n, raw=len(raw), verified=len(valid), after_text=n_text,
                                  kept=len(fresh), salvaged=g.salvaged, retried=g.retried,
                                  completion_tokens=g.completion_tokens))

    tried: set[tuple] = set()       # an identical request would only return the same (cached) reply
    for gi, grp in enumerate(groups):
        tried.add((gi, ask, ()))
        one_call(grp, ask, [])
    top = 0
    while len(questions) < TOPUP_BELOW and top < MAX_TOPUPS and stats.calls < MAX_CALLS:
        n_ask = min(ASK_QUESTIONS, max(TOPUP_ASK, MAX_QUESTIONS - len(questions) + 2))   # one call stays within the 6000 cap
        avoid = tuple(q.question for q in questions)
        order = [(len(groups) - 1 - (top + k)) % len(groups) for k in range(len(groups))]   # last part first
        gi = next((i for i in order if (i, n_ask, avoid) not in tried), None)
        if gi is None:
            break
        top += 1
        tried.add((gi, n_ask, avoid))
        one_call(groups[gi], n_ask, avoid)
    questions = questions[:LEVEL_BANK[level]]
    if not questions:
        if errors and all(isinstance(e, ContentGenerationError) for e in errors):
            raise ContentGenerationError("; ".join(stats.failures)[:500])
        if errors:
            raise errors[0]
        raise ContentGenerationError("no quiz question with a verified quote")
    questions, stats.translated, stats.translation_failed = translate_missing(
        router, model or router.model_for(ROLE), questions, same, lang, memory)
    g = _merge_generated(gens)
    g.info = stats.asdict()
    return S.QuizContent(questions=questions, support=_sum_support(sup_parts), level=level), g, scope


def support_encoder():
    from ..ingest import indexer
    return indexer.get_encoder()


def _sum_support(parts: Sequence[S.ContentSupport]) -> S.ContentSupport | None:
    if not parts:
        return None
    n = sum(p.sentences for p in parts)
    bad, dr = sum(p.unsupported_before for p in parts), sum(p.dropped for p in parts)
    return S.ContentSupport(threshold=parts[0].threshold, sentences=n, unchecked=sum(p.unchecked for p in parts),
                            unsupported_before=bad, dropped=dr,
                            unsupported_share_before=round(bad / n, 4) if n else 0.0,
                            dropped_share=round(dr / n, 4) if n else 0.0)
