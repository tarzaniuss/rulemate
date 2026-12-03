"""T4.2b: repeat the P4 probes that failed or were inconclusive in the first run (runs/2026-10-08_limits).

python scripts/measure_limits_retry.py --stage cache|gemini|gemini429|sweep [--max-requests N]
All calls go through the router (transport = router's own _default_transport, wrapped only to keep the raw
provider usage object, which holds prompt_tokens_details.cached_tokens / thinking tokens).
Stages (every record gets attempt=2; resumable, finished keys are skipped):
  cache      2 Groq models x 2 requests with a shared >=1600-token prefix, back to back.
  gemini     1 request on GEMINI_NEW (rag_answer-sized), 1 on gemini-2.5-flash (still available?),
             3 judge-type requests (thinking tokens), 1 judge with reasoning_effort=medium, 1 judge on GEMINI_BIG.
  gemini429  up to 20 rapid tiny requests on GEMINI_NEW without router throttling/retries, to the first 429.
  sweep      block_typing (medium) at max_completion_tokens 1200 then 1800, 3 docs each (1800 only if 1200
             truncates), plus rag_answer (medium) at 1600. Chosen settings are copied into section "ops".
Results hold token counts and short answer heads only (no rule text).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.llm import router as R  # noqa: E402
from ragrules.llm.probe import (BUILDERS, fit, is_truncated, last_ledger_headers, load_doc, make_router,  # noqa: E402
                                pick_docs, shared_prefix_messages)
from ragrules.llm.router import estimate_tokens  # noqa: E402

OUT = ROOT / "runs/2026-10-08_limits"
GROQ_BIG, GROQ_SMALL = "openai/gpt-oss-120b", "openai/gpt-oss-20b"
GEMINI_NEW = "gemini-3.5-flash-lite"
GEMINI_OLD = "gemini-2.5-flash"      # 404 for new users (checked)
GEMINI_BIG = "gemini-3.8-flash"
LAST: dict = {}


def raw_transport(provider, model, messages, mct, temperature, effort, rf):
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    cfg = R.yaml.safe_load(R.DEFAULT_LIMITS.read_text(encoding="utf-8"))
    key = os.environ.get(cfg["providers"][provider]["api_key_env"])
    r = R._default_transport(provider, model, messages, mct, temperature, effort, rf, key)
    LAST["usage"] = r.usage_raw
    return r


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", required=True, choices=["cache", "gemini", "gemini429", "sweep"])
    ap.add_argument("--max-requests", type=int, default=40)
    a = ap.parse_args(argv)
    res_path = OUT / "results.jsonl"
    done = {}
    for line in res_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            done[d["key"]] = d
    left = [a.max_requests]

    def write(rec):
        rec["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        rec["attempt"] = 2
        with res_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        done[rec["key"]] = rec

    router, waits, _ = make_router(False, no_fallback=True, max_retries=2)
    router.transport = raw_transport

    def call(key, section, operation, model, messages, mct, effort=None, **extra):
        if key in done:
            return done[key]
        if left[0] < 1:
            print("[stop] budget", key)
            return None
        left[0] -= 1
        LAST.clear()
        w0, t0 = len(waits.waits), time.monotonic()
        rec = {"key": key, "section": section, "operation": operation, "model": model, "effort": effort,
               "est_tokens": estimate_tokens(messages), "max_completion_tokens": mct, **extra}
        try:
            r = router.complete(model, messages, mct, operation=f"p4b_{operation}", reasoning_effort=effort,
                                use_cache=False)
            rec.update(status="ok", provider=r.provider, prompt_tokens=r.prompt_tokens,
                       completion_tokens=r.completion_tokens, reasoning_tokens=r.reasoning_tokens,
                       cached_tokens=r.cached_tokens, latency_s=round(r.latency_s, 3),
                       finish_reason=r.finish_reason, usage_raw=LAST.get("usage"),
                       answer_head=r.text[:160], headers=last_ledger_headers(router.ledger_path))
        except Exception as e:  # noqa: BLE001
            led = json.loads(router.ledger_path.read_text(encoding="utf-8").splitlines()[-1])
            rec.update(status="error", error_type=type(e).__name__, http_status=led.get("http_status"),
                       error=str(led.get("error") or e)[:900], latency_s=round(time.monotonic() - t0, 3),
                       headers=last_ledger_headers(router.ledger_path))
        rec["router_waits_s"] = round(sum(waits.waits[w0:]), 2)
        write(rec)
        print(rec["key"], rec["status"], {k: rec.get(k) for k in
              ("prompt_tokens", "completion_tokens", "reasoning_tokens", "cached_tokens", "finish_reason",
               "http_status", "router_waits_s", "latency_s")})
        return rec

    docs = pick_docs()
    data = {d: load_doc(d) for d in docs}
    if a.stage == "cache":
        _, chunks = data[docs[0]]
        for model in (GROQ_BIG, GROQ_SMALL):
            for i, q in enumerate(["What is the goal of the game?", "How does a turn end?", "Who goes first?"][:3 if model == GROQ_SMALL else 2]):
                msgs = shared_prefix_messages(chunks, q, min_tokens=1600)
                call(f"cache2/{model}/{i}", "cache", "prompt_cache", model, msgs, 150, "low", doc_id=docs[0])
    elif a.stage == "gemini":
        blocks, chunks = data[docs[0]]
        make, mct = BUILDERS["rag_answer"](blocks, chunks, 0)
        msgs, _ = fit(make, mct)
        call("gemini2/new_one", "gemini", "rag_answer", GEMINI_NEW, msgs, mct, None, doc_id=docs[0])
        call("gemini2/old_one", "gemini", "rag_answer", GEMINI_OLD, msgs, mct, None, doc_id=docs[0])
        for k in range(3):
            make, _ = BUILDERS["judge"](blocks, chunks, k)
            msgs, _ = fit(make, 1000)
            call(f"gemini2/judge/{k}", "gemini", "judge", GEMINI_NEW, msgs, 1000, None, doc_id=docs[0])
        make, _ = BUILDERS["judge"](blocks, chunks, 3)
        msgs, _ = fit(make, 1000)
        call("gemini2/judge_medium", "gemini", "judge", GEMINI_NEW, msgs, 1000, "medium", doc_id=docs[0])
        call("gemini2/judge_big", "gemini", "judge", GEMINI_BIG, msgs, 1000, None, doc_id=docs[0])
    elif a.stage == "gemini429":
        if "gemini2/probe429b" not in done:
            probe_429(write, left)
    else:
        sweep(call, data, docs, write, done)
    print("requests left in budget:", left[0])
    return 0


def probe_429(write, left):
    """Rapid tiny requests, no router throttling (rpm/tpm off), no retries, no fallback."""
    r, _, _ = make_router(False, no_fallback=True, max_retries=0, unlimited_rate=True)
    r.transport = raw_transport
    t0 = time.monotonic()
    first, n, oks, statuses = None, 0, 0, []
    for i in range(20):
        if left[0] < 1:
            break
        left[0] -= 1
        n += 1
        LAST.clear()
        try:
            r.complete(GEMINI_NEW, [{"role": "user", "content": f"Reply with the number {i}."}], 64,
                       operation="p4b_gemini_429", use_cache=False)
            oks += 1
            statuses.append(200)
        except Exception as e:  # noqa: BLE001
            led = json.loads(r.ledger_path.read_text(encoding="utf-8").splitlines()[-1])
            st = led.get("http_status")
            statuses.append(st)
            if st == 429 or st not in (503, 500):   # 503 "high demand" is not a quota error: keep going
                first = {"at_request": n, "http_status": st, "error_type": type(e).__name__,
                         "error": str(led.get("error") or e)[:1200],
                         "headers": last_ledger_headers(r.ledger_path)}
                break
    write({"key": "gemini2/probe429b", "section": "gemini", "operation": "probe_429", "model": GEMINI_NEW,
           "status": "got_429" if first and first["http_status"] == 429 else ("error" if first else "no_429"),
           "requests_sent": n, "ok_before_error": oks, "statuses": statuses,
           "elapsed_s": round(time.monotonic() - t0, 2), "first_error": first})


def sweep(call, data, docs, write, done):
    def run(op, mct, effort, n=3):
        out = []
        for k in range(n):
            blocks, chunks = data[docs[k % len(docs)]]
            make, _ = BUILDERS[op](blocks, chunks, k)
            msgs, _ = fit(make, mct)
            out.append(call(f"sweep/{op}/{effort}/{mct}/{k}", "sweep", op, GROQ_BIG, msgs, mct, effort,
                            doc_id=docs[k % len(docs)]))
        return [x for x in out if x and x.get("status") == "ok"]

    chosen = {}
    for op, steps in (("block_typing", (1200, 1800)), ("rag_answer", (1600,))):
        for mct in steps:
            rs = run(op, mct, "medium")
            chosen[op] = (mct, rs)
            if rs and not any(is_truncated(x) for x in rs):
                break
    for op, (mct, rs) in chosen.items():
        for x in rs:  # copy into the final table, no new requests
            c = {k: v for k, v in x.items() if k not in ("created_at", "attempt")}
            c.update(key=f"ops/{op}/{GROQ_BIG}/medium/{x['doc_id']}#a2", section="ops")
            if c["key"] not in done:
                write(c)


if __name__ == "__main__":
    sys.exit(main())
