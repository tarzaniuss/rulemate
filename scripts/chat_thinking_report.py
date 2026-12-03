"""Report + blind pairs of the chat-thinking experiment (experiments/chat_thinking.yaml). No LLM calls (bge-m3 + DB only).

  python scripts/chat_thinking_report.py --date 2026-11-17
Reads runs/<date>_demo_think_{T0,T1}_{R1,R2}. Writes reports/system/chat_thinking.md, annotations/chat_thinking_pairs.md (blind,
random order, ids R1:qd_x / R2:qd_x, identical pairs omitted = ties) and annotations/chat_thinking_key.json."""
from __future__ import annotations

import argparse
import json
import random
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend"), str(ROOT / "scripts")]
import answer_critic_report as acr  # noqa: E402


def answer_calls(r):
    return [c for c in r.get("ledger_calls") or [] if c["operation"] == "app_answer" and not c.get("from_cache")]


def stats(rows):
    n = len(rows)
    calls = [c for r in rows for c in answer_calls(r)]
    lat = [(r.get("timings") or {}).get("total_s") or r.get("latency_s") or 0 for r in rows]
    return {
        "n": n, "latency_median_s": round(st.median(lat), 2), "latency_mean_s": round(sum(lat) / n, 2),
        "answer_requests": len(calls), "answer_requests_per_q": round(len(calls) / n, 2),
        "completion_tokens_mean": round(sum((c["completion_tokens"] or 0) for c in calls) / n),
        "reasoning_tokens_mean": round(sum(c["reasoning_tokens"] or 0 for c in calls) / n),
        "reasoning_tokens_max": max([c["reasoning_tokens"] or 0 for c in calls] or [0]),
        "finish_length": sum(c.get("finish_reason") == "length" for c in calls),
        "fallback_used": sum(bool(r.get("fallback_used")) for r in rows),
        "models": sorted({r.get("model") for r in rows}),
        "refusals": sum(bool(r.get("refusal")) for r in rows),
        "anomalies": sum(bool(acr.anomalies(r)) for r in rows),
        "numbers_not_in_sources": sum(bool(r.get("numbers_not_in_sources")) for r in rows),
        "answer_chars_mean": round(sum(len(r["answer"]) for r in rows) / n),
        "citations_mean": round(sum(len(r["citations"]) for r in rows) / n, 2),
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    a = ap.parse_args(argv)
    names = [f"{v}_{r}" for r in ("R1", "R2") for v in ("T0", "T1")]
    runs = {n: {r["id"]: r for r in acr.load(ROOT / "runs" / f"{a.date}_demo_think_{n}") if not r.get("error")} for n in names}
    rng = random.Random(acr.SEED)
    key, blocks, ties = {}, [], 0
    for rep in ("R1", "R2"):
        t0, t1 = runs[f"T0_{rep}"], runs[f"T1_{rep}"]
        for qid in [i for i in t0 if i in t1]:
            pid = f"{rep}:{qid}"
            if acr.norm(t0[qid]["answer"]) == acr.norm(t1[qid]["answer"]):
                ties += 1
                key[pid] = {"identical": True}
                continue
            swap = rng.random() < 0.5
            f, s = ("T1", "T0") if swap else ("T0", "T1")
            key[pid] = {"X": f, "Y": s, "identical": False}
            blocks.append((pid, t0[qid]["question"], runs[f"{f}_{rep}"][qid]["answer"], runs[f"{s}_{rep}"][qid]["answer"], t0[qid]["game"]))
    rng.shuffle(blocks)
    L = ["# Blind pairs: chat thinking", "",
         "For each pair: which answer is better for the asker (correct, direct, complete, clear)? Verdict per pair: X / Y / tie. "
         "Key: annotations/chat_thinking_key.json (do not open before judging). Pair id = repeat:question; the two answers are "
         "independent generations of the same context. Identical pairs are not shown.", ""]
    for pid, q, x, y, game in blocks:
        L += [f"## {pid} ({game})", "", f"**Question:** {q}", "", "**Answer X**", "", x.strip(), "", "**Answer Y**", "", y.strip(), "", "---", ""]
    (ROOT / "annotations/chat_thinking_pairs.md").write_text("\n".join(L), encoding="utf-8")
    (ROOT / "annotations/chat_thinking_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")

    S = {n: stats(list(r.values())) for n, r in runs.items()}
    fr = acr.fact_recall({n: list(r.values()) for n, r in runs.items()})
    thr = fr.pop("_threshold")[0]
    rows = [("questions answered", "n"), ("median total latency, s", "latency_median_s"), ("mean total latency, s", "latency_mean_s"),
            ("answer requests (provider calls, incl. retries)", "answer_requests"), ("answer requests per question", "answer_requests_per_q"),
            ("mean completion tokens (incl. reasoning) per question", "completion_tokens_mean"),
            ("mean reasoning tokens per question", "reasoning_tokens_mean"), ("max reasoning tokens in one call", "reasoning_tokens_max"),
            ("calls cut by max tokens (finish=length)", "finish_length"), ("fallback model used", "fallback_used"), ("models", "models"),
            ("refusals", "refusals"), ("anomalies (lang/foreign/truncation/parse)", "anomalies"),
            ("answers with numbers not in sources", "numbers_not_in_sources"), ("mean answer length, chars", "answer_chars_mean"),
            ("mean citations", "citations_mean")]
    out = ["# Chat thinking: automatic numbers", "",
           f"Protocol: experiments/chat_thinking.yaml. Runs: " + ", ".join(f"{n} = `runs/{a.date}_demo_think_{n}`" for n in names) + ".", "",
           "T0 = current (no reasoning); T1 = reasoning_effort low on the chat answer call. The blind judgement (primary metric) is in "
           f"annotations/chat_thinking_pairs.md (key: annotations/chat_thinking_key.json). Identical pairs (ties, not shown): {ties}.", "",
           "| metric | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for lab, k in rows:
        out.append(f"| {lab} | " + " | ".join(str(S[n][k]) for n in names) + " |")
    out.append("| key facts recalled / strict / total (threshold %.3f) | " % thr + " | ".join("%d / %d / %d" % fr[n] for n in names) + " |")
    out += ["", "## Per question latency (s) and reasoning tokens", "", "| question | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for qid in runs[names[0]]:
        cells = []
        for n in names:
            r = runs[n].get(qid)
            cells.append("-" if not r else f"{(r.get('timings') or {}).get('total_s') or r.get('latency_s')}s / r{sum(c['reasoning_tokens'] or 0 for c in answer_calls(r))}")
        out.append(f"| {qid} | " + " | ".join(cells) + " |")
    out += ["", "## Anomalies", ""]
    for n in names:
        an = {i: acr.anomalies(r) for i, r in runs[n].items() if acr.anomalies(r)}
        out.append(f"- {n}: " + ("; ".join(f"{i}: {', '.join(v)}" for i, v in an.items()) or "none"))
    (ROOT / "reports/system/chat_thinking.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(json.dumps(S, ensure_ascii=False, indent=1)); print("fact recall", fr, "pairs", len(blocks), "ties", ties)


if __name__ == "__main__":
    main()
