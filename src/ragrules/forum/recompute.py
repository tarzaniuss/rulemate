"""Re-derive citation sources of a finished forum run from saved data only (state + pdf_contexts + cache/forum).
No LLM, no network: fragment texts are rebuilt from the on-disk HTTP cache with the same code that built them."""
from __future__ import annotations

import json
from pathlib import Path

from ragrules.forum import bgg as bgg_mod
from ragrules.forum import se as se_mod
from ragrules.forum.pipeline import analyse_citations, build_forum_prompt, forum_ctx


def fragment_index(cache_dir: Path, max_articles: int = 40, words: int = 150) -> dict[str, dict]:
    """frag_id -> fragment, from every cached BGG thread / SE search / SE answers response."""
    idx: dict[str, dict] = {}
    for p in sorted((cache_dir / "bgg_thread").glob("*.txt")) if (cache_dir / "bgg_thread").exists() else []:
        try:
            th = bgg_mod.parse_thread_xml(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        for f in bgg_mod.thread_fragments(th, max_articles, words):
            idx[f["frag_id"]] = f
    qs: list[dict] = []
    for p in sorted((cache_dir / "se_search").glob("*.txt")) if (cache_dir / "se_search").exists() else []:
        try:
            qs += se_mod.parse_questions(p.read_text(encoding="utf-8"))
        except (ValueError, KeyError):
            continue
    for p in sorted((cache_dir / "se_answers").glob("*.txt")) if (cache_dir / "se_answers").exists() else []:
        try:
            ans, _ = se_mod.parse_answers(p.read_text(encoding="utf-8"))
        except (ValueError, KeyError):
            continue
        for f in se_mod.answer_fragments(qs, ans, frozenset(), words):
            idx[f["frag_id"]] = f
    return idx


def rebuild_contexts(cfg_rec: dict, pdf_by_id: dict[str, dict], frag_idx: dict[str, dict], question, max_completion: int,
                     forum_prompt: bool) -> tuple[list[dict], bool]:
    """-> (used contexts in prompt order, missing) where missing = some used chunk could not be restored."""
    ctx, missing = [], False
    for cid in cfg_rec["context_ids"]:
        if cid in pdf_by_id:
            c = pdf_by_id[cid]
            ctx.append({k: c[k] for k in ("chunk_id", "document_id", "page", "section_path", "text")})
        elif cid in frag_idx:
            ctx.append(forum_ctx({**frag_idx[cid], "rerank_score": 0.0}))
        else:
            missing = True
    if forum_prompt and not missing:
        _, ctx = build_forum_prompt(question.text, ctx, question.language, max_completion)   # same trimming as the run
    return ctx, missing


def recompute_state(records: list[dict], pdf_by_id_per_q: dict[str, dict], frag_idx: dict, questions: dict,
                    max_completion: int) -> dict:
    """Rewrites c['citations'] in place for every generated config. Returns stats."""
    st = {"citations": 0, "changed": 0, "pdf_to_forum": 0, "unverified": 0, "no_data": [], "ctx_mismatch": [],
          "kinds": {"pdf": 0, "bgg": 0, "se": 0, "unverified": 0}}
    for rec in records:
        for name, c in rec["configs"].items():
            if "answer" not in c:
                continue
            q = questions[rec["question_id"]]
            ctx, missing = rebuild_contexts(c, pdf_by_id_per_q[rec["question_id"]], frag_idx, q, max_completion,
                                            name != "pdf_only")
            if name != "pdf_only" and not missing and [x["chunk_id"] for x in ctx] != c["context_ids"]:
                st["ctx_mismatch"].append((rec["question_id"], name))
            new = analyse_citations(c["answer"], ctx, missing)
            old = c["citations"]
            for o, n in zip(old, new):
                st["citations"] += 1
                st["kinds"][n["source_kind"]] += 1
                if o["quote"][:300] != n["quote"][:300]:
                    raise ValueError(f"citation order changed in {rec['question_id']}/{name}")
                if o.get("source") != n["source_kind"]:
                    st["changed"] += 1
                if o.get("source") == "pdf" and n["source_kind"] in ("bgg", "se"):
                    st["pdf_to_forum"] += 1
                if n["source_kind"] == "unverified":
                    st["unverified"] += 1
                    if n["source_ref"].endswith("(немає даних)"):
                        st["no_data"].append((rec["question_id"], name, n["quote"][:60]))
            if len(old) != len(new):
                raise ValueError(f"citation count changed in {rec['question_id']}/{name}")
            c["citations"] = new
    return st
