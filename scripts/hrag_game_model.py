"""Hierarchical RAG, stage 2 (experiment script, outside the product): per-game GAME MODEL = an understanding layer.

  MAP     chunks of the base document -> sections (DB section_path; fallback: page windows) -> batches under the 6000-token
          cap -> plain-Ukrainian section summaries, every sentence tagged with the chunk ids it comes from.
  VERIFY  (no LLM first) each sentence: support by its source chunks (bge-m3, threshold of qa/cite_align), language
          (qa/langcheck), foreign words (qa/foreign), mixed script.  ONE repair rewrite from the sources, else drop.
  REDUCE  from the VERIFIED section summaries only (never raw text): essence, turn_flow, setup_overview, end_and_scoring,
          common_pitfalls, key_concepts.  The model cites summary-sentence ids; they are resolved to chunk ids here.
  VERIFY  the same checks on every statement of the game model.
  STORE   runs/<date>_hrag/game_models/<game>.json (+ section summaries, retrieval units, <game>.units.jsonl).

  python scripts/hrag_game_model.py --games 13 5            # real LLM (experiment mode, cached, <= call cap)
  python scripts/hrag_game_model.py --games 13 --dry-run    # sections + batches only, no LLM
No word lists, no per-game rules: every parameter is in CFG below and is written to config.yaml.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app" / "backend"))

from rulesapp.understanding.gamemodel import (  # noqa: E402  (shared with the product job)
    CFG_DEFAULT, PROMPT_VERSION, SENT_RE, assemble_model, attach_missing_sources, build, build_model_units, build_sections,
    check_sentence, chunk_order, est, make_batches, make_repair_fn, parse_map_reply, render_map_user, render_reduce_user,
    resolve_from, retrieval_units, run_map, section_keys, sentences_of, support_score, verify_units)

CFG = {**CFG_DEFAULT,
       "map_model": "gemini-3.1-flash-lite",
       "reduce_model": "gemini-3.1-flash-lite",
       "repair_model": "gemini-3.5-flash-lite",
       "call_cap": 60}      # request_cap 6000 = the experiment limit
OPERATION = "hrag_game_model"

# ------------------------------------------------------------------------------------------------ LLM plumbing
class CountingRouter:
    """Wraps a Router: real-call cap, per-call log (tokens, latency, finish_reason)."""

    def __init__(self, router, log_path: Path | None, cap: int):
        self.r, self.log_path, self.cap, self.stage = router, log_path, cap, "-"
        self.log: list[dict] = []

    def complete(self, model, messages, max_completion_tokens, operation, **kw):
        if sum(1 for x in self.log if not x["cached"]) >= self.cap:
            raise RuntimeError(f"LLM call cap {self.cap} reached")
        n = est(messages)
        if n + max_completion_tokens + 80 > CFG["request_cap"]:
            raise ValueError(f"request {n}+{max_completion_tokens} exceeds {CFG['request_cap']} tokens")
        t0 = time.time()
        resp = self.r.complete(model, messages, max_completion_tokens, operation, **kw)
        self.log.append({"stage": self.stage, "model": resp.model, "cached": bool(resp.cached),
                         "prompt_tokens": resp.prompt_tokens, "completion_tokens": resp.completion_tokens,
                         "latency_s": round(resp.latency_s if not resp.cached else time.time() - t0, 2),
                         "finish_reason": resp.finish_reason})
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            self.log_path.write_text(json.dumps(self.log, indent=1), encoding="utf-8")
        return resp


def call_json(router, model: str, system: str, user: str, completion: int, stage: str) -> dict:
    """One JSON generation by EXACTLY `model`; <= 2 attempts (the second without cache, asks for valid JSON only)."""
    from rulesapp.content.common import JSON_MODE, _extract_json
    router.stage = stage
    base = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    err = ""
    for attempt in (0, 1):
        msgs = base if attempt == 0 else base + [{"role": "user", "content": "Reply again with ONLY the valid JSON object."}]
        r = router.complete(model, msgs, completion, OPERATION + "_" + stage, temperature=0, reasoning_effort="low",
                            response_format=JSON_MODE, use_cache=(attempt == 0), allow_fallback=False)
        try:
            obj = _extract_json(r.text)
            if isinstance(obj, dict):
                return obj
            err = "not an object"
        except Exception as e:  # noqa: BLE001
            err = str(e)[:150]
    raise RuntimeError(f"{stage}: invalid JSON twice ({err})")


# ------------------------------------------------------------------------------------------------ per game
def slug(title: str, gid: int) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return s or f"game-{gid}"


def process_game(db, router, game, cfg, embed, out_dir: Path, dry: bool, log) -> dict:
    from sqlalchemy import select
    from rulesapp import models as m
    from rulesapp.qa import cite_align as ca
    thr = cfg["support_threshold"] if cfg["support_threshold"] is not None else ca.SUPPORT_THRESHOLD
    base = game.base_document_id
    rows = list(db.scalars(select(m.Chunk).where(m.Chunk.document_id == base, m.Chunk.method == "structural")))
    chunks = {c.id: c for c in rows}
    lang_src = db.get(m.Document, base).language or "?"
    key = slug(game.title, game.id) if game.title.isascii() else {13: "munchkin"}.get(game.id, f"game-{game.id}")
    sections = build_sections(rows, cfg)
    batches = make_batches(sections, cfg["batch_chunk_tokens"])
    log(f"{key}: {len(rows)} chunks, {sum(c.tokens for c in rows)} tokens, {len(sections)} sections, {len(batches)} map batches")
    res = {"game": game.title, "key": key, "game_id": game.id, "base_document": base, "source_language": lang_src,
           "n_chunks": len(rows), "n_sections": len(sections), "n_batches": len(batches), "threshold": thr}
    if dry:
        res["sections"] = sections
        return res
    def call(stage, system, user, completion):
        model = {"map": cfg["map_model"], "repair": cfg["repair_model"]}.get(stage, cfg["reduce_model"])
        return call_json(router, model, system, user, completion, stage)

    built = build(call, rows, game.title, key, cfg, embed, log)
    ru, gm = built["retrieval_units"], built["game_model"]
    out = {"game": game.title, "game_id": game.id, "base_document": base, "source_language": lang_src,
           "prompt_version": PROMPT_VERSION, **{k: built[k] for k in (
               "game_model", "section_summaries", "retrieval_units", "verification", "reduce_inputs")},
           "sections_plan": built["sections_plan"]}
    (out_dir / f"{key}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    with (out_dir / f"{key}.units.jsonl").open("w", encoding="utf-8") as f:
        for u in ru:
            f.write(json.dumps(u, ensure_ascii=False) + "\n")
    res.update(out=out)
    return res


def ledger_stats(since_iso: str) -> dict:
    """Accounting from the router ledger (every HTTP attempt of operation hrag_game_model_*): survives re-runs that hit
    the response cache.  Real call = HTTP 200 and not from cache."""
    p = ROOT / "cache" / "ledger.jsonl"
    st = Counter()
    real = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("ts", "") < since_iso or not str(r.get("operation", "")).startswith(OPERATION):
                continue
            if r.get("from_cache"):
                st["cache_hits"] += 1
            elif r.get("http_status") == 200:
                real.append(r)
            else:
                st[f"http_{r.get('http_status')}"] += 1
    return {"since": since_iso, "real_calls": len(real), "attempts_not_200": {k: v for k, v in st.items() if k.startswith("http_")},
            "cache_hits": st["cache_hits"], "prompt_tokens": sum(r.get("prompt_tokens", 0) for r in real),
            "completion_tokens": sum(r.get("completion_tokens", 0) for r in real),
            "latency_total_s": round(sum(r.get("latency_s", 0) for r in real), 1),
            "latency_mean_s": round(sum(r.get("latency_s", 0) for r in real) / max(1, len(real)), 1),
            "latency_max_s": round(max([r.get("latency_s", 0) for r in real] or [0]), 1),
            "by_operation": dict(Counter(r["operation"].replace(OPERATION + "_", "") for r in real)),
            "finish_reasons": dict(Counter(r.get("finish_reason") for r in real))}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--report-only', action='store_true')
    ap.add_argument("--since", default=dt.date.today().isoformat(), help="ledger accounting start (UTC date/time)")
    ap.add_argument("--games", nargs="*", type=int, default=[13, 5])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--run-dir")
    a = ap.parse_args()
    from sqlalchemy.orm import sessionmaker
    from rulesapp import models as m
    from rulesapp.db import get_engine
    from ragrules import runmeta
    day = dt.date.today().isoformat()
    run_dir = Path(a.run_dir) if a.run_dir else ROOT / "runs" / f"{day}_hrag"
    out_dir = run_dir / "game_models"
    out_dir.mkdir(parents=True, exist_ok=True)
    if a.report_only:
        write_report(out_dir, ROOT / 'reports' / 'system' / 'hrag_stage2_game_model.md')
        return 0
    started = dt.datetime.now(dt.timezone.utc).isoformat()
    log = lambda s: print(s, flush=True)  # noqa: E731
    router = embed = None
    if not a.dry_run:
        from ragrules.llm.router import Router
        from rulesapp.ingest import indexer
        router = CountingRouter(Router(cache_dir=str(ROOT / "cache"), ledger_path=str(ROOT / "cache" / "ledger.jsonl"),
                                       mode="experiment"), out_dir / "llm_calls.json", CFG["call_cap"])
        enc = indexer.get_encoder()
        embed = enc
    results = []
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as db:
        for gid in a.games:
            game = db.get(m.Game, gid)
            if game is None:
                log(f"game {gid} not found")
                continue
            results.append(process_game(db, router, game, CFG, embed, out_dir, a.dry_run, log))
    if a.dry_run:
        for r in results:
            log(json.dumps({k: v for k, v in r.items() if k != "sections"}, ensure_ascii=False))
            for s in r["sections"]:
                log(f"   {s['tokens']:5d} tok pp.{s['pages'][:1]}-{s['pages'][-1:]} {s['title'][:70]}")
        return 0
    runmeta.write_config(out_dir, {"script": "scripts/hrag_game_model.py", "cfg": CFG, "games": a.games,
                                   "prompt_version": PROMPT_VERSION})
    summary = {"ledger": ledger_stats(a.since), "this_process_calls": router.log}
    (out_dir / "run_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    write_report(out_dir, ROOT / "reports" / "system" / "hrag_stage2_game_model.md")
    return 0


def _unit_lines(items: list[dict]) -> list[str]:
    return [f"- {x['text']}  `[{', '.join(c.split(':')[-1] for c in x['source_chunk_ids'])}]`" for x in items]


def write_report(out_dir: Path, report: Path) -> None:
    """reports/system/hrag_stage2_game_model.md from the stored game_models/*.json + run_summary.json (no LLM)."""
    summ = json.loads((out_dir / "run_summary.json").read_text(encoding="utf-8")) if (out_dir / "run_summary.json").exists() else {}
    lg = summ.get("ledger", {})
    L = ["# HRAG stage 2: game model (understanding layer)", "",
         f"Run dir: `{out_dir.relative_to(ROOT).as_posix()}`; script `scripts/hrag_game_model.py` (prompt {PROMPT_VERSION}). "
         "Chunk ids in brackets are the numeric suffix of `<doc>:structural:<n>`. Models: map and reduce "
         f"{CFG['map_model']}, repair {CFG['repair_model']}; experiment mode, request incl. completion <= {CFG['request_cap']}.", "",
         "## LLM usage (router ledger, operation hrag_game_model_*, all attempts since " + str(lg.get("since")) + ")", "",
         f"- real calls (HTTP 200, not cached): {lg.get('real_calls')}; by stage {lg.get('by_operation')}; finish_reason {lg.get('finish_reasons')}",
         f"- attempts that failed: {lg.get('attempts_not_200')} (503 = server overloaded, retried by the router); cache hits: {lg.get('cache_hits')}",
         f"- tokens: prompt {lg.get('prompt_tokens')}, completion {lg.get('completion_tokens')}",
         f"- latency per real call: mean {lg.get('latency_mean_s')} s, max {lg.get('latency_max_s')} s, total {lg.get('latency_total_s')} s", ""]
    for f in sorted(out_dir.glob("*.json")):
        if f.name in ("run_summary.json", "llm_calls.json"):
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        gm, v = d["game_model"], d["verification"]
        L += [f"## {d['game']} (game id {d['game_id']}, rules language {d['source_language']})", ""]
        L += ["### Verification", "", f"Support threshold {v['threshold']} (qa/cite_align.SUPPORT_THRESHOLD; support = max bge-m3 cosine between a "
              "sentence and the 1-2 sentence windows / whole chunks / all sources of its unit).", "",
              "| step | sentences checked | supported at once | repaired | dropped | units kept / total |", "|---|---|---|---|---|---|"]
        for name in ("map", "reduce"):
            x = v[name]
            L.append(f"| {name} | {x.get('checked', 0)} | {x.get('supported', 0)} | {x.get('repaired', 0)} | {x.get('dropped', 0)} | "
                     f"{x.get('units_kept', 0)} / {x.get('units', 0)} |")
        probs = {k: n for name in ("map", "reduce") for k, n in v[name].items() if k.startswith("problem:")}
        L += ["", f"Problems found (a sentence can have several): {probs}", "",
              f"Reduce statements discarded for lack of a resolvable source: {len(v['no_source_discarded'])}. "
              f"Reduce input: {d['reduce_inputs']}", ""]
        L += ["### Section summaries (counts)", "", "| # | section | pages | chunks | generated | kept | dropped |", "|---|---|---|---|---|---|---|"]
        for i, s in enumerate(d["section_summaries"], 1):
            pg = s["pages"]
            L.append(f"| {i} | {s['title'][:60]} | {pg[0] if pg else ''}-{pg[-1] if pg else ''} | {len(s['chunk_ids'])} | "
                     f"{s['n_generated']} | {len(s['texts'])} | {s['n_dropped']} |")
        L += ["", "### Game model", "", "**Essence**", ""] + _unit_lines(gm["essence"])
        L += ["", "**Turn flow**", ""]
        L += [f"{i}. **{t['step']}**: {t['text']}  `[{', '.join(c.split(':')[-1] for c in t['source_chunk_ids'])}]`"
              for i, t in enumerate(gm["turn_flow"], 1)]
        L += ["", "**Key concepts**", ""]
        L += [f"- **{k['name_as_in_rules']}** ({k['plain_ukrainian_name']}): {k['role_in_play']}  "
              f"`[{', '.join(c.split(':')[-1] for c in k['source_chunk_ids'])}]`{'' if k['name_in_sources'] else '  (name not found verbatim in sources)'}"
              for k in gm["key_concepts"]]
        for title, key in (("Setup overview", "setup_overview"), ("End and scoring", "end_and_scoring"),
                           ("Common pitfalls (only if the rules state them)", "common_pitfalls")):
            L += ["", f"**{title}**", ""] + (_unit_lines(gm[key]) or ["- (none)"])
        L += ["", f"### Section summaries (text)", ""]
        for s in d["section_summaries"]:
            L += [f"**{s['title']}**", ""] + [f"- {t}" for t in s["texts"]] + [""]
        L += [f"Retrievable units: {len(d['retrieval_units'])} (`{Path(f.name).stem}.units.jsonl`): "
              f"{dict(Counter(u['kind'] for u in d['retrieval_units']))}", ""]
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(chr(10).join(L) + chr(10), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
