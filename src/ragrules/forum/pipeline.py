"""Forum experiment pipeline for ONE question: rewrite -> fetch BGG / SE fragments -> rerank -> contexts with
source markers -> answers for 4 configurations (pdf_only, bgg_only, se_only, both) -> citation check.

No network or model code lives here: clients, scorer and router are passed in (tests use fakes)."""
from __future__ import annotations

import time
from types import SimpleNamespace
from dataclasses import dataclass, field
from typing import Callable

from ragrules.chunking.structural import est_tokens
from ragrules.eval.citation_parse import parse_text_answer
from ragrules.forum.citesource import attribute
from ragrules.forum import bgg as bgg_mod
from ragrules.forum import se as se_mod
from ragrules.forum.common import ForumHTTPError, MissingConfig, name_in_text, parse_excluded_ids
from ragrules.forum.search import default_provider, required_env as search_env
from ragrules.generate import (LANG_NAME, MAX_REQUEST_TOKENS, REFUSAL_MARKER, format_context, generate_answer,
                               is_refusal)
from ragrules.llm.router import estimate_tokens

CONFIGS = ("pdf_only", "bgg_only", "se_only", "both")
PROMPT_VERSION = "forum-answer-v1"
EXCERPT_CHARS = 300

FORUM_SYSTEM = (
    "You answer questions about board game rules. Use ONLY the numbered excerpts provided by the user; do not "
    "use outside knowledge.\n"
    "Excerpts come from two kinds of sources: the official rulebook (plain excerpts) and player discussions "
    "(excerpts that begin with a marker [FORUM ...] or [STACK EXCHANGE ...]). Discussions are NOT official rules.\n"
    "Rules for the answer:\n"
    "1. Answer in {lang}.\n"
    "2. Support every claim with a citation in the format [doc, p.N], where doc and N are the document id and "
    "page shown in the header of the excerpt you used. Quote short phrases from the excerpt in their original "
    "language (do not translate the quoted phrase).\n"
    "3. If you rely on a discussion excerpt, say so explicitly in the answer (\"according to a BoardGameGeek forum "
    "post\" / \"according to a Stack Exchange answer\"), and add that it is an unofficial player opinion. If the "
    "rulebook and a discussion disagree, the rulebook wins.\n"
    "4. If the excerpts do not contain the answer, do not guess. Begin your reply with the exact marker "
    + REFUSAL_MARKER + " and then say briefly, in {lang}, that the provided material does not answer the question.\n"
    "5. If the excerpts answer only part of the question, answer that part and state what is missing.\n"
    "6. Be concise: a direct answer first, then the supporting citation(s)."
)

REWRITE_SYSTEM = (
    "You rewrite a board game rules question into one short English search query for forums. Keep the game "
    "mechanics terms (use the official English card/term names when you know them). Output ONLY the query, "
    "no quotes, at most 25 words."
)


class OwnThreadInContext(RuntimeError):
    """Safety net: the question's own source thread reached a forum context (must never happen)."""


@dataclass
class ForumCfg:
    max_forum_fragments: int = 3
    max_per_thread: int = 2
    context_budget_tokens: int = 2500
    bgg_max_threads: int = 4
    bgg_max_articles: int = 40
    se_pagesize: int = 8
    se_min_answer_score: int = 3
    se_answers_per_question: int = 2
    fragment_words: int = 150
    bgg_max_fetch: int = 8                       # threads fetched at most while looking for bgg_max_threads on-topic ones
    # minimum reranker logit of a forum fragment: the same value as the PDF trigger threshold (experiments/forum.yaml
    # trigger.threshold = -2.5): material scoring below it is "does not answer" by the same rule. Not tuned.
    min_fragment_score: float | None = -2.5


@dataclass
class Deps:
    router: object
    generator: str
    rewrite_model: str
    scorer: Callable[[str, list[str]], list[float]]
    search: object | None = None       # SearchClient-like: bgg_thread_ids(game, query_en, n)
    bgg: object | None = None          # BggClient-like: thread(id)
    se: object | None = None           # SEClient-like: search(q), answers(ids)
    max_completion: int = 1600
    clock: Callable[[], float] = time.monotonic


def preflight(env: dict, provider: str | None = None) -> None:
    """Raise MissingConfig listing ALL absent variable names for a real run (BGG token + search key)."""
    prov = (provider or default_provider(env)).strip().lower()
    need = ["BGG_API_TOKEN"] + search_env(prov)
    missing = [n for n in need if not (env.get(n) or "").strip()]
    if missing:
        raise MissingConfig(missing, "forum experiment (STACKEXCHANGE_KEY is optional)")


# ---- query rewrite ---------------------------------------------------------------------------------------
def rewrite_query(router, model: str, text: str, game: str, language: str) -> tuple[str, dict]:
    """English questions are used as they are (no LLM call). Others: service model through the router."""
    if language == "en":
        return text.strip(), {"prompt": 0, "completion": 0}
    msgs = [{"role": "system", "content": REWRITE_SYSTEM},
            {"role": "user", "content": f"Game: {game}\nQuestion ({LANG_NAME.get(language, language)}): {text}"}]
    r = router.complete(model, msgs, 120, "forum_rewrite", temperature=0, allow_fallback=False)
    out = " ".join((r.text or "").replace('"', " ").split())
    if not out:
        out = text.strip()
    return out, {"prompt": r.prompt_tokens, "completion": r.completion_tokens}


# ---- fragments -------------------------------------------------------------------------------------------
def thread_on_topic(thread: dict, game: str) -> bool:
    """Game name (normalized, whole words) in the thread subject or in the first post (subject + text)."""
    first = thread["articles"][0] if thread["articles"] else {}
    return name_in_text(game, f"{thread['subject']} {first.get('subject', '')} {first.get('text', '')}")


def bgg_fragments(search, bgg, game: str, query_en: str, excluded: set[str], cfg: ForumCfg) -> tuple[list[dict], dict]:
    info = {"thread_ids": [], "rejected_off_topic": [], "excluded_removed": [], "error": None}
    frags: list[dict] = []
    try:
        hits = search.bgg_thread_ids(game, query_en, 10)
        info["excluded_removed"] = [i for i in hits if i in excluded]      # own thread: dropped before topic filter/ranking
        ids = [i for i in hits if i not in excluded]
        for tid in ids[:cfg.bgg_max_fetch]:
            if len(info["thread_ids"]) >= cfg.bgg_max_threads:
                break
            th = bgg.thread(tid)
            if not thread_on_topic(th, game):
                info["rejected_off_topic"].append(tid)
                continue
            info["thread_ids"].append(tid)
            frags += bgg_mod.thread_fragments(th, cfg.bgg_max_articles, cfg.fragment_words)
    except (ForumHTTPError, ValueError) as e:
        info["error"] = str(e)[:200]
    return frags, info


def se_fragments(se, game: str, query_en: str, excluded: set[str], cfg: ForumCfg) -> tuple[list[dict], dict]:
    info = {"question_ids": [], "excluded_removed": [], "error": None}
    try:
        found = se.search_keywords(game, query_en, cfg.se_pagesize)
        info["excluded_removed"] = [q["question_id"] for q in found if q["question_id"] in excluded]
        qs = [q for q in found if q["question_id"] not in excluded]     # own question: dropped before answers/ranking
        info["question_ids"] = [q["question_id"] for q in qs]
        ans = se_mod.select_answers(se.answers(info["question_ids"]), cfg.se_min_answer_score,
                                    cfg.se_answers_per_question)
        frags = se_mod.answer_fragments(qs, ans, excluded, cfg.fragment_words)
    except (ForumHTTPError, ValueError) as e:
        info["error"] = str(e)[:200]
        frags = []
    return frags, info


def rank_fragments(frags: list[dict], query_en: str, scorer, top_k: int, max_per_thread: int = 2,
                   min_score: float | None = None) -> list[dict]:
    """Best fragments by reranker score (question vs fragment), at most max_per_thread from one thread."""
    if not frags:
        return []
    sc = scorer(query_en, [f["text"] for f in frags])
    order = sorted(range(len(frags)), key=lambda i: (-sc[i], i))
    out, per = [], {}
    for i in order:
        f = frags[i]
        if min_score is not None and sc[i] < min_score:
            break
        if per.get(f["thread_id"], 0) >= max_per_thread:
            continue
        per[f["thread_id"]] = per.get(f["thread_id"], 0) + 1
        out.append({**f, "rerank_score": float(sc[i])})
        if len(out) >= top_k:
            break
    return out


def marker(f: dict) -> str:
    who = f"by {f['author']}" if f.get("author") else "by unknown author"
    if f["source"] == "bgg":
        return f"[FORUM - BoardGameGeek thread {f['thread_id']}, post {who}; unofficial player discussion] "
    acc = "accepted answer" if f.get("accepted") else "answer"
    return (f"[STACK EXCHANGE - boardgames.stackexchange.com, {acc} {who}, score {f.get('score', 0)}; "
            f"{f.get('license', 'CC BY-SA 4.0')}; unofficial community answer] ")


def forum_ctx(f: dict) -> dict:
    return {"chunk_id": f["frag_id"], "document_id": f["ref"], "page": 1,
            "section_path": ["Forum (BGG)" if f["source"] == "bgg" else "Stack Exchange"],
            "text": marker(f) + f["text"], "source": f["source"],
            "meta": {k: f.get(k, "") for k in ("thread_id", "post_id", "author", "date", "title", "url")}}


def merge_contexts(pdf_ranked: list[dict], forum: list[dict], budget: int) -> list[dict]:
    """Rulebook excerpts keep their rank order, forum excerpts follow. The PDF part gets budget - forum tokens
    (whole chunks by rank, at least one), so the total stays at the pilot budget."""
    fctx = [forum_ctx(f) for f in forum]
    left = max(budget - sum(est_tokens(c["text"]) for c in fctx), 0)
    sel, total = [], 0
    for c in pdf_ranked:
        t = est_tokens(c["text"])
        if total + t > left and sel:
            break
        sel.append({k: c[k] for k in ("chunk_id", "document_id", "page", "section_path", "text")})
        total += t
    return sel + fctx


def pdf_only_contexts(pdf_ranked: list[dict], budget: int) -> list[dict]:
    return merge_contexts(pdf_ranked, [], budget)


# ---- prompt / answer -------------------------------------------------------------------------------------
def build_forum_prompt(question_text: str, contexts: list[dict], lang: str, max_completion: int,
                       max_request: int = MAX_REQUEST_TOKENS, system: str | None = None) -> tuple[list[dict], list[dict]]:
    """-> (messages, used contexts). Trims like the pilot (shorten last excerpt by 25%, then drop it)."""
    items = [dict(c) for c in contexts]
    while True:
        blocks = [format_context(i + 1, c) for i, c in enumerate(items)]
        body = "Excerpts:\n\n" + ("\n\n".join(blocks) if blocks else "(none)")
        msgs = [{"role": "system", "content": (system or FORUM_SYSTEM).format(lang=LANG_NAME.get(lang, "English"))},
                {"role": "user", "content": f"{body}\n\nQuestion: {question_text}"}]
        if estimate_tokens(msgs) + max_completion <= max_request or not items:
            return msgs, items
        last = items[-1]
        if len(last["text"]) > 300:
            last["text"] = last["text"][: int(len(last["text"]) * 0.75)].rstrip() + " ..."
        else:
            items.pop()


def analyse_citations(answer: str, contexts: list[dict], missing: bool = False) -> list[dict]:
    """Each quote in the answer: doc/page as the model wrote them (they are prompt numbers, NOT reliable), verified
    (>= 80% words in one context chunk) and the source kind/ref taken from the confirming chunk only."""
    out = []
    for c in parse_text_answer(answer).citations:
        a = attribute(c.quote, contexts, missing)
        out.append({"quote": c.quote[:EXCERPT_CHARS], "doc": c.doc, "page": c.page, **a, "source": a["source_kind"]})
    return out


def _frag_meta(f: dict) -> dict:
    return {"frag_id": f["frag_id"], "source": f["source"], "thread_id": f["thread_id"], "post_id": f["post_id"],
            "author": f.get("author", ""), "url": f["url"], "rerank_score": round(f.get("rerank_score", 0.0), 3),
            "excerpt": f["text"][:EXCERPT_CHARS]}


def generate_config(deps: Deps, q, contexts: list[dict], forum: list[dict], use_forum_prompt: bool) -> dict:
    from ragrules.generate import build_answer_prompt
    if use_forum_prompt:
        msgs, used = build_forum_prompt(q.text, contexts, q.language, deps.max_completion)
    else:                                       # pilot prompt, untouched (baseline)
        p = build_answer_prompt(q, contexts, q.language, deps.max_completion)
        msgs, used = p.messages, [c for c in contexts if c["chunk_id"] in set(p.used_chunk_ids)]

    prompt = SimpleNamespace(messages=msgs, max_completion_tokens=deps.max_completion)   # what generate_answer reads
    g = generate_answer(deps.router, deps.generator, prompt, None, operation="forum_answer")
    used_forum = {c["chunk_id"] for c in used}
    return {"answer": g.answer, "refusal": is_refusal(g.answer), "tokens": g.usage, "latency_s": round(g.latency_s, 3),
            "finish_reason": g.finish_reason, "model": g.model, "provider": g.provider,
            "context_tokens": sum(est_tokens(c["text"]) for c in used),
            "context_ids": [c["chunk_id"] for c in used],
            "forum_fragments": [_frag_meta(f) for f in forum if f["frag_id"] in used_forum],
            "citations": analyse_citations(g.answer, used)}


def run_question(deps: Deps, q, pdf: dict, cfg: ForumCfg, threshold: float, sources=("bgg", "se")) -> dict:
    """pdf: {"best_score": float|None, "ranked": [ctx dict + 'tokens'...]} from phase 1. Returns the state record."""
    t_all = deps.clock()
    rec: dict = {"question_id": q.id, "language": q.language, "game": q.game, "qtype": q.qtype,
                 "best_pdf_score": pdf.get("best_score"), "configs": {},
                 "excluded_thread_id": (getattr(q, "source_thread_id", None) or None), "own_thread_in_context": False}
    base_ctx = pdf_only_contexts(pdf["ranked"], cfg.context_budget_tokens)
    rec["configs"]["pdf_only"] = generate_config(deps, q, base_ctx, [], False)
    base = rec["configs"]["pdf_only"]
    best = pdf.get("best_score")
    rec["pdf_refused"] = base["refusal"]
    rec["triggered"] = bool(base["refusal"] or best is None or best < threshold)
    if not rec["triggered"]:
        for c in CONFIGS[1:]:
            rec["configs"][c] = {"same_as": "pdf_only", "reason": "not triggered"}
        rec["total_s"] = round(deps.clock() - t_all, 2)
        return rec
    t0 = deps.clock()
    excl = parse_excluded_ids(getattr(q, "source_thread_id", None), q.source_url)
    query_en, ru = rewrite_query(deps.router, deps.rewrite_model, q.text, q.game, q.language)
    rec["query_en"], rec["rewrite_tokens"] = query_en, ru
    frags: dict[str, list[dict]] = {"bgg": [], "se": []}
    rec["retrieval"] = {}
    if "bgg" in sources:
        raw, info = bgg_fragments(deps.search, deps.bgg, q.game, query_en, excl["bgg"], cfg)
        info["n_fragments"] = len(raw)
        rec["retrieval"]["bgg"] = info
        frags["bgg"] = rank_fragments(raw, query_en, deps.scorer, cfg.max_forum_fragments, cfg.max_per_thread,
                                      cfg.min_fragment_score)
    if "se" in sources:
        raw, info = se_fragments(deps.se, q.game, query_en, excl["se"], cfg)
        info["n_fragments"] = len(raw)
        rec["retrieval"]["se"] = info
        frags["se"] = rank_fragments(raw, query_en, deps.scorer, cfg.max_forum_fragments, cfg.max_per_thread,
                                     cfg.min_fragment_score)
    for src, fl in (("bgg", frags["bgg"]), ("se", frags["se"])):         # safety net after selection
        bad = [f["frag_id"] for f in fl if str(f["thread_id"]) in excl[src]]
        if bad:
            rec["own_thread_in_context"] = True
            raise OwnThreadInContext(f"{q.id}: own thread {sorted(excl[src])} found in {src} context: {bad}")
    both = sorted(frags["bgg"] + frags["se"], key=lambda f: -f["rerank_score"])[:cfg.max_forum_fragments]
    rec["retrieval_s"] = round(deps.clock() - t0, 2)
    plans = {"bgg_only": frags["bgg"], "se_only": frags["se"], "both": both}
    sigs = {tuple(c["chunk_id"] for c in base_ctx): "pdf_only"}
    for name, fr in plans.items():
        ctx = merge_contexts(pdf["ranked"], fr, cfg.context_budget_tokens)
        sig = tuple(c["chunk_id"] for c in ctx)
        if sig in sigs:                     # identical context -> identical answer, no extra LLM call
            rec["configs"][name] = {"same_as": sigs[sig], "reason": "identical context"}
            continue
        sigs[sig] = name
        rec["configs"][name] = generate_config(deps, q, ctx, fr, True)
    rec["total_s"] = round(deps.clock() - t_all, 2)
    return rec
