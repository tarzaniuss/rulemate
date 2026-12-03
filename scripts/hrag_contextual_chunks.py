"""PROTOTYPE (outside the product): contextual chunks for hierarchical RAG, stage 1.  Protocol: experiments/hierarchical_rag.yaml.

For every chunk of the BASE document of each game (DB: chunks.section_path + neighbours) the model writes ONCE a 1-2 sentence
context in the answer language (Ukrainian): where the chunk sits in the rules and what role it plays in play.  Several chunks
per call (<= BATCH_MAX): each with its section path, its own text (cut) and short snippets of the neighbouring chunks, plus
the list of section titles of the document (titles only, never the whole document).  Replies are cached by the router
(cache/) and the result is stored in runs/<date>_hrag/contexts/<doc_id>.json  {chunk_id: context}  (only validated ones).

Validation (no LLM, generic): language (qa/langcheck), length bounds, support = bge-m3 cosine(context, its own chunk text)
>= SUPPORT_THRESHOLD (qa/cite_align, reports/system/support_score_check.md).  Failed items get ONE repair call (batched).

Run:  python scripts/hrag_contextual_chunks.py [--games Munchkin Wingspan] [--dry-run] [--cap 40]
LLM: router mode=experiment, model gemini-3.1-flash-lite (content role), request incl. completion <= 6000 tokens."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app" / "backend"))

from rulesapp.understanding.contexts import (  # noqa: E402  (shared with the product job)
    BATCH_MAX, CHUNK_CHARS, LANG, MAX_CHARS, MAX_REQUEST, MAX_SENT, MAX_WORDS, MIN_WORDS, NEIGHBOUR_CHARS, PROMPT_VERSION,
    SUPPORT_THRESHOLD, SYSTEM, Item, build_messages, chunk_order_key, completion_for, make_batches, make_items, n_sentences,
    n_words, negative_baseline, outline, own_ranks, parse_reply, percentiles, snippet, support_score, title_of,
    validate_static)

OPERATION = "hrag_context"
MODEL = "gemini-3.1-flash-lite"
GAMES = {"Munchkin": 13, "Wingspan": 5}


# ------------------------------------------------------------------------------------------------ LLM wrapper
class CountingRouter:
    """Counts REAL (non-cached) calls against a hard cap and sums tokens; persists a log."""

    def __init__(self, router, log_path: Path | None, cap: int):
        self.r, self.log_path, self.cap = router, log_path, cap
        self.log = json.loads(log_path.read_text(encoding="utf-8")) if log_path and log_path.exists() else []

    @property
    def real_calls(self) -> int:
        return sum(1 for x in self.log if not x["cached"])

    def complete(self, model, messages, max_completion_tokens, operation, **kw):
        if self.real_calls >= self.cap:
            raise RuntimeError(f"LLM call cap {self.cap} reached")
        t0 = time.time()
        resp = self.r.complete(model, messages, max_completion_tokens, operation, **kw)
        self.log.append({"model": resp.model, "cached": bool(resp.cached), "prompt_tokens": resp.prompt_tokens,
                         "completion_tokens": resp.completion_tokens, "finish_reason": resp.finish_reason,
                         "latency_s": round(resp.latency_s if not resp.cached else time.time() - t0, 2)})
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            self.log_path.write_text(json.dumps(self.log, indent=1), encoding="utf-8")
        return resp


def est_tokens(msgs: list[dict]) -> int:
    from ragrules.llm.router import estimate_tokens
    return estimate_tokens(msgs)


def ask(router, batch: list[Item], outline_text: str, hints=None, attempts: int = 2) -> dict[int, str]:
    """One JSON generation for the batch by EXACTLY MODEL (no fallback). Returns {fragment number: context}."""
    from rulesapp.content.common import JSON_MODE, _extract_json
    msgs = build_messages(batch, outline_text, hints)
    comp = completion_for(len(batch))
    if est_tokens(msgs) + comp + 80 > MAX_REQUEST:
        raise ValueError("request exceeds 6000 tokens")
    for a in range(attempts):
        m = msgs if a == 0 else msgs + [{"role": "user", "content": "Reply again with ONLY the valid JSON object."}]
        r = router.complete(MODEL, m, comp, OPERATION, temperature=0, reasoning_effort="low", response_format=JSON_MODE,
                            use_cache=(a == 0), allow_fallback=False, use_model_params=False)
        try:
            got = parse_reply(_extract_json(r.text), len(batch))
        except Exception:  # noqa: BLE001
            got = {}
        if got:
            return got
    return {}


@dataclass
class DocResult:
    doc_id: str
    contexts: dict[str, str] = field(default_factory=dict)
    meta: dict[str, dict] = field(default_factory=dict)      # chunk_id -> {context, support, status, why, attempt}
    n_chunks: int = 0


def process_doc(router, doc_id: str, rows: list[dict], embed) -> DocResult:
    items = make_items(rows)
    outline_text = outline(items)
    by_id = {it.chunk_id: it for it in items}
    res = DocResult(doc_id, n_chunks=len(items))
    pending, hints = items, {}
    for attempt in (1, 2):                                  # 1 = first generation, 2 = ONE repair round for the failed
        failed = []
        for batch in make_batches(pending, outline_text, est_tokens, hints):
            try:
                got = ask(router, batch, outline_text, hints)
            except ValueError as e:
                got = {}
                print("  skipped batch:", e, flush=True)
            for n, it in enumerate(batch, 1):
                ctx = got.get(n)
                if not ctx:
                    res.meta[it.chunk_id] = {"status": "failed", "why": ["no_output"], "attempt": attempt}
                    failed.append(it)
                    hints[it.chunk_id] = "no context was returned for it"
                    continue
                why = validate_static(ctx)
                sc = support_score(embed, ctx, it.text)
                if sc < SUPPORT_THRESHOLD:
                    why.append(f"unsupported({sc:.2f})")
                res.meta[it.chunk_id] = {"context": ctx, "support": round(sc, 3), "attempt": attempt,
                                         "status": "ok" if not why else "failed", "why": why}
                if why:
                    failed.append(it)
                    hints[it.chunk_id] = ", ".join(why)
        pending = failed
        if not pending:
            break
    for cid, m in res.meta.items():
        if m["status"] == "ok":
            res.contexts[cid] = m["context"]
    return res


def rank_cell(rk: list[int] | None) -> str:
    if not rk:
        return "-"
    return f"{sum(x == 1 for x in rk)}/{len(rk)} / {sum(x <= 3 for x in rk)}/{len(rk)}"


def render_report(day: str, run_dir: str, results: dict[str, DocResult], texts: dict[str, dict[str, str]], paths: dict,
                  calls: dict, baselines: dict, n_examples: int = 10, ranks: dict | None = None) -> str:
    L = [f"# Contextual chunks (hierarchical RAG, stage 1)", "",
         f"Script `scripts/hrag_contextual_chunks.py`, protocol `experiments/hierarchical_rag.yaml`, run `{run_dir}` ({day}). "
         f"Model `{MODEL}` (router, mode=experiment, prompt `{PROMPT_VERSION}`). Batches of <= {BATCH_MAX} chunks, own text cut to "
         f"{CHUNK_CHARS} chars, neighbours {NEIGHBOUR_CHARS} chars, outline = section titles only.", "",
         f"Validation: language `qa/langcheck`, {MIN_WORDS}-{MAX_WORDS} words, <= {MAX_SENT} sentences, <= {MAX_CHARS} chars, "
         f"support = bge-m3 cosine(context, own chunk text) >= {SUPPORT_THRESHOLD} (`SUPPORT_THRESHOLD`, "
         "`reports/system/support_score_check.md`). One repair round for failed items.", "",
         "## Numbers", "", "| game | chunks | ok first try | ok after repair | failed | support p5 / p50 | unrelated-chunk baseline p50 / p95 / max | own chunk rank 1 / top-3 (diagnostic) |",
         "|---|---|---|---|---|---|---|---|"]
    for game, r in results.items():
        first = sum(1 for m in r.meta.values() if m["status"] == "ok" and m["attempt"] == 1)
        rep = sum(1 for m in r.meta.values() if m["status"] == "ok" and m["attempt"] == 2)
        bad = r.n_chunks - len(r.contexts)
        sc = [m["support"] for m in r.meta.values() if m.get("support") is not None and m["status"] == "ok"]
        pc = percentiles(sc)
        b = baselines.get(game, [])
        bp = percentiles(b)
        L.append(f"| {game} | {r.n_chunks} | {first} | {rep} | {bad} | {pc.get(5, '-')} / {pc.get(50, '-')} | "
                 f"{bp.get(50, '-')} / {bp.get(95, '-')} / {round(max(b), 3) if b else '-'} | "
                 f"{rank_cell((ranks or {}).get(game))} |")
    L += ["", "## LLM calls", "", f"- real calls: **{calls['real']}**, cached replies: {calls['cached']}, "
          f"prompt tokens {calls['prompt']}, completion tokens {calls['completion']} (real calls only)",
          f"- max prompt+completion of one request: {calls['max_request']} tokens (limit {MAX_REQUEST})", ""]
    L.append("## Failures")
    L.append("")
    any_f = False
    for game, r in results.items():
        for cid, m in r.meta.items():
            if m["status"] != "ok":
                any_f = True
                L.append(f"- {game} `{cid}`: {', '.join(m['why'])}" + (f" - \"{m.get('context', '')[:140]}\"" if m.get("context") else ""))
    if not any_f:
        L.append("- none")
    L += ["", "## Examples (first chunks that passed, every 2nd one in document order)", ""]
    for game, r in results.items():
        L += [f"### {game}", ""]
        ids = sorted(r.contexts, key=chunk_order_key)[::2][:n_examples]
        for cid in ids:
            m = r.meta[cid]
            txt = re.sub(r"\s+", " ", texts[game][cid])[:260]
            L += [f"- `{cid}` ({paths[game].get(cid) or 'no section title'}), support {m['support']}",
                  f"  - chunk: {txt}...", f"  - context: **{r.contexts[cid]}**"]
        L.append("")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------------------------------------ main
def load_rows(db, doc_id: str) -> list[dict]:
    from sqlalchemy import select
    from rulesapp import models as m
    return [{"id": c.id, "section_path": c.section_path, "pages": list(c.pages or []), "text": c.text}
            for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc_id))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", nargs="*", default=list(GAMES))
    ap.add_argument("--dry-run", action="store_true", help="only print the batches and request sizes (no LLM, no embeddings)")
    ap.add_argument("--cap", type=int, default=40, help="hard cap of REAL LLM calls")
    ap.add_argument("--run-dir")
    ap.add_argument("--max-batches", type=int)
    a = ap.parse_args()
    from sqlalchemy.orm import sessionmaker
    from rulesapp import models as m
    from rulesapp.db import get_engine
    day = dt.date.today().isoformat()
    run_dir = Path(a.run_dir) if a.run_dir else ROOT / "runs" / f"{day}_hrag"
    (run_dir / "contexts").mkdir(parents=True, exist_ok=True)
    results, texts, paths, baselines, ranks = {}, {}, {}, {}, {}
    router = None
    if not a.dry_run:
        from ragrules.llm.router import Router
        router = CountingRouter(Router(cache_dir=str(ROOT / "cache"), ledger_path=str(ROOT / "cache" / "ledger.jsonl"),
                                       mode="experiment"), run_dir / "llm_calls_contexts.json", a.cap)
        from rulesapp.ingest import indexer
        embed = indexer.get_encoder()
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as db:
        for title in a.games:
            game = db.get(m.Game, GAMES[title])
            doc_id = game.base_document_id
            rows = load_rows(db, doc_id)
            texts[title] = {r["id"]: r["text"] for r in rows}
            paths[title] = {r["id"]: r["section_path"] for r in rows}
            if a.dry_run:
                items = make_items(rows)
                ol = outline(items)
                for b in make_batches(items, ol, est_tokens):
                    print(title, [x.chunk_id.split(":")[-1] for x in b],
                          est_tokens(build_messages(b, ol)) + completion_for(len(b)), "tokens", flush=True)
                continue
            print(f"{title}: {len(rows)} chunks of {doc_id}", flush=True)
            if a.max_batches:
                rows = rows[:a.max_batches * BATCH_MAX]
            res = process_doc(router, doc_id, rows, embed)
            results[title] = res
            (run_dir / "contexts" / f"{doc_id}.json").write_text(
                json.dumps(res.contexts, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
            (run_dir / "contexts" / f"{doc_id}.meta.json").write_text(
                json.dumps(res.meta, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
            baselines[title] = negative_baseline(embed, res.contexts, texts[title])
            ranks[title] = own_ranks(embed, res.contexts, texts[title])
            print(f"  ok {len(res.contexts)}/{res.n_chunks}", flush=True)
    if a.dry_run:
        return
    log = router.log
    real = [x for x in log if not x["cached"]]
    calls = {"real": len(real), "cached": len(log) - len(real), "prompt": sum(x["prompt_tokens"] for x in real),
             "completion": sum(x["completion_tokens"] for x in real),
             "max_request": max((x["prompt_tokens"] + x["completion_tokens"] for x in log), default=0)}
    rep = render_report(day, (str(run_dir.relative_to(ROOT)) if run_dir.is_relative_to(ROOT) else str(run_dir)).replace("\\", "/"), results, texts, paths, calls, baselines, ranks=ranks)
    (ROOT / "reports" / "system" / "hrag_stage1_contexts.md").write_text(rep, encoding="utf-8")
    print(json.dumps(calls))


if __name__ == "__main__":
    main()
