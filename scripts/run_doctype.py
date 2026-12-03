"""P5: document-type detection on the 20 PDFs (truth: experiments/doctype_truth.yaml, from the research plan).

python scripts/run_doctype.py --model openai/gpt-oss-120b --reasoning-effort low --out runs/2026-10-08_doctype_120b
python scripts/run_doctype.py --model openai/gpt-oss-20b  --reasoning-effort low --out runs/2026-10-08_doctype_20b
python scripts/run_doctype.py --dry-run          # no LLM calls: prompts, token estimates, text extraction

--model is a role from limits.yaml (e.g. generator) or a model id. Fallbacks are switched off so one run
uses exactly one model. Resumable: documents already in results.jsonl (without error) are skipped.
Writes results.jsonl, config.yaml, summary.md in --out and reports/tables/p5_doctype_<model>.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import yaml  # noqa: E402

from ragrules.corpus import doc_type as dt  # noqa: E402
from ragrules.corpus.registry import load as load_registry  # noqa: E402
from ragrules.llm.router import Router, estimate_tokens  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402

N_PAGES = 3


def first_pages(pdf: Path, n: int = N_PAGES) -> list[str]:
    import pymupdf as fitz

    with fitz.open(pdf) as d:
        return [d[i].get_text() for i in range(min(n, len(d)))]


def load_truth(path: Path) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["documents"]


def score_row(t: dict, res: dict) -> dict:
    pred_base = res.get("base_document_id") if res.get("final_kind") != "standalone" else None
    u = res.get("usage") or {}
    ev = res.get("evidence") or {}
    return {
        "document_id": t["id"], "truth_kind": t["kind"], "truth_base": t.get("base"),
        "step1_kind": res.get("kind"), "final_kind": res.get("final_kind"),
        "kind_ok_step1": res.get("kind") == t["kind"], "kind_ok_final": res.get("final_kind") == t["kind"],
        "evidence_ok": not res.get("evidence_not_found", True),
        "evidence": {"page": ev.get("page"), "quote": (ev.get("quote") or "")[:250], "coverage": ev.get("coverage")},
        "check": res.get("check"), "base_game": res.get("base_game"), "base_match": res.get("base_match"),
        "base_reason": res.get("base_reason"), "pred_base": pred_base,
        "base_ok": pred_base == t.get("base"), "error": res.get("error"),
        "tokens": {k: u.get(k, 0) for k in ("prompt", "completion", "reasoning", "calls")},
        "latency_s": u.get("latency_s", 0.0), "models": u.get("models", []),
    }


def pct(n, d):
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "n/a"


def write_summary(out: Path, rows: list[dict], model: str, effort: str | None) -> None:
    n = len(rows)
    k1 = sum(r["kind_ok_step1"] for r in rows)
    k2 = sum(r["kind_ok_final"] for r in rows)
    b = sum(r["base_ok"] for r in rows)
    ev = sum(r["evidence_ok"] for r in rows)
    ptok = sum(r["tokens"]["prompt"] for r in rows)
    ctok = sum(r["tokens"]["completion"] for r in rows)
    fixed = [r["document_id"] for r in rows if not r["kind_ok_step1"] and r["kind_ok_final"]]
    broken = [r["document_id"] for r in rows if r["kind_ok_step1"] and not r["kind_ok_final"]]
    models = sorted({m for r in rows for m in r["models"]})
    L = [f"# P5 document type: {model} (reasoning_effort={effort})", "",
         f"Documents: {n}. Models actually used (from responses): {', '.join(models) or '-'}.",
         "Truth: experiments/doctype_truth.yaml (the research plan). Criterion: types >= 18/20 and bases >= 18/20.", "",
         "| Metric | Result |", "| --- | --- |",
         f"| Type correct, step 1 only | {pct(k1, n)} |",
         f"| Type correct, after step 2 check | {pct(k2, n)} |",
         f"| Base game matched correctly | {pct(b, n)} |",
         f"| Quote found verbatim in text layer | {pct(ev, n)} |",
         f"| Tokens total (prompt / completion) | {ptok} / {ctok} |",
         f"| Tokens per document (mean) | {(ptok + ctok) / n:.0f} |" if n else "| Tokens per doc | n/a |",
         f"| Verdict | {'PASS' if k2 >= 18 and b >= 18 else 'FAIL'} (on this run) |", "",
         f"Step 2 fixed: {fixed or 'none'}. Step 2 broke: {broken or 'none'}.", ""]
    ig = next((r for r in rows if r["document_id"] == "dominion-intrigue"), None)
    if ig:
        c = ig["check"] or {}
        L += ["## Dominion: Intrigue (separately)", "",
              f"- truth: {ig['truth_kind']}; step 1: {ig['step1_kind']}; final: {ig['final_kind']}",
              f"- step 2 supports={c.get('supports')}, corrected_kind={c.get('corrected_kind')}, reason: {c.get('reason')}",
              f"- step 2 fixed it: {'yes' if (not ig['kind_ok_step1'] and ig['kind_ok_final']) else 'no'}", ""]
    errs = [r for r in rows if not (r["kind_ok_final"] and r["base_ok"] and not r["error"])]
    L += ["## Errors by document", ""]
    if not errs:
        L.append("none")
    for r in errs:
        L.append(f"- {r['document_id']}: truth {r['truth_kind']}/{r['truth_base']}; step1 {r['step1_kind']}, "
                 f"final {r['final_kind']}; base_game {r['base_game']!r} -> {r['pred_base']} "
                 f"({r['base_reason']}) {('ERROR ' + r['error']) if r['error'] else ''}")
    L += ["", "## Tokens per document", "", "| Document | prompt | completion | reasoning | calls | latency s |",
          "| --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        t = r["tokens"]
        L.append(f"| {r['document_id']} | {t['prompt']} | {t['completion']} | {t['reasoning']} | {t['calls']} | {r['latency_s']} |")
    (out / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = ["document_id", "truth_kind", "step1_kind", "final_kind", "kind_ok_step1", "kind_ok_final", "evidence_ok",
            "truth_base", "base_game", "pred_base", "base_ok", "prompt_tokens", "completion_tokens",
            "reasoning_tokens", "calls", "latency_s"]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            t = r["tokens"]
            w.writerow({**{c: r.get(c) for c in cols}, "prompt_tokens": t["prompt"],
                        "completion_tokens": t["completion"], "reasoning_tokens": t["reasoning"],
                        "calls": t["calls"]})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="generator", help="role from limits.yaml or a model id")
    ap.add_argument("--reasoning-effort", choices=["low", "medium"], default="low")
    ap.add_argument("--out", default=None, help="runs/<id>")
    ap.add_argument("--truth", default=str(ROOT / "experiments/doctype_truth.yaml"))
    ap.add_argument("--registry", default=str(ROOT / "data/registry.jsonl"))
    ap.add_argument("--tables-dir", default=str(ROOT / "reports/tables"))
    ap.add_argument("--dry-run", action="store_true", help="no LLM calls; check texts and prompt sizes")
    a = ap.parse_args(argv)

    router = Router(cache_dir=str(ROOT / "cache"), ledger_path=str(ROOT / "cache/ledger.jsonl"), mode="experiment")
    model = router.cfg["roles"].get(a.model, a.model)
    router.cfg["fallbacks"] = {}  # one model per run, no silent mixing
    reg = load_registry(Path(a.registry))
    truth = load_truth(Path(a.truth))
    known = [i for i, e in reg.items() if e.group == "main"]

    if a.dry_run:
        bad = 0
        for t in truth:
            e = reg.get(t["id"])
            if e is None or not e.local_path or not (ROOT / e.local_path).exists():
                print(f"MISSING {t['id']}")
                bad += 1
                continue
            pages = first_pages(ROOT / e.local_path)
            joined = "\n\n".join(f"[Page {i + 1}]\n{p}" for i, p in enumerate(pages))
            msgs = dt._fit(lambda x: dt.step1_messages(e.title, x), joined, dt.MCT_STEP1)
            tot = estimate_tokens(msgs) + dt.MCT_STEP1
            ok = tot <= dt.MAX_REQUEST
            bad += not ok
            print(f"{t['id']:45s} pages={len(pages)} chars={sum(map(len, pages)):6d} est_request={tot:5d} {'OK' if ok else 'TOO BIG'}")
        print(f"dry-run: {len(truth)} documents, problems={bad}, model={model}")
        return 1 if bad else 0

    out = Path(a.out) if a.out else ROOT / "runs" / f"doctype_{re.sub(r'[^A-Za-z0-9]+', '_', model)}"
    out.mkdir(parents=True, exist_ok=True)
    write_config(out, {"stage": "P5 document type", "model": model, "model_arg": a.model,
                       "reasoning_effort": a.reasoning_effort, "truth": a.truth, "n_pages": N_PAGES,
                       "text_tokens": dt.TEXT_TOKENS, "max_completion": [dt.MCT_STEP1, dt.MCT_STEP2, dt.MCT_STEP3],
                       "fallbacks": "disabled", "documents": [t["id"] for t in truth]},
                 extra_packages=["litellm", "pymupdf", "tiktoken"])
    rpath = out / "results.jsonl"
    done: dict[str, dict] = {}
    if rpath.exists():
        for line in rpath.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if not r.get("error"):
                    done[r["document_id"]] = r
        rpath.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in done.values()), encoding="utf-8")
    for t in truth:
        if t["id"] in done:
            continue
        e = reg[t["id"]]
        pages = first_pages(ROOT / e.local_path)
        res = dt.classify_document({"id": e.id, "title": e.title}, pages, router, model,
                                   reasoning_effort=a.reasoning_effort, known_ids=known,
                                   cache_dir=str(ROOT / "cache/api_search"))
        row = {**score_row(t, res), "model": model, "provider": router._provider_of.get(model),
               "reasoning_effort": a.reasoning_effort}
        with rpath.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        done[t["id"]] = row
        print(f"{t['id']}: {row['step1_kind']} -> {row['final_kind']} (truth {t['kind']}), base {row['pred_base']}", flush=True)
    rows = [done[t["id"]] for t in truth if t["id"] in done]
    write_summary(out, rows, model, a.reasoning_effort)
    write_csv(Path(a.tables_dir) / f"p5_doctype_{re.sub(r'[^A-Za-z0-9]+', '_', model)}.csv", rows)
    print(f"summary: {out / 'summary.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
