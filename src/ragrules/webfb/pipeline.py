"""Web fallback pipeline for ONE question (research). Everything configurable through `cfg` (experiments/web_fallback.yaml).

question -> English query (+ optional LLM query expansion) -> Tavily search(es) -> drop blocked / off-game pages ->
full text of community pages through official APIs (BGG, Stack Exchange) -> clean -> windows -> reranker -> top-k windows
-> JSON answer (status + verified quotes) -> user text with 'unofficial source' label and links built in code.

Network and model objects are injected (Deps), tests use fakes."""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Callable

from ragrules.chunking.structural import est_tokens
from ragrules.forum.common import question_keywords
from ragrules.generate import LANG_NAME
from ragrules.webfb import answer as ans
from ragrules.webfb import enrich as enr
from ragrules.webfb import text as tx
from ragrules.webfb.client import TavilyStop

DEFAULT_CFG = {
    "mode": "web_only",                   # web_only | web_pdf (PDF excerpts as reference) | old (replica of the previous scheme)
    "queries": ["{game} {q}"],           # templates; {q}=English question, {kw}=keywords
    "expand_llm": 0,                      # number of LLM-made extra queries (0 = none)
    "depth": "basic", "raw": False, "max_results": 6, "chunks_per_source": 3, "topic": "general",
    "exclude_blocked": True, "include_domains": None,
    "game_filter": True, "api_enrich": True, "api_enrich_limit": 4,
    "window_words": 220, "overlap_words": 40, "k_windows": 4, "per_page": 2, "min_score": -2.5,
    "boost": {"publisher": 0.0, "community": 0.0, "other": 0.0},
    "context_tokens": 2200, "max_completion": 1200, "pdf_k": 0,
    "retry_weak": False,                  # second attempt (LLM-expanded queries) when the first has no good evidence/answer
}

REWRITE_SYSTEM = (
    "You turn a board game rules question into web search queries. Output ONLY a JSON object "
    "{\"queries\": [..]} with {n} short English queries (at most 12 words each). The first is a natural-language "
    "restatement; the others are keyword queries that would hit an official FAQ, errata, rules clarification or a forum "
    "answer. Always include the game name and the official English names of cards, roles, expansions and terms."
)


@dataclass
class Deps:
    router: object
    generator: str
    rewrite_model: str
    scorer: Callable[[str, list[str]], list[float]]
    tav: object
    bgg: object | None = None
    se: object | None = None
    max_completion: int = 1200
    clock: Callable[[], float] = time.monotonic
    pdf_scorer: Callable | None = None
    allow_fallback: bool = False          # research: no model fallback; the application sets True (system router chain)


def canon_url(u: str) -> str:
    u = re.sub(r"[?&](xstg|utm_[a-z]+|fbclid)=[^&]*", "", u or "")
    return u.rstrip("?&/")


def english_question(deps: Deps, q) -> tuple[str, dict]:
    if q.language == "en":
        return q.text.strip(), {"prompt": 0, "completion": 0}
    if deps.allow_fallback:
        from ragrules.forum.pipeline import REWRITE_SYSTEM as RW
        msgs = [{"role": "system", "content": RW},
                {"role": "user", "content": f"Game: {q.game}\nQuestion ({LANG_NAME.get(q.language, q.language)}): {q.text}"}]
        r = deps.router.complete(deps.rewrite_model, msgs, 120, "webfb_rewrite", temperature=0, allow_fallback=True)
        out = " ".join((r.text or "").replace('"', " ").split()) or q.text.strip()
        return out, {"prompt": r.prompt_tokens, "completion": r.completion_tokens}
    from ragrules.forum.pipeline import rewrite_query
    return rewrite_query(deps.router, deps.rewrite_model, q.text, q.game, q.language)


def expand_queries(deps: Deps, q, q_en: str, n: int) -> tuple[list[str], dict]:
    msgs = [{"role": "system", "content": REWRITE_SYSTEM.replace("{n}", str(n))},
            {"role": "user", "content": f"Game: {q.game}\nQuestion ({LANG_NAME.get(q.language, q.language)}): {q.text}"}]
    r = deps.router.complete(deps.rewrite_model, msgs, 300, "webfb_expand", temperature=0,
                             allow_fallback=deps.allow_fallback)
    d = ans.parse_json(r.text or "") or {}
    qs = [" ".join(str(x).split())[:200] for x in (d.get("queries") or []) if str(x).strip()][:n]
    return qs, {"prompt": r.prompt_tokens, "completion": r.completion_tokens}


def build_queries(cfg: dict, game: str, q_en: str, extra: list[str]) -> list[str]:
    kw = " ".join(question_keywords(q_en, game, 6))
    out = []
    for t in cfg["queries"]:
        s = " ".join(t.format(game=game, q=q_en, kw=kw).split())
        if s not in out:
            out.append(s)
    for e in extra:
        s = e if tx.mentions_game(game, e) else f"{game} {e}"
        if s not in out:
            out.append(s)
    return out


def search_all(deps: Deps, cfg: dict, queries: list[str]) -> list[dict]:
    seen: dict[str, dict] = {}
    excl = list(tx.BLOCKED) if cfg["exclude_blocked"] else None
    for qu in queries:
        res = deps.tav.search(qu, depth=cfg["depth"], max_results=cfg["max_results"], raw=cfg["raw"],
                              include_domains=cfg["include_domains"], exclude_domains=excl, topic=cfg["topic"],
                              chunks_per_source=cfg["chunks_per_source"])
        for r in res:
            u = canon_url(r["url"])
            if u in seen:
                if len(r.get("raw", "")) > len(seen[u].get("raw", "")):
                    seen[u]["raw"] = r["raw"]
                if r.get("content") and r["content"] not in seen[u]["content"]:
                    seen[u]["content"] += " [...] " + r["content"]
                continue
            seen[u] = {**r, "url": r["url"], "query": qu, "domain": tx.domain_of(r["url"]), "kind": tx.kind_of(r["url"])}
    return list(seen.values())


def page_windows(r: dict, cfg: dict) -> list[dict]:
    raw = tx.clean_page(r.get("raw", ""))
    snippet = tx.clean_page(r.get("content", ""))
    body = raw if len(raw.split()) >= 40 else snippet
    wins = tx.make_windows(body, r.get("title", ""), cfg["window_words"], cfg["overlap_words"])
    if body is raw and snippet and not wins:
        wins = tx.make_windows(snippet, r.get("title", ""), cfg["window_words"], cfg["overlap_words"])
    for i, w in enumerate(wins):
        w.update(url=r["url"], domain=r["domain"], kind=r["kind"], title=r.get("title", ""), page_key=canon_url(r["url"]),
                 wid=f"{r['domain']}#{i}", date=r.get("date", ""))
    return wins


def header_of(w: dict) -> str:
    return f"{tx_kind(w['kind'])} | {w['domain']} | {w.get('title', '')[:80]} | {w['url'][:140]}"


def tx_kind(k: str) -> str:
    return {"publisher": "publisher site", "community": "community", "other": "other site"}.get(k, k)


def select_windows(deps: Deps, cfg: dict, game: str, q_en: str, pages: list[dict]) -> tuple[list[dict], dict]:
    wins, n_inj = [], 0
    for r in pages:
        for w in page_windows(r, cfg):
            if ans.looks_injected(w["text"]):
                n_inj += 1
                continue
            wins.append(w)
    info = {"n_windows": len(wins), "injection_dropped": n_inj}
    if not wins:
        return [], info
    qtext = f"{game}: {q_en}"
    sc = deps.scorer(qtext, [w["text"] for w in wins])
    for w, s in zip(wins, sc):
        w["raw_score"] = float(s)
        w["score"] = float(s) + cfg["boost"].get(w["kind"], 0.0)
    order = sorted(range(len(wins)), key=lambda i: (-wins[i]["score"], i))
    out, per, used_tokens = [], {}, 0
    for i in order:
        w = wins[i]
        if w["raw_score"] < cfg["min_score"]:
            break
        if per.get(w["page_key"], 0) >= cfg["per_page"]:
            continue
        t = est_tokens(w["text"]) + 40
        if used_tokens + t > cfg["context_tokens"] and out:
            continue
        per[w["page_key"]] = per.get(w["page_key"], 0) + 1
        used_tokens += t
        out.append({**w, "header": header_of(w)})
        if len(out) >= cfg["k_windows"]:
            break
    info["best_score"] = float(max(w["raw_score"] for w in wins))
    return out, info


def prepare_pages(deps: Deps, cfg: dict, game: str, results: list[dict]) -> tuple[list[dict], dict]:
    info = {"n_results": len(results), "dropped_off_game": [], "enriched": []}
    pages = results
    if cfg.get("drop_digital", True):
        info["dropped_digital"] = [r["domain"] for r in pages if r["kind"] in ("digital", "blocked")]
        pages = [r for r in pages if r["kind"] not in ("digital", "blocked")]
    if cfg["game_filter"]:
        keep = []
        for r in pages:
            # game name in title / url / snippet / first words of the page text
            if tx.mentions_game(game, r.get("title", ""), r["url"].replace("-", " ").replace("_", " ").replace("/", " "),
                                r.get("content", ""), " ".join((r.get("raw") or "").split()[:400])):
                keep.append(r)
            else:
                info["dropped_off_game"].append(r["domain"])
        pages = keep
    if cfg["api_enrich"]:
        pages = enr.enrich(pages, deps.bgg, deps.se, cfg["api_enrich_limit"])
        info["enriched"] = [(r["domain"], r["enriched"]) for r in pages if r.get("enriched")]
    return pages, info


def answer_once(deps: Deps, cfg: dict, q, web_ctx: list[dict], pdf_ctx: list[dict]) -> dict:
    msgs, web, pdf = ans.build_messages(q.game, q.text, q.language, web_ctx, pdf_ctx, cfg["max_completion"])
    r = deps.router.complete(deps.generator, msgs, cfg["max_completion"], "webfb_answer", temperature=0,
                             allow_fallback=deps.allow_fallback,
                             response_format={"type": "json_object"} if cfg.get("json_mode") else None)
    rec = ans.interpret(r.text or "", web, pdf, q.language)
    rec.update(tokens={"prompt": r.prompt_tokens, "completion": r.completion_tokens, "reasoning": r.reasoning_tokens},
               finish_reason=r.finish_reason, latency_s=round(r.latency_s, 2),
               model=getattr(r, "model", ""), provider=getattr(r, "provider", ""),
               fallback_used=bool(getattr(r, "fallback_from", None)),
               context_ids=[w["wid"] for w in web], context=[{"n": i + 1, "domain": w["domain"], "kind": w["kind"],
                                                              "url": w["url"], "score": round(w["raw_score"], 2),
                                                              "text": w["text"]} for i, w in enumerate(web)])
    return rec


def weak(rec: dict | None) -> bool:
    return rec is None or rec["status"] in ("no_answer", "parse_error") or rec["verified"] == 0


def run_question(deps: Deps, cfg0: dict, q, pdf_ref: tuple[list[dict], float | None] | None = None) -> dict:
    cfg = {**DEFAULT_CFG, **cfg0}
    t0 = deps.clock()
    q_en, ru = english_question(deps, q)
    rec: dict = {"question_id": q.id, "cfg": cfg0.get("name", ""), "q_en": q_en, "rewrite_tokens": ru,
                 "expand_tokens": {"prompt": 0, "completion": 0}}
    extra: list[str] = []
    if cfg["expand_llm"]:
        extra, eu = expand_queries(deps, q, q_en, cfg["expand_llm"])
        rec["expand_tokens"] = eu
    queries = build_queries(cfg, q.game, q_en, extra)
    rec["queries"] = queries
    pdf_ctx = []
    if cfg["pdf_k"] and pdf_ref:
        pdf_ctx = pdf_ref[0][:cfg["pdf_k"]]
    attempt = 0
    best = None
    while True:
        try:
            results = search_all(deps, cfg, queries)
        except Exception:  # noqa: BLE001
            if attempt > 0 and best is not None:     # retry failed / could not be paid: keep the first attempt
                rec["retry_stopped"] = True
                break
            raise
        pages, pinfo = prepare_pages(deps, cfg, q.game, results)
        sel, sinfo = select_windows(deps, cfg, q.game, q_en, pages)
        cur = {"attempt": attempt, "queries": queries, "domains": [r["domain"] for r in results], **pinfo, **sinfo,
               "n_selected": len(sel), "selected": [(w["domain"], round(w["raw_score"], 2)) for w in sel]}
        if sel:
            try:
                cur["answer"] = answer_once(deps, cfg, q, sel, pdf_ctx)
            except Exception:  # noqa: BLE001
                if attempt > 0 and best is not None:
                    rec["retry_stopped"] = True
                    break
                raise
        else:
            cur["answer"] = {"status": "no_answer", "answer": "", "sources": [], "verified": 0, "claimed": 0,
                             "final_text": "", "gate": "no window above min_score", "tokens": {"prompt": 0, "completion": 0}}
        for k in ("prompt", "completion"):
            rec.setdefault("answer_tokens_pc", {"prompt": 0, "completion": 0})[k] += (cur["answer"].get("tokens") or {}).get(k, 0)
        rec["answer_tokens"] = rec.get("answer_tokens", 0) + sum((cur["answer"].get("tokens") or {}).get(k, 0)
                                                                 for k in ("prompt", "completion"))
        if best is None or not weak(cur["answer"]) and weak(best["answer"]):
            best = cur
        elif not weak(cur["answer"]) and not weak(best["answer"]) and cur["answer"]["verified"] > best["answer"]["verified"]:
            best = cur
        rec.setdefault("attempts", []).append({k: v for k, v in cur.items() if k != "answer"} | {
            "status": cur["answer"]["status"], "verified": cur["answer"]["verified"]})
        if cfg["retry_weak"] and attempt == 0 and weak(cur["answer"]):
            attempt = 1
            try:
                extra2, eu = expand_queries(deps, q, q_en, max(2, cfg["expand_llm"] or 2))
            except Exception:  # noqa: BLE001
                rec["retry_stopped"] = True
                break
            rec["expand_tokens"] = {k: rec["expand_tokens"][k] + eu[k] for k in eu}
            queries = [x for x in build_queries({**cfg, "queries": []}, q.game, q_en, extra2) if x not in queries] or queries
            continue
        break
    rec["result"] = best
    rec["total_s"] = round(deps.clock() - t0, 2)
    return rec


def tokens_of(rec: dict) -> int:
    """All LLM tokens of the question: answers (all attempts) + rewrite + query expansion."""
    return rec.get("answer_tokens", 0) + sum(rec["rewrite_tokens"].values()) + sum(rec["expand_tokens"].values())
