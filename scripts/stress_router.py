"""P4 stress test: N sequential RAG-type answer requests through the router (default 60, <=1500 tokens each).

python scripts/stress_router.py --dry-run
python scripts/stress_router.py [--n 60] [--model openai/gpt-oss-20b] [--out runs/2026-10-08_stress]
Counts: unhandled errors (exceptions escaping router.complete), 429s (from ledger), router waits,
provider switches (fallback_from). Not resumable on purpose: the stress test is one continuous run.
Results hold only token counts and short answers.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.llm.probe import FakeTransport, fit, load_doc, make_router, pick_docs, truncate_tokens  # noqa: E402

QUESTIONS = ["What can a player do on their turn?", "Are there any exceptions to the main rule?",
             "How is the game set up?", "When does the game end?", "How is scoring done?",
             "What happens when a component runs out?"]


def build(chunks, i):
    sel = [chunks[(i * 3 + j) % len(chunks)] for j in range(3)]

    def make(s):
        ctx = "\n\n".join(f"[{n + 1}] {truncate_tokens(c.text, int(350 * s))}" for n, c in enumerate(sel))
        return [{"role": "system", "content": "Answer briefly using ONLY the fragments; cite numbers."},
                {"role": "user", "content": f"Fragments:\n{ctx}\n\nQuestion ({i}): {QUESTIONS[i % len(QUESTIONS)]}"}]
    return fit(make, 300, limit=1500)[0]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--model", default="openai/gpt-oss-20b")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    out = Path(a.out) if a.out else (Path(tempfile.mkdtemp(prefix="p4dry_stress_")) if a.dry_run
                                      else ROOT / "runs" / "2026-10-08_stress")
    out.mkdir(parents=True, exist_ok=True)
    from ragrules.runmeta import write_config
    write_config(out, {"task": "P4 stress_router", "dry_run": a.dry_run, "n": a.n, "model": a.model})

    router, waits, _ = make_router(a.dry_run, cache_dir=(out / "cache") if a.dry_run else None,
                                   ledger_path=(out / "ledger.jsonl") if a.dry_run else None,
                                   transport=FakeTransport(fail_every=17) if a.dry_run else None)
    ledger = router.ledger_path
    start_lines = len(ledger.read_text(encoding="utf-8").splitlines()) if ledger.exists() else 0
    docs = pick_docs()
    chunks = [c for d in docs for c in load_doc(d)[1]]
    unhandled, switched, rows = 0, 0, []
    res = out / "results.jsonl"
    res.write_text("", encoding="utf-8")
    for i in range(a.n):
        msgs = build(chunks, i)
        t0 = time.monotonic()
        rec = {"i": i}
        try:
            r = router.complete(a.model, msgs, 300, operation="p4_stress", reasoning_effort="low", use_cache=False)
            rec.update(status="ok", model=r.model, provider=r.provider, fallback_from=r.fallback_from,
                       prompt_tokens=r.prompt_tokens, completion_tokens=r.completion_tokens,
                       reasoning_tokens=r.reasoning_tokens, latency_s=round(r.latency_s, 3),
                       answer_head=r.text[:120])
            switched += r.fallback_from is not None
        except Exception as e:  # noqa: BLE001
            unhandled += 1
            rec.update(status="error", error_type=type(e).__name__, error=str(e)[:300],
                       latency_s=round(time.monotonic() - t0, 3))
        rows.append(rec)
        with res.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    led = [json.loads(x) for x in ledger.read_text(encoding="utf-8").splitlines()[start_lines:]]
    n429 = sum(1 for x in led if x.get("http_status") == 429)
    other_err = sum(1 for x in led if x.get("error") and x.get("http_status") != 429)
    ok = [r for r in rows if r["status"] == "ok"]
    pt = sum(r["prompt_tokens"] + r["completion_tokens"] for r in ok)
    elapsed_wait = round(waits.total, 1)
    lines = ["# P4 stress test (router)\n", f"- model: {a.model}; dry_run: {a.dry_run}; requests: {a.n}",
             f"- ok: {len(ok)}; unhandled errors (exceptions): {unhandled}",
             f"- HTTP 429 seen in ledger: {n429}; other ledger errors: {other_err}",
             f"- router waits: {len(waits.waits)} (total {elapsed_wait} s)",
             f"- provider switches (fallback_from set): {switched}",
             f"- tokens (prompt+completion): {pt}",
             f"- latency mean/max, s: {round(sum(r['latency_s'] for r in ok) / max(len(ok), 1), 2)} / "
             f"{max((r['latency_s'] for r in ok), default=0)}"]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if unhandled == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
