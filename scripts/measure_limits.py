"""P4: measure real token sizes per request type, Groq/Gemini limit behaviour. All calls via the router.

python scripts/measure_limits.py --dry-run                       # fake provider, no network
python scripts/measure_limits.py [--only ops|oversize|cache|gemini] [--probe-oversize] [--probe-429]
    [--max-requests 60] [--models openai/gpt-oss-120b] [--efforts low,medium] [--reps 3]
Sections: ops (7 request types x models x efforts x reps), cache (Groq prompt cache, 2 requests),
gemini (1 request + headers; with --probe-429 up to 20 rapid requests to the first 429),
oversize (ONLY with --probe-oversize: one ~9000-token Groq request with allow_oversize=True).
Resumable: results.jsonl in --out holds one record per measurement; finished keys are skipped.
Results hold only token counts, ids, short answers (no rule text).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.llm.probe import (BUILDERS, FakeTransport, fit, last_ledger_headers, load_doc, make_router,  # noqa: E402
                                md_table, oversize_messages, pick_docs, shared_prefix_messages, summarize)
from ragrules.llm.router import estimate_tokens  # noqa: E402

OUT_DEFAULT = "runs/2026-10-08_limits"
GROQ_BIG = "openai/gpt-oss-120b"
GEMINI = "gemini-3.5-flash-lite"   # 2.5-flash-lite gives 404 for new users (T4.2b)
SECTIONS = ["ops", "cache", "gemini", "oversize"]


class Budget:
    def __init__(self, n):
        self.left = n

    def take(self, k=1):
        if self.left < k:
            return False
        self.left -= k
        return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="fake provider, nothing goes to the network")
    ap.add_argument("--only", choices=SECTIONS)
    ap.add_argument("--max-requests", type=int, default=60, help="ceiling on real requests in this invocation")
    ap.add_argument("--probe-oversize", action="store_true", help="enable the ~9000-token Groq probe")
    ap.add_argument("--probe-429", action="store_true", help="Gemini: rapid requests to the first 429 (<=20)")
    ap.add_argument("--models", default=GROQ_BIG, help="comma list for ops section")
    ap.add_argument("--efforts", default="low,medium")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)

    out = Path(a.out or (OUT_DEFAULT if not a.dry_run else str(ROOT / "runs" / "_dryrun_limits")))
    if a.dry_run and not a.out:
        import tempfile
        out = Path(tempfile.mkdtemp(prefix="p4dry_out_"))
    out.mkdir(parents=True, exist_ok=True)
    res_path = out / "results.jsonl"
    done = {}
    if res_path.exists():
        for line in res_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                done[d["key"]] = d
    budget = Budget(a.max_requests)
    sections = [a.only] if a.only else ["ops", "cache", "gemini"] + (["oversize"] if a.probe_oversize else [])
    if "oversize" in sections and not a.probe_oversize:
        print("section oversize needs --probe-oversize; skipping")
        sections.remove("oversize")

    from ragrules.runmeta import write_config
    write_config(out, {"task": "P4 measure_limits", "dry_run": a.dry_run, "sections": sections,
                       "models": a.models, "efforts": a.efforts, "reps": a.reps,
                       "max_requests": a.max_requests, "probe_oversize": a.probe_oversize,
                       "probe_429": a.probe_429}, seed=None)

    ledger = out / "ledger.jsonl" if a.dry_run else None
    router, waits, transport = make_router(a.dry_run, no_fallback=True, max_retries=2,
                                           cache_dir=(out / "cache") if a.dry_run else None,
                                           ledger_path=ledger, transport=FakeTransport() if a.dry_run else None)
    ledger_path = router.ledger_path
    docs = pick_docs()
    data = {d: load_doc(d) for d in docs}

    def write(rec):
        rec["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        with res_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        done[rec["key"]] = rec

    def call(key, section, operation, model, messages, mct, effort=None, rf=None, **extra):
        """One measured request. Returns record or None if skipped / budget out."""
        kw = extra.pop("_kw", {})
        if key in done:
            return None
        if not budget.take():
            print(f"[stop] --max-requests reached before {key}")
            return None
        est = estimate_tokens(messages)
        w0 = len(waits.waits)
        t0 = time.monotonic()
        rec = {"key": key, "section": section, "operation": operation, "model": model, "effort": effort,
               "est_tokens": est, "max_completion_tokens": mct, **extra}
        try:
            r = router.complete(model, messages, mct, operation=f"p4_{operation}", reasoning_effort=effort,
                                response_format=rf, use_cache=False, **kw)
            rec.update(status="ok", provider=r.provider, model=r.model, prompt_tokens=r.prompt_tokens,
                       completion_tokens=r.completion_tokens, reasoning_tokens=r.reasoning_tokens,
                       cached_tokens=r.cached_tokens, latency_s=round(r.latency_s, 3),
                       answer_head=r.text[:160], headers=last_ledger_headers(ledger_path))
        except Exception as e:  # noqa: BLE001 - measurement records every failure
            rec.update(status="error", error_type=type(e).__name__, http_status=getattr(e, "status", None),
                       error=str(e)[:700], latency_s=round(time.monotonic() - t0, 3),
                       headers=last_ledger_headers(ledger_path))
        rec["router_waits_s"] = round(sum(waits.waits[w0:]), 2)
        write(rec)
        return rec

    # 1. ops
    if "ops" in sections:
        models = [m for m in a.models.split(",") if m]
        efforts = [e for e in a.efforts.split(",") if e]
        for op, builder in BUILDERS.items():
            for model in models:
                effs = efforts if "gpt-oss" in model else [None]
                for eff in effs:
                    for k in range(a.reps):
                        blocks, chunks = data[docs[k % len(docs)]]
                        make, mct = builder(blocks, chunks, k)
                        msgs, est = fit(make, mct)
                        call(f"ops/{op}/{model}/{eff}/{k}", "ops", op, model, msgs, mct, eff,
                             doc_id=docs[k % len(docs)])
    # 3. prompt cache
    if "cache" in sections:
        _, chunks = data[docs[0]]
        for i, q in enumerate(["What is the goal of the game?", "How does a turn end?"]):
            msgs = shared_prefix_messages(chunks, q)
            call(f"cache/{i}", "cache", "prompt_cache", GROQ_BIG, msgs, 150, "low", doc_id=docs[0])
    # 4. gemini
    if "gemini" in sections:
        blocks, chunks = data[docs[0]]
        make, mct = BUILDERS["rag_answer"](blocks, chunks, 0)
        msgs, _ = fit(make, mct)
        call("gemini/one", "gemini", "rag_answer", GEMINI, msgs, mct, None, doc_id=docs[0])
        if a.probe_429 and "gemini/probe429" not in done:
            probe_429(a, out, write, budget, data, docs, ledger_path)
    # 2. oversize
    if "oversize" in sections:
        _, chunks = data[docs[0]]
        msgs = oversize_messages(chunks, 9000)
        call("oversize/groq", "oversize", "oversize_9k", GROQ_BIG, msgs, 100, "low", doc_id=docs[0],
             _kw={"allow_oversize": True})

    rows = list(done.values())
    write_summary(out, rows, a.dry_run)
    print(f"done; out={out}; real requests left in budget: {budget.left}")
    return 0


def probe_429(a, out, write, budget, data, docs, ledger_path):
    """Rapid tiny Gemini requests with no router throttling and no retries/fallback, to the first 429."""
    r, waits, _ = make_router(a.dry_run, no_fallback=True, max_retries=0, unlimited_rate=True,
                              cache_dir=(out / "cache") if a.dry_run else None,
                              ledger_path=ledger_path if a.dry_run else None,
                              transport=FakeTransport(rate_limit_after={GEMINI: 12}) if a.dry_run else None)
    t0 = time.monotonic()
    first = None
    n = 0
    for i in range(20):
        if not budget.take():
            break
        n += 1
        try:
            r.complete(GEMINI, [{"role": "user", "content": f"Reply with the number {i}."}], 16,
                       operation="p4_gemini_429", use_cache=False)
        except Exception as e:  # noqa: BLE001
            # router hides the status inside _Exhausted when retries=0; the ledger keeps status + body
            led = json.loads(r.ledger_path.read_text(encoding="utf-8").splitlines()[-1])
            first = {"at_request": n, "http_status": led.get("http_status") or getattr(e, "status", None),
                     "error_type": type(e).__name__, "error": str(led.get("error") or e)[:900],
                     "headers": last_ledger_headers(r.ledger_path)}
            break
    write({"key": "gemini/probe429", "section": "gemini", "operation": "probe_429", "model": GEMINI,
           "status": "got_429" if first and first["http_status"] == 429 else ("error" if first else "no_429"),
           "requests_sent": n, "elapsed_s": round(time.monotonic() - t0, 2), "first_error": first})


def write_summary(out: Path, rows: list[dict], dry: bool = False):
    table = summarize(rows)
    L = ["# P4 limits measurement\n", f"Records: {len(rows)} (ok: {sum(r.get('status') == 'ok' for r in rows)}).\n",
         "## Operation -> measured tokens (successful requests; plan_estimate = old the research plan estimate)\n",
         md_table(table)]
    others = [r for r in rows if r.get("section") != "ops"]
    L.append("## Probes\n")
    for r in others:
        if r["operation"] == "probe_429":
            L.append(f"- gemini 429 probe: {r['status']}; requests sent {r['requests_sent']}; "
                     f"first error: {json.dumps(r.get('first_error'), ensure_ascii=False)[:600]}\n")
        else:
            keys = ("status", "est_tokens", "prompt_tokens", "completion_tokens", "reasoning_tokens",
                    "cached_tokens", "latency_s", "http_status", "error_type", "router_waits_s")
            L.append(f"- {r['key']} ({r['model']}): " + ", ".join(f"{k}={r[k]}" for k in keys if k in r) +
                     (f"; error={r['error'][:300]}" if r.get("error") else "") +
                     (f"; headers={r['headers']}" if r.get("headers") else "") + "\n")
    errs = [r for r in rows if r.get("section") == "ops" and r.get("status") != "ok"]
    if errs:
        L.append(f"\n## Failed ops requests: {len(errs)}\n")
        L += [f"- {r['key']}: {r.get('error_type')} {r.get('http_status')}\n" for r in errs[:15]]
    (out / "summary.md").write_text("\n".join(L), encoding="utf-8")
    if table:
        tdir = ROOT / "reports" / "tables"
        target = (out / "p4_limits.csv")
        if not dry:
            tdir.mkdir(parents=True, exist_ok=True)
            target = tdir / "P4_token_sizes.csv"
        with target.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(table[0]))
            w.writeheader()
            w.writerows(table)


if __name__ == "__main__":
    sys.exit(main())
