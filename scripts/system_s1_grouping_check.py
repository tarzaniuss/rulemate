"""S1.5b acceptance: classify the 20 PDFs of the P5 set FROM SCRATCH (no seed) with the system's
classify_document wrapper (app/backend/rulesapp/games/classify.py) and compare with the truth.

  python scripts/system_s1_grouping_check.py --dry-run          # no LLM: PDFs, text, request sizes, quota estimate
  python scripts/system_s1_grouping_check.py --limit 8          # classify at most 8 new documents now
  python scripts/system_s1_grouping_check.py --resume           # continue an existing run (next day)
  python scripts/system_s1_grouping_check.py --relatives-only   # live rule-book.org query for Catan, no LLM

Quota: Groq gpt-oss-120b allows 200k tokens/day, ~15k per PDF -> 20 PDFs do not fit in one day (hence the 10-document default). Before each
document the script checks the router's daily counter (cache/usage_<date>.json, shared with the pilot); when the
document would not fit - or the router reports an exhausted limit - it stops with exit code 3. Re-run with
--resume the next day. Fallback models are switched off (one model per run). Exit codes: 0 all 20 done,
1 error / dry-run problem, 3 stopped on quota (partial results saved).
Default = fixed 10-document subset (experiments/s1_grouping_subset.yaml, ~150k tokens, one day); --all = 20.
Truth: experiments/doctype_truth.yaml. Criterion (S1.5b, revised): >= 9/10 types and bases (>= 18/20 with --all).
Results: <out>/results.jsonl (resumable), config.yaml, summary.md; report reports/system/s1_grouping.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app" / "backend"))

import yaml  # noqa: E402

EXIT_OK, EXIT_ERR, EXIT_QUOTA = 0, 1, 3
DEFAULT_OUT = ROOT / "runs" / "2026-10-10_s1_grouping"
REPORT = ROOT / "reports" / "system" / "s1_grouping.md"
TOKENS_PER_DOC = 15_000          # SPEC 5.1: ~3 requests, ~15k tokens per PDF
CATAN_QUERY = "Catan"


def load_truth(path: Path) -> list[dict]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["documents"]


def select_subset(truth: list[dict], rules: dict) -> list[dict]:
    """Deterministic subset by experiments/s1_grouping_subset.yaml (fixed before the run)."""
    keep: set[str] = set()
    for kind, n in rules["quota"].items():
        ids = sorted(t["id"] for t in truth if t["kind"] == kind)
        if n >= len(ids):
            keep.update(ids)
        elif n == 1:
            keep.add(ids[0])
        else:
            keep.update(ids[round(j * (len(ids) - 1) / (n - 1))] for j in range(n))
    return [t for t in truth if t["id"] in keep]


def load_registry(path: Path) -> dict[str, dict]:
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return {r["id"]: r for r in rows}


def read_results(path: Path) -> dict[str, dict]:
    done: dict[str, dict] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                done[r["document_id"]] = r
    return done


def score(t: dict, c) -> dict:
    """c: rulesapp.games.classify.Classification (no game context, as for the document the user picks)."""
    kind = c.kind.value
    pred_base = c.base_api_id if kind not in ("standalone", "unknown") else None
    u = (c.raw or {}).get("usage") or {}
    return {
        "document_id": t["id"], "truth_kind": t["kind"], "truth_base": t.get("base"),
        "kind": kind, "kind_ok": kind == t["kind"], "pred_base": pred_base, "base_ok": pred_base == t.get("base"),
        "base_game": c.base_game, "evidence_ok": c.evidence_ok, "evidence_quote": (c.evidence_quote or "")[:250],
        "classified_by": c.model, "error": c.error,
        "tokens": {k: u.get(k, 0) for k in ("prompt", "completion", "reasoning", "calls")},
    }


def pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "n/a"


def summary_lines(rows: list[dict], n_total: int, thr: float = 0.9) -> list[str]:
    n = len(rows)
    k, b = sum(r["kind_ok"] for r in rows), sum(r["base_ok"] for r in rows)
    ev = sum(bool(r["evidence_ok"]) for r in rows)
    tok = sum(r["tokens"]["prompt"] + r["tokens"]["completion"] for r in rows)
    models = sorted({r["classified_by"] for r in rows if r["classified_by"]})
    done_all = n >= n_total
    need = -(-int(round(thr * n_total * 100)) // 100)  # ceil(thr * n_total)
    L = ["| Metric | Result |", "| --- | --- |",
         f"| Documents classified | {n}/{n_total} |",
         f"| Type correct (mapped by SPEC 5.3) | {pct(k, n)} |",
         f"| Base game correct | {pct(b, n)} |",
         f"| Evidence quote found in text layer | {pct(ev, n)} |",
         f"| Tokens total (prompt + completion) | {tok} |",
         f"| Tokens per document (mean) | {tok / n:.0f} |" if n else "| Tokens per document | n/a |",
         f"| Models | {', '.join(models) or '-'} |",
         f"| Verdict (>= {need}/{n_total} types and bases) | "
         f"{('PASS' if k >= need and b >= need else 'FAIL') if done_all else 'incomplete'} |", "",
         "| Document | truth | kind | base truth / pred | evidence | error |", "| --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        mark = "" if r["kind_ok"] and r["base_ok"] else " **X**"
        L.append(f"| {r['document_id']}{mark} | {r['truth_kind']} | {r['kind']} | {r['truth_base']} / {r['pred_base']} "
                 f"| {r['evidence_ok']} | {r['error'] or ''} |")
    return L


def catan_relatives(registry: dict[str, dict]) -> dict:
    """Live rule-book.org query (no LLM): documents passing the system's relatives pre-filter for Catan."""
    from ragrules.corpus import api as rb_api
    from rulesapp.games.service import clean_title, is_relative
    results = [e for e in rb_api.search(CATAN_QUERY)]
    rel = [e for e in results if is_relative(CATAN_QUERY, e)]
    return {"query": CATAN_QUERY, "total_results": len(results),
            "relatives": [{"api_id": e.api_id, "title": clean_title(e.title), "in_pilot_registry": e.api_id in registry}
                          for e in rel]}


def write_report(out: Path, rows: list[dict], n_total: int, relatives: dict | None, thr: float = 0.9) -> None:
    L = ["# S1.5b: document classification and grouping", "",
         f"Run: `{out.relative_to(ROOT).as_posix() if out.is_relative_to(ROOT) else out}` "
         "(script `scripts/system_s1_grouping_check.py`, no seed, system wrapper, gpt-oss-120b low).", "",
         f"## {n_total} PDFs of the P5 set", "",
         "**Deviation from the original plan (20 PDFs, >= 18/20 types and bases):** the acceptance check uses "
         f"{n_total} documents with a threshold of >= {-(-int(round(thr * n_total * 100)) // 100)}/{n_total}. "
         "Reason: the Groq quota for gpt-oss-120b is 200k tokens/day and is shared with other tasks; ~15k tokens per "
         "PDF x 20 = ~300k does not fit in one day (decision of the author: no two-day run). The subset is chosen by "
         "a rule fixed before the run (`experiments/s1_grouping_subset.yaml`: evenly spaced ids within each type), "
         "not by results. The pilot P5 on all 20 gave 18/20 types and bases (`runs/2026-10-08_doctype_120b`); "
         "a 10-document sample has a wide confidence interval and is a smoke check of the system wrapper, "
         "not a re-estimate of accuracy.", ""]
    L += summary_lines(rows, n_total, thr) if rows else ["_Not run yet: fill in by the acceptance run (`--resume`)._"]
    L += ["", "## Extra relatives for Catan (live rule-book.org search, no LLM)", ""]
    if relatives is None:
        L.append("_Not queried yet: `python scripts/system_s1_grouping_check.py --relatives-only`._")
    else:
        extra = [x for x in relatives["relatives"] if not x["in_pilot_registry"]]
        L += [f"Query `{relatives['query']}`: {relatives['total_results']} API results, "
              f"{len(relatives['relatives'])} pass the pre-filter (normalized title/slug contains `catan`), "
              f"{len(extra)} of them are not in the pilot registry. The system classifies at most 10 per game "
              "(the rest behind \"show more\").", "", "| api_id | title | in pilot registry |", "| --- | --- | --- |"]
        L += [f"| {x['api_id']} | {x['title']} | {'yes' if x['in_pilot_registry'] else '**no**'} |"
              for x in relatives["relatives"]]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(L) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--truth", default=str(ROOT / "experiments/doctype_truth.yaml"))
    ap.add_argument("--subset", default=str(ROOT / "experiments/s1_grouping_subset.yaml"))
    ap.add_argument("--all", action="store_true", help="all 20 documents instead of the fixed 10-document subset")
    ap.add_argument("--registry", default=str(ROOT / "data/registry.jsonl"))
    ap.add_argument("--limit", type=int, default=None, help="classify at most N new documents in this invocation")
    ap.add_argument("--resume", action="store_true", help="continue an existing run (skip finished documents)")
    ap.add_argument("--dry-run", action="store_true", help="no LLM calls; check PDFs, texts, request sizes, quota")
    ap.add_argument("--relatives-only", action="store_true", help="only the live Catan relatives query + report")
    ap.add_argument("--reserve", type=int, default=TOKENS_PER_DOC, help="tokens that must fit in the daily quota")
    a = ap.parse_args(argv)

    out = Path(a.out)
    truth = load_truth(Path(a.truth))
    rules = yaml.safe_load(Path(a.subset).read_text(encoding="utf-8"))
    thr = float(rules["pass_threshold"])
    if not a.all:
        truth = select_subset(truth, rules)
    registry = load_registry(Path(a.registry))
    rpath = out / "results.jsonl"

    if a.relatives_only:
        out.mkdir(parents=True, exist_ok=True)
        rel = catan_relatives(registry)
        (out / "catan_relatives.json").write_text(json.dumps(rel, ensure_ascii=False, indent=1), encoding="utf-8")
        done = read_results(rpath)
        write_report(out, [done[t["id"]] for t in truth if t["id"] in done], len(truth), rel, thr)
        print(f"relatives: {len(rel['relatives'])} of {rel['total_results']}; report {REPORT}")
        return EXIT_OK

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool

    from rulesapp import models as m
    from rulesapp.config import get_settings
    from rulesapp.db import Base
    from rulesapp.games import classify as cl
    from ragrules.corpus import doc_type as dt
    from ragrules.llm.router import estimate_tokens

    data_dir = get_settings().DATA_DIR
    if a.dry_run:
        bad = 0
        for t in truth:
            e = registry.get(t["id"])
            pdf = data_dir / "pdfs" / f"{t['id']}.pdf"
            if e is None or not pdf.exists():
                print(f"MISSING {t['id']}")
                bad += 1
                continue
            doc = m.Document(id=t["id"], title=e["title"], source_url=None)
            pages = cl.first_pages_text(doc)
            joined = "\n\n".join(f"[Page {i + 1}]\n{p}" for i, p in enumerate(pages))
            msgs = dt._fit(lambda x: dt.step1_messages(e["title"], x), joined, dt.MCT_STEP1)
            tot = estimate_tokens(msgs) + dt.MCT_STEP1
            ok = tot <= dt.MAX_REQUEST and sum(len(p.strip()) for p in pages) >= cl.MIN_TEXT_CHARS
            bad += not ok
            print(f"{t['id']:45s} chars={sum(map(len, pages)):6d} est_request={tot:5d} {'OK' if ok else 'PROBLEM'}")
        done = read_results(rpath)
        todo = [t for t in truth if t["id"] not in done]
        print(f"dry-run: {len(truth)} documents, problems={bad}, model={cl.MODEL}; to classify: {len(todo)} "
              f"(~{len(todo) * TOKENS_PER_DOC} tokens vs daily quota 200000)")
        return EXIT_ERR if bad else EXIT_OK

    if rpath.exists() and rpath.read_text(encoding="utf-8").strip() and not a.resume:
        print(f"{rpath} already has results: pass --resume to continue", file=sys.stderr)
        return EXIT_ERR
    out.mkdir(parents=True, exist_ok=True)
    if not (out / "config.yaml").exists():
        from ragrules.runmeta import write_config
        write_config(out, {"stage": "S1.5b grouping check (no seed)", "model": cl.MODEL, "reasoning_effort": cl.EFFORT,
                           "truth": str(a.truth), "subset_rules": rules, "all": a.all, "documents": [t["id"] for t in truth], "fallbacks": "disabled",
                           "wrapper": "rulesapp.games.classify.classify_document", "n_pages": cl.N_PAGES},
                     extra_packages=["litellm", "pymupdf", "tiktoken"])

    from rulesapp.deps import make_router
    router = make_router()          # mode="system", real or fake per RULESAPP_LLM
    router.cfg["fallbacks"] = {}    # one model per run: quota -> stop, no silent substitution
    known = [i for i, e in registry.items() if e.get("group") == "main"]

    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    done = read_results(rpath)
    classified = 0
    stopped = False
    with Session(engine, expire_on_commit=False) as db:
        for t in truth:
            e = registry.get(t["id"])
            db.add(m.Document(id=t["id"], title=(e or {}).get("title") or t["id"], source_url=None))
        db.commit()
        for t in truth:
            if t["id"] in done and not done[t["id"]].get("error"):
                continue
            if a.limit is not None and classified >= a.limit:
                break
            if router._daily_exhausted(cl.MODEL, a.reserve):
                print(f"daily quota of {cl.MODEL} would be exceeded: stopping before {t['id']}")
                stopped = True
                break
            doc = db.get(m.Document, t["id"])
            c = cl.classify_document(db, doc, router, known_ids=known)
            if c.quota:
                print(f"quota/limit reached at {t['id']}: {c.error}")
                stopped = True
                break
            row = score(t, c)
            done[t["id"]] = row
            classified += 1
            # rewrite the whole file: a document retried after an error replaces its old row
            rpath.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in done.values()), encoding="utf-8")
            print(f"{t['id']}: {row['kind']} (truth {t['kind']}), base {row['pred_base']} (truth {t.get('base')})", flush=True)

    rows = [done[t["id"]] for t in truth if t["id"] in done]
    rel_path = out / "catan_relatives.json"
    rel = json.loads(rel_path.read_text(encoding="utf-8")) if rel_path.exists() else None
    (out / "summary.md").write_text("# S1.5b grouping check\n\n" + "\n".join(summary_lines(rows, len(truth))) + "\n",
                                    encoding="utf-8")
    write_report(out, rows, len(truth), rel, thr)
    print(f"classified now: {classified}; total {len(rows)}/{len(truth)}; report {REPORT}")
    if stopped:
        return EXIT_QUOTA
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
