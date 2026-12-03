"""HRAG writer experiment: objective numbers (reports/system/hrag_writer_experiment.md) and the blind file for the judge.

  python scripts/hrag_writer_report.py --key-out <path outside the repo>

Blind file annotations/hrag_writer_blind.json: per question the three answers (V3, W-gemini, W-oss) as letters A/B/C with
citations (page + quote <= 200 chars). The letter -> system mapping is written ONLY to --key-out. No quality judgement here."""
from __future__ import annotations

import argparse
import json
import random
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
RUN = ROOT / "runs" / "2026-11-02_hrag_writer"
V3 = ROOT / "runs" / "2026-11-02_hrag" / "answers" / "V3.jsonl"
SYSTEMS = ["V3", "W-gemini", "W-oss"]


def load(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(st.mean(xs), 3) if xs else None


def row(recs: list[dict], name: str) -> dict:
    ok = [r for r in recs if not r.get("error")]
    cits = [c for r in ok for c in r.get("citations", [])]
    sup = [v for r in ok for v in ((r.get("support") or {}).get("scores") or {}).values()]
    w = name != "V3"
    if w:
        lat = [(r["evidence_meta"]["latency_s"] + r["writer_latency_s"]) for r in ok]
        tok_p = [r["tokens_total"]["prompt"] for r in ok]
        tok_c = [r["tokens_total"]["completion"] for r in ok]
    else:
        lat = [r["latency_s"] for r in ok]
        tok_p = [r["tokens"]["prompt"] for r in ok]
        tok_c = [r["tokens"]["completion"] for r in ok]
    from rulesapp.qa.writer import repeated_ngram_share
    return {
        "system": name, "answers": len(ok), "errors": len(recs) - len(ok),
        "parse_failed": sum(1 for r in ok if r.get("parse_failed")),
        "lang_check_not_ok": sum(1 for r in ok if r.get("lang_check") not in ("ok", "skip", None)),
        "truncation_signals": sum(1 for r in ok if r.get("truncation_signals")),
        "foreign_leaks": sum(len((r.get("foreign") or {}).get("leaks", [])) for r in ok),
        "answers_with_foreign": sum(1 for r in ok if (r.get("foreign") or {}).get("leaks")),
        "origterms_stripped": sum(len((r.get("origterms") or {}).get("unsupported", [])) for r in ok),
        "citations_total": len(cits), "citations_verified": sum(1 for c in cits if c.get("verified") is True),
        "citations_unverified": sum(1 for c in cits if c.get("verified") is False),
        "citations_short_none": sum(1 for c in cits if c.get("verified") is None),
        "mean_citations": mean([len(r.get("citations", [])) for r in ok]),
        "mean_chars": mean([len(r["answer"]) for r in ok]),
        "repeat4_mean": mean([repeated_ngram_share(r["answer"]) for r in ok]),
        "support_mean": mean(sup), "support_below_0.7": sum(1 for v in sup if v < 0.7),
        "latency_mean_s": mean(lat), "latency_max_s": round(max(lat), 1) if lat else None,
        "prompt_tokens_mean": mean(tok_p), "completion_tokens_mean": mean(tok_c),
        "no_markers": sum(1 for r in ok if r.get("no_markers")), "bad_markers": sum(r.get("bad_markers", 0) for r in ok),
    }


def shorten(q: str, n: int = 200) -> str:
    q = " ".join(q.split())
    return q if len(q) <= n else q[: n - 1] + "…"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-out", required=True)
    a = ap.parse_args()
    data = {"V3": load(V3), "W-gemini": load(RUN / "W-gemini.jsonl"), "W-oss": load(RUN / "W-oss.jsonl")}
    qids = [r["id"] for r in load(ROOT / "annotations" / "questions" / "hrag_questions.jsonl")]
    by = {s: {r["id"]: r for r in rs if not r.get("error")} for s, rs in data.items()}
    full = [q for q in qids if all(q in by[s] for s in SYSTEMS)]
    rng = random.Random(20261102)
    blind, key = [], {}
    for q in full:
        order = SYSTEMS[:]
        rng.shuffle(order)
        letters = dict(zip("ABC", order))
        key[q] = letters
        blind.append({"id": q, "game": by["V3"][q]["game"], "question": by["V3"][q]["question"],
                      "answers": {L: {"text": by[s][q]["answer"],
                                      "citations": [{"page": c.get("page"), "quote": shorten(c.get("quote", ""))}
                                                    for c in by[s][q].get("citations", [])]}
                                  for L, s in letters.items()}})
    (ROOT / "annotations" / "hrag_writer_blind.json").write_text(json.dumps(blind, ensure_ascii=False, indent=1), encoding="utf-8")
    Path(a.key_out).write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")

    rows = [row(data[s], s) for s in SYSTEMS]
    keys = list(rows[0].keys())
    L = ["# HRAG writer experiment: objective numbers", "",
         "Run: runs/2026-11-02_hrag_writer (config.yaml). Reference V3: runs/2026-11-02_hrag/answers/V3.jsonl (single step, product "
         "path with all retries). W-gemini / W-oss: same evidence JSON (gemini-3.5-flash-lite on the full V3 context), only the writer "
         "differs; the writer path has NO retry steps and no quote translations (checks are reported, not repaired). "
         f"Questions answered by all three systems: {len(full)} of {len(qids)}. No quality judgement here.", "",
         "| metric | " + " | ".join(SYSTEMS) + " |", "|---|" + "---|" * len(SYSTEMS)]
    for k in keys[1:]:
        L.append(f"| {k} | " + " | ".join(str(r[k]) for r in rows) + " |")
    ev = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((RUN / "evidence").glob("*.json"))]
    if ev:
        facts = [len(e["evidence"]["facts"]) for e in ev]
        L += ["", "## Evidence step (gemini-3.5-flash-lite)", "",
              f"- evidence files: {len(ev)}; facts per question mean {mean(facts)} (min {min(facts)}, max {max(facts)})",
              f"- facts dropped because the quote was not found in the excerpts: {sum(e['evidence']['notes'].get('dropped_unverified', 0) for e in ev)}; "
              f"malformed items dropped: {sum(e['evidence']['notes'].get('dropped_malformed', 0) for e in ev)}",
              f"- evidence completion tokens mean {mean([e['meta']['completion_tokens'] for e in ev])}, max {max(e['meta']['completion_tokens'] for e in ev)} "
              f"(hard limit 2500); finish_reason != stop: {sum(1 for e in ev if e['meta'].get('finish_reason') != 'stop')}",
              f"- evidence prompt tokens (full V3 context) mean {mean([e['meta']['prompt_tokens'] for e in ev])}, max {max(e['meta']['prompt_tokens'] for e in ev)}",
              f"- evidence latency mean {mean([e['meta']['latency_s'] for e in ev])} s"]
    for s in ("W-gemini", "W-oss"):
        ok = [r for r in data[s] if not r.get("error")]
        if ok:
            L += ["", f"## {s} writer step", "",
                  f"- writer request tokens (prompt) mean {mean([r['writer_tokens']['prompt'] for r in ok])}, max {max(r['writer_tokens']['prompt'] for r in ok)}; "
                  f"completion mean {mean([r['writer_tokens']['completion'] for r in ok])}, reasoning mean {mean([r['writer_tokens'].get('reasoning', 0) for r in ok])}",
                  f"- writer latency mean {mean([r['writer_latency_s'] for r in ok])} s; finish_reason != stop: {sum(1 for r in ok if r.get('writer_finish') != 'stop')}",
                  f"- evidence trimmed to fit the writer request: {sum(1 for r in ok if r['writer_info'].get('trimmed'))}"]
    errs = [r for s in ("W-gemini", "W-oss") for r in data[s] if r.get("error")]
    solved = {(r["id"], r["writer"]) for s in ("W-gemini", "W-oss") for r in data[s] if not r.get("error")}
    L += ["", "## Failures", ""] + ([f"- {r['id']} {r['writer']}: {r['error']}" + (" (later answered, see below)" if (r["id"], r["writer"]) in solved else "")
                                  for r in errs] or ["- none recorded"])
    L += ["", "Note: the 3 questions with first-run errors (evidence returned no facts: parse rule was too strict for an evidence "
         "object that only says what is missing) were rerun after allowing facts=[] with a non-empty `missing`; their answers "
         "are in the table. V3 `prompt_tokens_mean` is the sum over the requests of one answer (coverage/repair calls "
         "included); the evidence prompt (one request) is in the section above."]
    (ROOT / "reports" / "system" / "hrag_writer_experiment.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
