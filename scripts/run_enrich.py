"""P6 enrichment: block typing (rules + LLM) and chunk contextualization (none / path / llm).

  python scripts/run_enrich.py --games carcassonne,wingspan,catan --variants none,path,llm --dry-run
  python scripts/run_enrich.py --games carcassonne,wingspan,catan --variants none,path,llm      (real LLM calls)

--dry-run: no LLM call at all. Rules and 'none'/'path' variants are real; for the LLM parts only the plan is
counted (requests and estimated prompt tokens). Resumable: documents already in results.jsonl are skipped,
finished LLM batches are read from runs/<id>/store/ (and from the router cache).
Outputs: runs/<id>/{config.yaml, results.jsonl, summary.md, enriched/*.jsonl (not in git)},
reports/tables/p6_enrich.csv. results.jsonl has numbers only, no rule text.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.chunking import chunk_document  # noqa: E402
from ragrules.chunking.structural import block_section_paths, sort_blocks  # noqa: E402
from ragrules.enrich import typing_context as tc  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402
from ragrules.schemas import Block, Document  # noqa: E402

BLOCKS_DIR = ROOT / "runs" / "2026-10-07_parse_pymupdf_layout" / "blocks"
CHUNK_METHOD = "structural_v2"
# Experiment mode of the router: same model retried on 503/429, no fallback substitution; allow_fallback=False
# is also passed explicitly to every router.complete call.
COMPLETE_KWARGS: dict = {"allow_fallback": False}


def load_registry() -> dict[str, dict]:
    out = {}
    for ln in (ROOT / "data" / "registry.jsonl").read_text(encoding="utf-8").splitlines():
        if ln.strip():
            d = json.loads(ln)
            out[d["id"]] = d
    return out


def game_scope(reg: dict, doc_id: str) -> list[str]:
    """Document ids of one game's scope: root game document + every document whose base_document_id is that root.
    (Separate standalone products of the same game name, e.g. Catan Starfarers, are not in the scope.)"""
    root = reg[doc_id].get("base_document_id") or doc_id
    return [i for i, d in reg.items() if i == root or d.get("base_document_id") == root]


def expand_docs(reg: dict, games: str) -> list[str]:
    """--games tokens: document ids, or a game name from the registry (-> its scope)."""
    out: list[str] = []
    for tok in [t for t in games.split(",") if t]:
        ids = [tok] if tok in reg else None
        if ids is None:
            roots = [i for i, d in reg.items() if d["game"].lower() == tok.lower() and not d.get("base_document_id")]
            ids = game_scope(reg, roots[0]) if roots else [tok]
        out += [i for i in ids if i not in out]
    return out


def est_plan(plan, mct, make_messages) -> dict:
    prompt = sum(tc._est(make_messages(h, part)) for h, part in plan)
    return {"requests": len(plan), "prompt_tokens_est": prompt, "tokens_est_with_mct": prompt + mct * len(plan)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", default="carcassonne,wingspan,catan", help="document ids")
    ap.add_argument("--variants", default="none,path,llm")
    ap.add_argument("--blocks-dir", default=str(BLOCKS_DIR))
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--edges", action="store_true",
                    help="graph edges step (parent, explicit_ref, term_def, exception_of, expansion_modifies); "
                         "writes runs/<id>/edges/<doc>.jsonl; with --dry-run exception_of is only planned")
    ap.add_argument("--lang", default="en", choices=["en", "uk"], help="labels of the 'path' context")
    a = ap.parse_args()
    if a.edges:
        return edges_main(a)
    variants = [v for v in a.variants.split(",") if v]
    bad = [v for v in variants if v not in tc.VARIANTS]
    if bad:
        sys.exit(f"unknown variants: {bad}")
    run_id = a.run_id or f"{dt.date.today().isoformat()}_p6_enrich" + ("_dry" if a.dry_run else "")
    run_dir = ROOT / "runs" / run_id
    (run_dir / "enriched").mkdir(parents=True, exist_ok=True)
    (run_dir / "store").mkdir(exist_ok=True)
    write_config(run_dir, {"run_id": run_id, "games": a.games.split(","), "variants": variants,
                           "dry_run": a.dry_run, "blocks_dir": str(Path(a.blocks_dir).relative_to(ROOT))
                           if Path(a.blocks_dir).is_relative_to(ROOT) else a.blocks_dir,
                           "chunk_method": CHUNK_METHOD, "path_labels": a.lang,
                           "typing": {"mct": tc.TYPING_MCT, "block_words": tc.BLOCK_WORDS, "reasoning": "low"},
                           "context": {"mct": tc.CTX_MCT, "chunk_words": tc.CHUNK_WORDS, "reasoning": "low"}},
                 seed=None)
    res_path = run_dir / "results.jsonl"
    done = {}
    if res_path.exists():
        for ln in res_path.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                r = json.loads(ln)
                done[r["document_id"]] = r

    reg = load_registry()
    router = None
    if not a.dry_run:
        from ragrules.llm.router import Router

        router = Router(cache_dir=ROOT / "cache", ledger_path=ROOT / "cache" / "ledger.jsonl",
                        mode="experiment")
    started = dt.datetime.now(dt.timezone.utc).isoformat()

    for doc_id in expand_docs(reg, a.games):
        if doc_id in done:
            print(f"skip {doc_id} (done)")
            continue
        t0 = time.time()
        info = reg[doc_id]
        doc = Document(**{k: info[k] for k in Document.model_fields})
        blocks = sort_blocks([Block(**json.loads(l)) for l in
                  (Path(a.blocks_dir) / f"{doc_id}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()])
        paths = block_section_paths(blocks, clean=True)
        feats = tc.doc_style_features(ROOT / info["local_path"], blocks)
        typed_rule, batches = tc.plan_typing(blocks, paths, feats)
        n_typable = len(typed_rule) + sum(len(p) for _, p in batches)
        row: dict = {"document_id": doc_id, "dry_run": a.dry_run, "blocks_total": len(blocks),
                     "blocks_typable": n_typable,
                     "fills_found": sum(1 for f in feats.values() if f["fill_color"] is not None),
                     "fills_common": sum(1 for f in feats.values() if f["fill_common"]),
                     "italic_blocks": sum(1 for f in feats.values() if f["italic_share"] >= 0.8)}
        if a.dry_run:
            types = dict(typed_rule)
            for _, part in batches:
                for it in part:
                    types[it["id"]] = ("?", "pending", None)
            row["typing_plan"] = est_plan(batches, tc.TYPING_MCT, lambda h, p: tc._typing_messages(h, p))
        else:
            types = tc.type_blocks(blocks, router, paths, feats, store_path=run_dir / "store" / f"{doc_id}_typing.json",
                                   complete_kwargs=COMPLETE_KWARGS)
        row["typing"] = tc.enrich_stats(types)
        with (run_dir / "enriched" / f"{doc_id}.blocks.jsonl").open("w", encoding="utf-8") as f:
            for b in sorted(blocks, key=lambda b: (b.page, b.order)):
                if b.id in types:
                    t, s, r = types[b.id]
                    f.write(json.dumps({"block_id": b.id, "type": t, "source": s, "rule_id": r,
                                        "section_path": paths.get(b.id, [])}, ensure_ascii=False) + "\n")
        chunks_base = chunk_document(blocks, CHUNK_METHOD)
        row["chunks"] = len(chunks_base)
        row["exception_hint_blocks"] = sum(1 for b in blocks if b.region in tc.TYPABLE_REGIONS
                                           and tc.exception_hint(b.text))
        for v in variants:
            chunks = [c.model_copy(deep=True) for c in chunks_base]
            vt = time.time()
            vr: dict = {}
            if v == "llm" and a.dry_run:
                plan = tc.plan_context(chunks, doc)
                vr["plan"] = est_plan(plan, tc.CTX_MCT, lambda h, p: tc._ctx_messages(h, p))
            else:
                tc.contextualize(chunks, v, router, doc, lang=a.lang, complete_kwargs=COMPLETE_KWARGS,
                                 store_path=run_dir / "store" / f"{doc_id}_ctx_{v}.json" if v == "llm" else None)
            with_ctx = sum(1 for c in chunks if c.context)
            vr.update({"chunks_with_context": with_ctx, "seconds": round(time.time() - vt, 2)})
            if v != "none" and chunks[0].context:
                vr["context_words_mean"] = round(sum(len(c.context.split()) for c in chunks if c.context)
                                                 / max(with_ctx, 1), 1)
            row[f"ctx_{v}"] = vr
            with (run_dir / "enriched" / f"{doc_id}.chunks_{v}.jsonl").open("w", encoding="utf-8") as f:
                for c in chunks:
                    d = c.model_dump()
                    d["embed_text"] = tc.embed_text(c)
                    f.write(json.dumps(d, ensure_ascii=False) + "\n")
        row["elapsed_s"] = round(time.time() - t0, 2)
        if not a.dry_run:
            row["ledger"] = {"typing": tc.ledger_tokens(ROOT / "cache" / "ledger.jsonl", tc.OP_TYPING, started),
                             "ctx_llm": tc.ledger_tokens(ROOT / "cache" / "ledger.jsonl", tc.OP_CTX, started)}
        with res_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        done[doc_id] = row
        print(f"{doc_id}: typable={n_typable} rule_share={row['typing']['rule_share']} "
              f"typing_requests_needed={len(batches)}")

    write_summary(run_dir, list(done.values()), variants, a.dry_run)


def edges_main(a):
    """Edges step. Dry run: block types from rules only, exception_of only planned (no LLM, no fake edges)."""
    from ragrules.enrich import edges as E

    reg = load_registry()
    run_id = a.run_id or f"{dt.date.today().isoformat()}_p6_edges" + ("_dry" if a.dry_run else "")
    run_dir = ROOT / "runs" / run_id
    (run_dir / "edges").mkdir(parents=True, exist_ok=True)
    (run_dir / "store").mkdir(exist_ok=True)
    write_config(run_dir, {"run_id": run_id, "games": expand_docs(reg, a.games), "dry_run": a.dry_run,
                           "chunk_method": "structural", "scope": "root game doc + docs with base_document_id == root (registry)", "edges": {
                               "exc_candidates": E.EXC_CANDIDATES, "fanout": E.FANOUT,
                               "expansion_min_sim": E.EXPANSION_MIN_SIM, "min_term_len": E.MIN_TERM_LEN,
                               "exc_mct": E.EXC_MCT, "exc_words": E.EXC_WORDS, "evidence_min": E.EVIDENCE_MIN,
                               "reasoning": "low", "router_mode": "experiment"}}, seed=None)
    res_path = run_dir / "results.jsonl"
    done = {}
    if res_path.exists():
        for ln in res_path.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                r = json.loads(ln)
                done[r["document_id"]] = r
    router = None
    if not a.dry_run:
        from ragrules.llm.router import Router

        router = Router(cache_dir=ROOT / "cache", ledger_path=ROOT / "cache" / "ledger.jsonl", mode="experiment")

    def load(doc_id):
        return sort_blocks([Block(**json.loads(l)) for l in
                            (Path(a.blocks_dir) / f"{doc_id}.jsonl").read_text(encoding="utf-8").splitlines()
                            if l.strip()])

    chunk_cache: dict[str, list] = {}

    def chunks_of(i):
        if i not in chunk_cache:
            chunk_cache[i] = chunk_document(load(i), "structural")
        return chunk_cache[i]

    for doc_id in expand_docs(reg, a.games):
        if doc_id in done:
            print(f"skip {doc_id} (done)")
            continue
        t0 = time.time()
        info = reg[doc_id]
        doc = Document(**{k: info[k] for k in Document.model_fields})
        blocks = load(doc_id)
        paths = block_section_paths(blocks, clean=True)
        feats = tc.doc_style_features(ROOT / info["local_path"], blocks)
        if a.dry_run:
            typed_rule, batches = tc.plan_typing(blocks, paths, feats)
            types = dict(typed_rule)
            for _, part in batches:
                for it in part:
                    types[it["id"]] = ("?", "pending", None)
        else:
            types = tc.type_blocks(blocks, router, paths, feats, store_path=run_dir / "store" / f"{doc_id}_typing.json",
                                   complete_kwargs=COMPLETE_KWARGS)
        chunks = chunks_of(doc_id)
        base_chunks = None
        if doc.kind in ("expansion", "appendix") and doc.base_document_id:
            base_chunks = chunks_of(doc.base_document_id)
        siblings = []
        for sid in game_scope(reg, doc_id):
            if sid != doc_id and (Path(a.blocks_dir) / f"{sid}.jsonl").exists():
                si = reg[sid]
                siblings.append(({"id": sid, "title": si["title"], "kind": si["kind"], "game": si["game"]},
                                 chunks_of(sid)))
        st: dict = {}
        started = dt.datetime.now(dt.timezone.utc).isoformat()
        edges = E.build_edges(chunks, blocks, types, doc, router, base_chunks=base_chunks, siblings=siblings,
                              store_path=run_dir / "store" / f"{doc_id}_exception.json",
                              complete_kwargs=COMPLETE_KWARGS, stats=st)
        with (run_dir / "edges" / f"{doc_id}.jsonl").open("w", encoding="utf-8") as f:
            for e in edges:
                f.write(e.model_dump_json() + "\n")
        row = {"document_id": doc_id, "kind": doc.kind, "dry_run": a.dry_run, "chunks": len(chunks), **st,
               "elapsed_s": round(time.time() - t0, 2)}
        if not a.dry_run:
            row["ledger"] = tc.ledger_tokens(ROOT / "cache" / "ledger.jsonl", E.OP_EXC, started)
        with res_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        done[doc_id] = row
        print(f"{doc_id}: chunks={len(chunks)} edges={st['by_type']} unresolved={st['refs_unresolved']}/{st['refs_found']} "
              f"exception_requests={st['exception_requests']}")
    write_edges_summary(run_dir, list(done.values()), a.dry_run)


def write_edges_summary(run_dir: Path, rows: list[dict], dry: bool):
    types = ["parent", "explicit_ref", "term_def", "exception_of", "expansion_modifies"]
    L = [f"# P6 edges: {run_dir.name}", "",
         f"Mode: {'DRY RUN (no LLM calls; exception_of only planned)' if dry else 'real run'}. "
         "Run: `scripts/run_enrich.py --edges`, parameters in config.yaml. Counts only.", "",
         "| document | kind | chunks | " + " | ".join(types) + " | refs found | unresolved | cross-doc refs (ambiguous) | exception requests (plan) | prompt tok est | max request tok |",
         "|---|---|---|" + "---|" * (len(types) + 6)]
    csv_rows = []
    for r in rows:
        bt = r["by_type"]
        L.append(f"| {r['document_id']} | {r['kind']} | {r['chunks']} | " + " | ".join(str(bt.get(t, 0)) for t in types)
                 + f" | {r['refs_found']} | {r['refs_unresolved']} | {r.get('refs_cross_doc', 0)} ({r.get('refs_cross_ambiguous', 0)}) | {r['exception_requests']} | "
                 f"{r['exception_prompt_tokens_est']} | {r['exception_max_request_tokens']} |")
        csv_rows.append({"document_id": r["document_id"], "kind": r["kind"], "dry_run": r["dry_run"],
                         "chunks": r["chunks"], **{f"edges_{t}": bt.get(t, 0) for t in types},
                         "edges_total": r["edges_total"], "refs_found": r["refs_found"],
                         "refs_unresolved": r["refs_unresolved"], "refs_cross_doc": r.get("refs_cross_doc", 0),
                         "refs_cross_ambiguous": r.get("refs_cross_ambiguous", 0), "unresolved_share": r["unresolved_share"],
                         "exception_requests": r["exception_requests"],
                         "exception_prompt_tokens_est": r["exception_prompt_tokens_est"],
                         "exception_rejected_or_null": r["exception_rejected_or_null"]})
    (run_dir / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    out = ROOT / "reports" / "tables"
    out.mkdir(parents=True, exist_ok=True)
    with (out / (("p6_edges_dry.csv" if not run_dir.name.endswith("_dry_all") else f"p6_edges_{run_dir.name}.csv") if dry else "p6_edges.csv")).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(csv_rows[0]))
        w.writeheader()
        w.writerows(csv_rows)


def write_summary(run_dir: Path, rows: list[dict], variants: list[str], dry: bool):
    L = [f"# P6 enrich: {run_dir.name}", "",
         f"Mode: {'DRY RUN (no LLM calls; LLM parts only planned)' if dry else 'real run'}. "
         f"Run: `scripts/run_enrich.py`, config in config.yaml. Counts only, no rule text.", "",
         "## Block typing: share closed by rules", "",
         "| document | typable blocks | closed by rules | share | needs LLM | LLM requests (plan) | prompt tokens est | by rule_id |",
         "|---|---|---|---|---|---|---|---|"]
    csv_rows = []
    for r in rows:
        t = r["typing"]
        n, nr = t["blocks_typed"], t["by_source"].get("rule", 0)
        plan = r.get("typing_plan", {})
        ids = ", ".join(f"{k}={v}" for k, v in sorted(t["by_rule_id"].items()))
        L.append(f"| {r['document_id']} | {n} | {nr} | {t['rule_share']:.1%} | {n - nr} | "
                 f"{plan.get('requests', '-')} | {plan.get('prompt_tokens_est', '-')} | {ids} |")
        csv_rows.append({"document_id": r["document_id"], "dry_run": r["dry_run"], "typable_blocks": n,
                         "closed_by_rules": nr, "rule_share": t["rule_share"], "needs_llm": n - nr,
                         "typing_requests_plan": plan.get("requests"),
                         "typing_prompt_tokens_est": plan.get("prompt_tokens_est"),
                         "chunks": r["chunks"],
                         "ctx_llm_requests_plan": r.get("ctx_llm", {}).get("plan", {}).get("requests"),
                         "ctx_llm_prompt_tokens_est": r.get("ctx_llm", {}).get("plan", {}).get("prompt_tokens_est"),
                         "typing_tokens_real": (r.get("ledger", {}).get("typing", {}) or {}).get("total"),
                         "ctx_llm_tokens_real": (r.get("ledger", {}).get("ctx_llm", {}) or {}).get("total"),
                         "elapsed_s": r["elapsed_s"]})
    tot_n = sum(r["typing"]["blocks_typed"] for r in rows)
    tot_r = sum(r["typing"]["by_source"].get("rule", 0) for r in rows)
    if tot_n:
        L += ["", f"Total: {tot_r} of {tot_n} blocks closed by rules ({tot_r / tot_n:.1%}).", ""]
    L += ["## Type counts (rules only in a dry run)", ""]
    for r in rows:
        L.append(f"- {r['document_id']}: {json.dumps(r['typing']['by_type'], ensure_ascii=False)}; "
                 f"fills found {r['fills_found']} (common/background {r['fills_common']}); "
                 f"italic blocks {r['italic_blocks']}; exception-hint blocks {r['exception_hint_blocks']}")
    L += ["", "## Contextualization variants", "", "| document | chunks | " + " | ".join(variants) + " |",
          "|---|---|" + "---|" * len(variants)]
    for r in rows:
        cells = []
        for v in variants:
            c = r.get(f"ctx_{v}", {})
            s = f"{c.get('chunks_with_context', 0)} with context"
            if "plan" in c:
                s += f"; plan {c['plan']['requests']} req, ~{c['plan']['prompt_tokens_est']} prompt tok"
            cells.append(s)
        L.append(f"| {r['document_id']} | {r['chunks']} | " + " | ".join(cells) + " |")
    (run_dir / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    out = ROOT / "reports" / "tables"
    out.mkdir(parents=True, exist_ok=True)
    if csv_rows:
        with (out / ("p6_enrich_dry.csv" if dry else "p6_enrich.csv")).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(csv_rows[0]))
            w.writeheader()
            w.writerows(csv_rows)


if __name__ == "__main__":
    main()
