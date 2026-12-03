"""Run one parser over the registry and score coverage against the PDF text layer.

python scripts/run_parse.py --parser textlayer --registry data/registry.jsonl
    [--ids a,b] [--limit-pages N] --out runs/<date>_parse_<parser>/
Resumable: documents already fully present in results.jsonl are skipped.
Retry: --retry-failed (docs with any error row) and/or --retry-docs a,b drop those documents'
rows+blocks (results.prev.jsonl keeps a copy) and recompute only them; other rows stay untouched.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path

import pymupdf
import yaml

from ragrules.corpus.registry import load_registry
from ragrules.eval.parse_coverage import page_coverage, summarize
from ragrules.parsing import get_parser
from ragrules.parsing.base import write_blocks_jsonl
from ragrules.parsing.textlayer import page_words
from ragrules.runmeta import write_config


def _fmt(v, nd=3):
    return "-" if v is None else (f"{v:.{nd}f}" if isinstance(v, float) else str(v))


def load_results(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def pdf_path_for(row: dict, registry: Path) -> Path:
    lp = row.get("local_path")
    if lp:
        p = Path(lp)
        if not p.is_absolute() and not p.exists():
            p = registry.parent.parent / lp
        return p
    return registry.parent / "pdfs" / f"{row['id']}.pdf"


def apply_retry(out: Path, results_path: Path, retry_failed: bool, retry_docs: list[str]) -> set[str]:
    """Remove rows/blocks of documents to retry. Returns their ids. Other raw lines are kept as-is."""
    raw = []
    if results_path.exists():
        raw = [ln for ln in results_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    parsed = [json.loads(ln) for ln in raw]
    ids = set(retry_docs)
    if retry_failed:
        ids |= {r["document_id"] for r in parsed if r.get("error")}
    if not ids:
        return ids
    if raw:
        shutil.copyfile(results_path, out / "results.prev.jsonl")
        tmp = results_path.with_suffix(".jsonl.tmp")
        with tmp.open("w", encoding="utf-8", newline="\n") as f:
            for ln, r in zip(raw, parsed):
                if r["document_id"] not in ids:
                    f.write(ln + "\n")
        os.replace(tmp, results_path)
    for d in ids:
        (out / "blocks" / f"{d}.jsonl").unlink(missing_ok=True)
    return ids


def write_summary(out: Path, parser_name: str, rows: list[dict]) -> dict:
    s = summarize(rows)
    lines = [f"# Parse coverage: {parser_name}", "", "| metric | value |", "|---|---|"]
    for k, v in s.items():
        lines.append(f"| {k} | {_fmt(v)} |")
    scored = [r for r in rows if not r.get("error") and not r.get("empty_page")]
    worst = sorted(scored, key=lambda r: -r["lost_pct"])[:10]
    lines += ["", "## 10 worst pages by lost_pct", "",
              "| document | page | ref_words | lost | lost_pct | invented_pct |",
              "|---|---|---|---|---|---|"]
    for r in worst:
        lines.append(f"| {r['document_id']} | {r['page']} | {r['ref_words']} | {r['lost']} | "
                     f"{_fmt(r['lost_pct'], 2)} | {_fmt(r['invented_pct'], 2)} |")
    errs = [r for r in rows if r.get("error")]
    if errs:
        lines += ["", f"## Failures ({len(errs)}, first 10)", ""]
        for r in errs[:10]:
            lines.append(f"- {r['document_id']} p{r['page']}: {str(r['error'])[:150]}")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return s


def _row(run_id, parser, doc_id, page, cov, latency, error, mode="per_page") -> dict:
    r = {"run_id": run_id, "parser": parser, "document_id": doc_id, "page": page}
    if cov:
        r.update(cov)
    r.update({"latency_s": round(latency, 4), "latency_mode": mode, "error": error,
              "created_at": dt.datetime.now(dt.timezone.utc).isoformat()})
    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--parser", required=True)
    ap.add_argument("--registry", default="data/registry.jsonl")
    ap.add_argument("--ids", default=None)
    ap.add_argument("--limit-pages", type=int, default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--whole-doc", action="store_true",
                    help="parse each document once (pages=None); latency_s = doc time / pages")
    ap.add_argument("--retry-failed", action="store_true",
                    help="recompute only documents that have an error row in results.jsonl")
    ap.add_argument("--retry-docs", default=None, help="comma-separated document ids to recompute")
    ap.add_argument("--retry-reason", default="")
    a = ap.parse_args(argv)

    registry = Path(a.registry)
    date = dt.date.today().isoformat()
    out = Path(a.out) if a.out else Path("runs") / f"{date}_parse_{a.parser}"
    (out / "blocks").mkdir(parents=True, exist_ok=True)
    results_path = out / "results.jsonl"
    run_id = out.name

    reg = [e.model_dump() for e in load_registry(registry)]
    wanted = set(a.ids.split(",")) if a.ids else None
    docs = [r for r in reg if not r.get("is_scan") and not r.get("error")
            and (wanted is None or r["id"] in wanted)]

    parser = get_parser(a.parser)
    retry_mode = a.retry_failed or bool(a.retry_docs)
    retried: set[str] = set()
    if retry_mode:
        req = [x for x in (a.retry_docs or "").split(",") if x]
        retried = apply_retry(out, results_path, a.retry_failed, req)
        docs = [d for d in docs if d["id"] in retried]
        missing = retried - {d["id"] for d in docs}
        if missing:
            print(f"warning: retry docs not in registry/eligible: {sorted(missing)}", file=sys.stderr)
        # every remaining line stays untouched; only the retried docs are recomputed
        results = load_results(results_path)
        done_docs: set[str] = set()
    else:
        prev = load_results(results_path)
        # a document is complete when its last row carries the _doc_done marker;
        # rows of unfinished documents are dropped so a restart does not duplicate them
        done_docs = {r["document_id"] for r in prev if r.get("_doc_done")}
        results = [r for r in prev if r["document_id"] in done_docs]
        with results_path.open("w", encoding="utf-8", newline="\n") as f:
            for r in results:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    results_path.touch()
    if not (out / "config.yaml").exists():  # record config at start, so interrupted runs have it too
        write_config(out, {"args": vars(a), "date": date, "parser": a.parser}, seed=0)

    with results_path.open("a", encoding="utf-8", newline="\n") as f:
        for i, d in enumerate(docs, 1):
            doc_id = d["id"]
            if doc_id in done_docs:
                continue
            pdf = pdf_path_for(d, registry)
            doc_rows: list[dict] = []
            doc_blocks = []
            n_pages = 0
            try:
                with pymupdf.open(str(pdf)) as pd_:
                    n_pages = pd_.page_count
            except Exception as e:  # noqa: BLE001
                doc_rows.append(_row(run_id, a.parser, doc_id, 0, None, 0.0,
                                     f"open: {type(e).__name__}: {e}"))
            if a.limit_pages:
                n_pages = min(n_pages, a.limit_pages)
            if a.whole_doc and n_pages:
                t0 = time.perf_counter()
                try:
                    all_blocks = parser.parse(pdf, doc_id, pages=None)
                    err = None
                    failed = list(getattr(parser, "last_failures", []) or [])
                    if failed and (0 in failed or not all_blocks):
                        err = f"parser failed (pages {failed[:5]})"
                except Exception as e:  # noqa: BLE001
                    all_blocks, err = [], f"{type(e).__name__}: {e}"
                    traceback.print_exc(limit=1, file=sys.stderr)
                per_page = (time.perf_counter() - t0) / n_pages
                for p in range(1, n_pages + 1):
                    if err:
                        doc_rows.append(_row(run_id, a.parser, doc_id, p, None, per_page, err,
                                             "whole_doc_avg"))
                        continue
                    blocks = [b for b in all_blocks if b.page == p]
                    cov = page_coverage(page_words(pdf, p), blocks)
                    doc_blocks.extend(blocks)
                    doc_rows.append(_row(run_id, a.parser, doc_id, p, cov, per_page, None,
                                         "whole_doc_avg"))
                n_pages = 0
            for p in range(1, n_pages + 1):
                t0 = time.perf_counter()
                try:
                    blocks = parser.parse(pdf, doc_id, pages=[p])
                    lat = time.perf_counter() - t0
                    cov = page_coverage(page_words(pdf, p), blocks)
                    doc_blocks.extend(blocks)
                    doc_rows.append(_row(run_id, a.parser, doc_id, p, cov, lat, None))
                except Exception as e:  # noqa: BLE001
                    lat = time.perf_counter() - t0
                    doc_rows.append(_row(run_id, a.parser, doc_id, p, None, lat,
                                         f"{type(e).__name__}: {e}"))
                    traceback.print_exc(limit=1, file=sys.stderr)
            write_blocks_jsonl(doc_blocks, out / "blocks" / f"{doc_id}.jsonl")
            if not doc_rows:  # zero-page document: record it so it is not retried forever
                doc_rows.append(_row(run_id, a.parser, doc_id, 0, None, 0.0, "no pages"))
            doc_rows[-1]["_doc_done"] = True
            for r in doc_rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            results.extend(doc_rows)
            print(f"[{i}/{len(docs)}] {doc_id}: {len(doc_rows)} pages", flush=True)

    extra = {"args": vars(a), "date": date, "parser": a.parser}
    if retry_mode:
        old = yaml.safe_load((out / "config.yaml").read_text(encoding="utf-8"))             if (out / "config.yaml").exists() else {}
        retries = (old or {}).get("retries", [])
        retries.append({"date": date, "docs": sorted(retried), "reason": a.retry_reason})
        write_config(out, {"retries": retries}, seed=0, keep_meta=True)
    else:
        write_config(out, extra, seed=0)
    s = write_summary(out, a.parser, results)
    print(json.dumps(s, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
