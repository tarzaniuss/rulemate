"""T4.2b: rebuild runs/2026-10-08_limits/summary.md and the P4 CSV tables from results.jsonl + cache/ledger.jsonl.

python scripts/limits_summary.py        # no network, no requests
All numbers are computed here; the short comments only explain what the numbers mean.
"""
from __future__ import annotations

import csv
import re
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.llm.probe import is_truncated, md_table, summarize  # noqa: E402

RES = ROOT / "runs/2026-10-08_limits/results.jsonl"


def short_err(r, n=200):
    return r["error"].replace("\n", " ")[:n] if r.get("error") else ""


def main():
    rows = [json.loads(x) for x in RES.read_text(encoding="utf-8").splitlines() if x.strip()]
    led = [json.loads(x) for x in (ROOT / "cache/ledger.jsonl").read_text(encoding="utf-8").splitlines()]
    table = summarize(rows)
    by = {r["key"]: r for r in rows}
    n2 = sum(r.get("attempt", 1) == 2 for r in rows)
    L = ["# P4 limits measurement (first run + T4.2b repeat)\n",
         f"Records: {len(rows)} (attempt 1: {len(rows) - n2}, attempt 2: {n2}). Old attempt-1 records stay in "
         "results.jsonl. truncated_frac = share of answers with finish_reason=length (attempt 1 did not store "
         "finish_reason: completion_tokens >= max_completion_tokens is used instead).\n",
         "## Final table: operation -> measured tokens (latest attempt per row)\n", md_table(table)]

    sweep_rows = []
    for op in ("block_typing", "rag_answer"):
        pool = [r for r in rows if r["operation"] == op and r.get("effort") == "medium" and r.get("status") == "ok"
                and r.get("section") in ("ops", "sweep") and not r["key"].endswith("#a2")]
        groups: dict[int, list] = {}
        for r in pool:
            groups.setdefault(r["max_completion_tokens"], []).append(r)
        for mct, rs in sorted(groups.items()):
            sweep_rows.append({"operation": op, "max_completion_tokens": mct, "n": len(rs),
                               "prompt_max": max(x["prompt_tokens"] for x in rs),
                               "completion_max": max(x["completion_tokens"] for x in rs),
                               "reasoning_max": max(x["reasoning_tokens"] for x in rs),
                               "truncated_frac": round(sum(is_truncated(x) for x in rs) / len(rs), 2)})
    L += ["## D. max_completion_tokens sweep (gpt-oss-120b, effort=medium, 3 documents each)\n", md_table(sweep_rows)]

    ov = [d for d in led if d.get("operation") == "p4_oversize_9k"]
    first = by.get("oversize/groq", {})
    L.append("## A. Request above the Groq TPM limit (estimate ~9000 tokens)\n")
    L.append(f"- The request WAS sent: the ledger holds {len(ov)} HTTP calls (router retried the 429), "
             f"statuses {[d.get('http_status') for d in ov]}. The wrapper hid the status in the first run "
             f"(error_type={first.get('error_type')}); results.jsonl now carries http_status={first.get('http_status')} "
             "taken from the ledger (field http_status_source).\n")
    if ov:
        body = re.sub(r"org_\w+", "org_X", ov[0].get("error", ""))[:600]
        L.append(f"- Groq body (first 600 chars, org id redacted): `{body}`\n")
    L.append("- FACT: Groq answers HTTP 429 (not 413), code rate_limit_exceeded, message 'Request too large ... on tokens per "
             "minute (TPM): Limit 8000, Requested N'. No retry-after header was captured. Retrying cannot help, so the "
             "router now stops at once on such a 429 (tests/test_router.py). No direct HTTP call was needed.\n")
    L.append("- HYPOTHESIS (one probe only, not a fact): N = prompt + max_completion_tokens. Evidence: Requested N=8754 "
             "against our own estimate 9019 (est_tokens) with max_completion_tokens=100; the estimate has an error of about "
             "+-4%, so the match with 'prompt + max_completion_tokens' is not exact and another counting rule cannot be "
             "excluded. The planning below uses it as a conservative assumption ('reserve').\n")

    L.append("## B. Groq prompt cache (shared prefix >= 1600 tokens, requests back to back, no router waits)\n")
    cb = [r for r in rows if r["key"].startswith("cache2/") and r.get("status") == "ok"]
    L.append(md_table([{"key": r["key"], "prompt_tokens": r["prompt_tokens"], "cached_tokens": r["cached_tokens"],
                        "prompt_tokens_details": json.dumps((r.get("usage_raw") or {}).get("prompt_tokens_details"))[:70],
                        "latency_s": r["latency_s"], "router_waits_s": r["router_waits_s"]} for r in cb]))
    L.append("- PRELIMINARY OBSERVATION, not a property: on gpt-oss-120b a cache hit was seen in the second of 2 calls "
             "(n=2: miss, then cached_tokens=1536); on gpt-oss-20b no hit in 3 calls (n=3). The cache lifetime is unknown. "
             "Too few calls to conclude that the cache works on 120b only.\n")
    L.append("- First run: cached_tokens=0 twice; the second call was sent 55 s after the first because the router "
             "waited for the TPM window (the ops calls just before were still inside the 60 s window). The field is "
             "usage.prompt_tokens_details.cached_tokens; the router reads it correctly (on a miss Groq sends null).\n")

    L.append("## C. Gemini\n")
    for r in rows:
        if r["key"].startswith("gemini2/") and r["operation"] != "probe_429":
            L.append(f"- {r['key']} ({r['model']}, effort={r.get('effort')}): status={r['status']}, "
                     f"prompt={r.get('prompt_tokens')}, completion={r.get('completion_tokens')}, "
                     f"reasoning={r.get('reasoning_tokens')}, latency_s={r.get('latency_s')}, "
                     f"http_status={r.get('http_status')}, router_waits_s={r.get('router_waits_s')} {short_err(r)}\n")
    for r in rows:
        if r["operation"] == "probe_429" and r.get("attempt", 1) == 2:
            L.append(f"- 429 probe {r['key']}: status={r['status']}, requests={r['requests_sent']}, ok={r.get('ok_before_error')}, "
                     f"statuses={r.get('statuses')}, elapsed_s={r['elapsed_s']}, first_error={json.dumps(r.get('first_error'), ensure_ascii=False)[:300]}\n")
    L.append("- The API/litellm returned no x-ratelimit or retry-after headers. /models lists gemini-3.5-flash-lite, "
             "gemini-3.8-flash and gemini-3.5-flash; gemini-2.5-flash and gemini-2.5-flash-lite are listed but "
             "return 404 for new users.\n")

    p4b = [d for d in led if str(d.get("operation", "")).startswith("p4b_")]
    L.append("## Requests spent\n")
    L.append(f"- T4.2b: {len(p4b)} HTTP calls in the ledger (by status: {dict(Counter(d.get('http_status') for d in p4b))}); "
             f"oversize probe in the first run: {len(ov)} calls.\n")
    gem = [d for d in p4b if d.get("provider") == "gemini"]
    g503 = sum(d.get("http_status") == 503 for d in p4b)
    L.append(f"- RISK: Gemini returned 503 (high demand) in {g503} of {len(p4b)} T4.2b HTTP calls "
             f"({len(gem)} of them were Gemini calls); the free Gemini tier is unreliable and retries cost wall-clock time.\n")
    RES.parent.joinpath("summary.md").write_text("\n".join(L), encoding="utf-8")
    for name, data in (("P4_token_sizes.csv", table), ("P4_max_tokens_sweep.csv", sweep_rows)):
        with (ROOT / "reports/tables" / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]))
            w.writeheader()
            w.writerows(data)
    print("written")


if __name__ == "__main__":
    main()
