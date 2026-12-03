"""Replica of the PREVIOUS scheme (reports/tavily_exp.md) for comparison: basic search without raw content, query
'<game> <English rewrite>', 150-word fragments of the search snippets, reranker top-3 above -2.5, rulebook excerpts + web
excerpts in 2500 tokens, answer prompt of the earlier experiment (forum.tavily.WEB_SYSTEM)."""
from __future__ import annotations

from ragrules.forum import tavily as old_tv
from ragrules.forum.pipeline import ForumCfg, rank_fragments
from ragrules.webfb.pipeline import Deps, english_question
from ragrules.webfb import text as tx


class _Q:
    def __init__(self, q):
        self.text, self.language, self.id, self.game = q.text, q.language, q.id, q.game


def run_old(deps: Deps, q, pdf_ranked: list[dict], max_results: int = 6) -> dict:
    cfg = ForumCfg(max_forum_fragments=3, max_per_thread=2, context_budget_tokens=2500, fragment_words=150,
                   min_fragment_score=-2.5)
    q_en, ru = english_question(deps, q)
    results = deps.tav.search(f"{q.game} {q_en}", depth="basic", max_results=max_results, raw=False)
    for r in results:
        r["domain"] = tx.domain_of(r["url"])
    frags = old_tv.web_fragments(results, {}, cfg.fragment_words)
    ranked = rank_fragments(frags, q_en, deps.scorer, cfg.max_forum_fragments, cfg.max_per_thread, cfg.min_fragment_score)
    ctx = old_tv.merge_contexts(pdf_ranked, ranked, cfg.context_budget_tokens)
    d = type("D", (), {"router": deps.router, "generator": deps.generator, "max_completion": 1600})()
    out = old_tv.generate_web(d, _Q(q), ctx, ranked)
    return {"question_id": q.id, "cfg": "old", "q_en": q_en, "rewrite_tokens": ru, "queries": [f"{q.game} {q_en}"],
            "old": out, "domains": [r["domain"] for r in results], "n_web_fragments": len(ranked),
            "web_urls": [f["url"] for f in ranked]}
