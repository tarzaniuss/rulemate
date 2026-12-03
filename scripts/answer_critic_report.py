"""Report + blind pairs of the answer-critic experiment (experiments/answer_critic.yaml). No LLM calls (bge-m3 + DB only).

  python scripts/answer_critic_report.py --a runs/D_demo_crit_A --b runs/D_demo_crit_B [--c runs/D_demo_crit_C]
Writes reports/system/answer_critic.md (automatic numbers + critic issues per question), annotations/answer_critic_pairs.md
(question, answer X, answer Y in random order; no labels) and annotations/answer_critic_key.json (the key). Pairs whose two answers are
identical after whitespace normalisation are not shown (counted as ties)."""
from __future__ import annotations

import argparse
import json
import random
import re
import statistics as st
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend"), str(ROOT / "scripts")]

SEED = 20261117


def load(p: Path) -> list[dict]:
    f = p / "results.jsonl"
    return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]


def norm(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip()


def anomalies(r: dict) -> list[str]:
    out = []
    if r.get("lang_check") not in ("ok", "skip", "retried", "fallback", None):
        out.append(f"lang_check={r['lang_check']}")
    fo = r.get("foreign")
    if fo and fo.get("leaks") and fo.get("action") != "retried":
        out.append("foreign")
    if r.get("truncation") not in ("ok", None):
        out.append(f"truncation={r['truncation']}")
    if r.get("parse_failed"):
        out.append("parse_failed")
    return out


def stats(rows: list[dict]) -> dict:
    n = len(rows)
    cits = [c for r in rows for c in r.get("citations") or []]
    crit = [r["critic"] for r in rows if r.get("critic")]
    tok = [(r.get("tokens") or {}).get("prompt", 0) + (r.get("tokens") or {}).get("completion", 0) for r in rows]
    return {
        "n": n, "refusals": sum(bool(r.get("refusal")) for r in rows),
        "anomalies": sum(bool(anomalies(r)) for r in rows),
        "numbers_not_in_sources": sum(bool(r.get("numbers_not_in_sources")) for r in rows),
        "latency_median_s": round(st.median([(r.get("timings") or {}).get("total_s") or r.get("latency_s") or 0 for r in rows]), 2) if rows else None,
        "tokens_mean": round(sum(tok) / max(n, 1)),
        "citations_mean": round(len(cits) / max(n, 1), 2),
        "citations_verified": f"{sum(1 for c in cits if c.get('verified'))}/{len(cits)}",
        "answer_chars_mean": round(sum(len(r.get("answer") or "") for r in rows) / max(n, 1)),
        "critic_calls": len(crit),
        "critic_status": dict(Counter(c.get("status") for c in crit)),
        "critic_latency_median_s": round(st.median([c.get("latency_s") or 0 for c in crit]), 2) if crit else None,
        "critic_tokens_total": sum((c.get("prompt_tokens") or 0) + (c.get("completion_tokens") or 0) for c in crit),
        "critic_issue_types": dict(Counter(i["type"] for c in crit for i in c.get("issues") or [])),
    }


def fact_recall(runs: dict[str, list[dict]]) -> dict[str, tuple[int, int, int]]:
    """(recalled, strict, total) key facts on the quality_demo ids, system_answer_fact_recall's own scoring (one shared threshold)."""
    import os
    os.environ.setdefault("RULESAPP_LLM", "fake")
    import system_answer_fact_recall as fr
    from sqlalchemy.orm import Session
    from rulesapp.db import get_engine
    qs = {q["id"]: q for q in fr.load_jsonl(fr.QUESTIONS)}
    sub = {k: [r for r in v if r["id"] in qs] for k, v in runs.items()}
    emb, db = fr.Emb(), Session(get_engine())
    cal = fr.calibrate(emb, list(sub.values()))
    out = {}
    for k, rows in sub.items():
        res = fr.analyse_run(emb, db, rows, qs, cal["threshold"])
        fs = [f for r in res for f in r["facts"]]
        out[k] = (sum(f["recalled"] for f in fs), sum(f["strict"] for f in fs), len(fs))
    out["_threshold"] = (cal["threshold"], 0, 0)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--c", default=None)
    ap.add_argument("--out", default="reports/system/answer_critic.md")
    ap.add_argument("--pairs", default="annotations/answer_critic_pairs.md")
    ap.add_argument("--key", default="annotations/answer_critic_key.json")
    a = ap.parse_args(argv)
    runs = {"A": load(ROOT / a.a), "B": load(ROOT / a.b)}
    if a.c:
        runs["C"] = load(ROOT / a.c)
    by = {k: {r["id"]: r for r in v if not r.get("error")} for k, v in runs.items()}
    names = {"A": a.a, "B": a.b, "C": a.c}

    # ---- pairs (blind): A vs B on all questions, B vs C on the C subset
    rng = random.Random(SEED)
    pair_defs = [("AB", "A", "B")] + ([("BC", "B", "C")] if "C" in by else [])
    key, ties, blocks = {}, Counter(), []
    for tag, p, q in pair_defs:
        for qid in [i for i in by[p] if i in by[q]]:
            x, y = by[p][qid], by[q][qid]
            if norm(x["answer"]) == norm(y["answer"]):
                ties[tag] += 1
                key[f"{tag}:{qid}"] = {"identical": True, "A_side": p, "B_side": q}
                continue
            swap = rng.random() < 0.5
            first, second = (q, p) if swap else (p, q)
            pid = f"{tag}:{qid}"
            key[pid] = {"X": first, "Y": second, "identical": False}
            blocks.append((pid, x["question"], by[first][qid]["answer"], by[second][qid]["answer"], x["game"]))
    # critic effect in isolation: the draft the critic saw vs its revision (B and C rows with status revised; identical drafts
    # are not regenerated, so no generation noise). The draft is the raw draft (before the post-processing), the revision is the raw revision.
    for tag, k in (("CRB", "B"), ("CRC", "C")):
        for qid, r in (by.get(k) or {}).items():
            c = r.get("critic") or {}
            if c.get("status") == "revised" and c.get("draft"):
                _, rev = c["draft"], r["answer"]
                swap = rng.random() < 0.5
                first, second = ("revision", "draft") if swap else ("draft", "revision")
                txt = {"draft": c["draft"], "revision": r["answer"]}
                pid = f"{tag}:{qid}"
                key[pid] = {"X": first, "Y": second, "identical": False}
                blocks.append((pid, r["question"], txt[first], txt[second], r["game"]))
    L = ["# Blind pairs: answer critic", "",
         "For each pair: which answer is better for the asker (correct, direct, complete, clear)? Verdict per pair: X / Y / tie. "
         "The key is in annotations/answer_critic_key.json (not to be opened before judging). Pair ids: AB = run A vs run B (two independent generations: "
         "differences also come from generation noise), BC = run B vs run C (English subset), CRB / CRC = the critic's draft vs its revision "
         "(isolated critic effect).", ""]
    for pid, qtext, x, y, game in blocks:
        L += [f"## {pid} ({game})", "", f"**Question:** {qtext}", "", "**Answer X**", "", x.strip(), "", "**Answer Y**", "", y.strip(), "", "---", ""]
    (ROOT / a.pairs).write_text("\n".join(L), encoding="utf-8")
    (ROOT / a.key).write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- numbers
    S = {k: stats(list(by[k].values())) for k in by}
    ids_c = set(by["C"]) if "C" in by else set()
    sub_b = stats([by["B"][i] for i in ids_c if i in by["B"]]) if ids_c else None
    fr = fact_recall({k: list(v.values()) for k, v in by.items()})
    thr = fr.pop("_threshold")[0]
    rows_def = [("questions answered", "n"), ("refusals", "refusals"), ("answers with an anomaly (lang/foreign/truncation/parse)", "anomalies"),
                ("answers with numbers not in sources", "numbers_not_in_sources"), ("median total latency, s", "latency_median_s"),
                ("mean prompt+completion tokens per answer", "tokens_mean"), ("mean citations", "citations_mean"),
                ("verified citations", "citations_verified"), ("mean answer length, chars", "answer_chars_mean"),
                ("critic calls", "critic_calls"), ("critic statuses", "critic_status"), ("critic median latency (= added latency), s", "critic_latency_median_s"),
                ("critic tokens total", "critic_tokens_total"), ("critic issue types", "critic_issue_types")]
    out = ["# Answer critic: automatic numbers", "",
           f"Protocol: experiments/answer_critic.yaml. Runs: A = `{names['A']}`, B = `{names['B']}`" + (f", C = `{names['C']}` (English subset)." if "C" in by else "."), "",
           "A = current; B = A + critic; C = B + V3 layers for English. The blind judgement (primary metric) is in annotations/answer_critic_pairs.md "
           "(key: annotations/answer_critic_key.json). Identical-answer pairs (ties, not shown): " + ", ".join(f"{k} {v}" for k, v in ties.items()) + ".", "",
           "| metric | " + " | ".join(by) + (" | B on the C subset" if sub_b else "") + " |", "|---|" + "---|" * (len(by) + (1 if sub_b else 0))]
    for label, k in rows_def:
        out.append(f"| {label} | " + " | ".join(str(S[v][k]) for v in by) + (f" | {sub_b[k]}" if sub_b else "") + " |")
    out.append("| key facts recalled / strict / total (quality_demo ids, threshold %.3f) | " % thr
               + " | ".join("%d / %d / %d" % fr[v] for v in by) + (" | n/a" if sub_b else "") + " |")
    out += ["", "Note: the router's response cache is on (temperature 0), so a request identical to an earlier one returns the stored reply; "
            "the total latency of A and of B's draft can therefore be near zero for such questions. The added latency of B is the critic "
            "call's own latency (row above). Questions of games not in the library (Munchkin) are skipped by the demo run.", "",
            "## Anomalies per variant", ""]
    for k in by:
        an = {i: anomalies(r) for i, r in by[k].items() if anomalies(r)}
        out.append(f"- {k}: " + ("; ".join(f"{i}: {', '.join(v)}" for i, v in an.items()) or "none"))
    out += ["", "## Critic issues per question (B" + (", C" if "C" in by else "") + ")", ""]
    for k in [x for x in ("B", "C") if x in by]:
        out += [f"### {k}", "", "| question | status | issues |", "|---|---|---|"]
        for i, r in by[k].items():
            c = r.get("critic")
            if not c:
                continue
            iss = "; ".join(f"{x['type']}" + (f"[{x['excerpt']}]" if x.get("excerpt") else "") + f": {x['detail']}" for x in c.get("issues") or []) or "-"
            out.append(f"| {i} | {c['status']}{' (used)' if c.get('used_revision') else ''} | {iss.replace('|', '/')} |")
        out.append("")
    (ROOT / a.out).write_text("\n".join(out) + "\n", encoding="utf-8")
    print(json.dumps({k: S[k] for k in S}, ensure_ascii=False, indent=1))
    print("fact recall", fr, "pairs shown", len(blocks), "ties", dict(ties))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
