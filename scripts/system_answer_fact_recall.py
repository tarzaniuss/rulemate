"""LLM-free answer fact recall (no LLM calls; real bge-m3 and the library DB only).

For every question of annotations/questions/quality_demo.jsonl and every answer of a run, decide per gold key fact whether
the ANSWER states it: max cosine (bge-m3, cross-lingual) between the gold fact text / English quote and answer sentence
windows (1-2 sentences), plus exact match of the digit numbers the fact contains. The cosine threshold is chosen from data
(positives: verified citation quotes vs the best sentence of their own answer; negatives: the same quotes vs the best
sentence of other answers of the SAME game). Each miss is classed RETRIEVAL (quote not in the chunks the model saw),
GENERATION (in context, not in answer) or REFUSAL (the answer refused). The opposite check lists answer sentences whose
digit numbers do not occur in the context or whose meaning is far from every context passage.

  python scripts/system_answer_fact_recall.py [--runs runs/a/results.jsonl,runs/b/results.jsonl] [--out reports/system/answer_fact_recall.md]
The first run is the "main" one (unsupported-claim list). Text after the line `<!-- ANALYSIS -->` in the report is kept."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]

import numpy as np  # noqa: E402

QUESTIONS = ROOT / "annotations" / "questions" / "quality_demo.jsonl"
DEFAULT_RUNS = ["runs/2026-10-22_demo_final_v14b/results.jsonl", "runs/2026-10-21_demo_final_v12b/results.jsonl"]
MARK = "<!-- ANALYSIS -->"
QUOTE_COV = 0.8


# ---------------------------------------------------------------- pure functions (tested with synthetic data)
def sig_numbers(text: str) -> set[str]:
    """Digit numbers of a text except 1 (a bare 1 is mostly the article 'one'); decimal comma = point."""
    out = set()
    for n in re.findall(r"\d+(?:[.,]\d+)?", text or ""):
        n = n.replace(",", ".")
        if n not in ("1", "0"):
            out.add(n)
    return out


def numbers_ok(fact_text: str, answer_text: str) -> tuple[bool, list[str]]:
    """All significant numbers of the fact occur among the numbers of the answer. Returns (ok, missing numbers)."""
    need = sig_numbers(fact_text)
    have = sig_numbers(answer_text) | ({"1"} if re.search(r"\b1\b", answer_text or "") else set())
    miss = sorted(need - have)
    return not miss, miss


def windows(sents: list[str], width: int = 2) -> list[str]:
    """Single sentences and windows of up to `width` adjacent sentences."""
    out = list(sents)
    for w in range(2, width + 1):
        out += [" ".join(sents[i:i + w]) for i in range(len(sents) - w + 1)]
    return out


def choose_threshold(pos: list[float], neg: list[float]) -> tuple[float, float]:
    """Cosine threshold with the best balanced accuracy (ties -> the higher one). Returns (threshold, balanced accuracy)."""
    p, n = np.asarray(pos, float), np.asarray(neg, float)
    best = (0.0, -1.0)
    for t in np.arange(0.30, 0.95, 0.005):
        ba = 0.5 * ((p >= t).mean() + (n < t).mean())
        if ba >= best[1] - 1e-12:
            best = (float(round(t, 3)), float(ba))
    return best


def classify_miss(in_context: bool, refusal: bool) -> str:
    if refusal:
        return "REFUSAL"
    return "GENERATION" if in_context else "RETRIEVAL"


def recall_stats(facts: list[dict]) -> tuple[int, int]:
    return sum(1 for f in facts if f["recalled"]), len(facts)


def rank_unsupported(rows: list[dict], top: int = 15) -> list[dict]:
    """Suspicious sentences: those with a number absent from the context first, then by lowest context support."""
    flagged = [r for r in rows if r["numbers_missing"] or r["flag_low"]]
    flagged.sort(key=lambda r: (not r["numbers_missing"], r["support"]))
    return flagged[:top]


def flat_text(text: str) -> str:
    """Hard-wrapped PDF text -> one line per paragraph (single newlines become spaces)."""
    return re.sub(r"(?<!\n)[ \t]*\n(?![ \t]*\n)[ \t]*", " ", text or "")


# ---------------------------------------------------------------- data access
def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def sentences_of(text: str) -> list[str]:
    from rulesapp.qa import cite_align as ca
    return [text[a:b].strip() for a, b in ca.split_sentences(text) if len(text[a:b].split()) >= 3]


class Emb:
    def __init__(self):
        from rulesapp.ingest import indexer
        self.enc = indexer.get_encoder()
        self.cache: dict[str, np.ndarray] = {}

    def __call__(self, texts: list[str]) -> np.ndarray:
        new = [t for t in dict.fromkeys(texts) if t not in self.cache]
        for i in range(0, len(new), 64):
            part = new[i:i + 64]
            v = np.asarray(self.enc(part), dtype=np.float32)
            v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
            for t, x in zip(part, v):
                self.cache[t] = x
        return np.stack([self.cache[t] for t in texts]) if texts else np.zeros((0, 1024), np.float32)


def best_cos(emb: Emb, probes: list[str], cands: list[str]) -> tuple[float, int]:
    """max over probes x candidates; returns (score, candidate index)."""
    if not probes or not cands:
        return 0.0, -1
    m = emb(probes) @ emb(cands).T
    j = int(m.max(axis=0).argmax())
    return float(m.max()), j


# ---------------------------------------------------------------- analysis
def calibrate(emb: Emb, runs: list[list[dict]]) -> dict:
    """Positives: verified citation quote (translation or English) vs the best 1-2 sentence window of its own answer.
    Negatives: the same quote vs the best window of ANOTHER answer of the same game (hard negative)."""
    pos, neg = [], []
    rng = np.random.default_rng(0)
    by_game: dict[str, list[tuple[str, list[str]]]] = {}
    for rows in runs:
        for r in rows:
            if r.get("answer") and not r.get("refusal"):
                by_game.setdefault(r["game"], []).append((r["id"], windows(sentences_of(r["answer"]))))
    for rows in runs:
        for r in rows:
            if not r.get("answer") or r.get("refusal"):
                continue
            own = windows(sentences_of(r["answer"]))
            others = [w for i, w in by_game.get(r["game"], []) if i != r["id"]]
            for c in r.get("citations") or []:
                if not c.get("verified"):
                    continue
                probes = [t for t in (c.get("quote_translation"), c.get("quote")) if t and t.strip()]
                if not probes or not others:
                    continue
                pos.append(best_cos(emb, probes, own)[0])
                neg.append(best_cos(emb, probes, others[int(rng.integers(len(others)))])[0])
    thr, ba = choose_threshold(pos, neg)
    pc = lambda a, ps: {p: round(float(np.percentile(a, p)), 3) for p in ps}
    return {"threshold": thr, "balanced_accuracy": round(ba, 3), "n_pairs": len(pos),
            "pos_pct": pc(pos, (1, 5, 10, 25, 50)), "neg_pct": pc(neg, (50, 75, 90, 95, 99)),
            "tpr": round(float((np.asarray(pos) >= thr).mean()), 3), "fpr": round(float((np.asarray(neg) >= thr).mean()), 3)}


def context_chunks(db, ids: list[str]) -> dict[str, tuple[str, str]]:
    from rulesapp import models as m
    out = {}
    for cid in ids:
        c = db.get(m.Chunk, cid)
        if c is not None:
            out[cid] = (c.document_id, c.text)
    return out


def analyse_run(emb: Emb, db, rows: list[dict], qs: dict[str, dict], thr: float) -> list[dict]:
    from ragrules.eval.evidence_check import quote_coverage
    res = []
    for r in rows:
        q = qs[r["id"]]
        ans = r.get("answer") or ""
        sents = sentences_of(ans)
        cands = windows(sents)
        ctx = context_chunks(db, r.get("context_chunk_ids") or [])
        facts = []
        for f in q.get("key_facts") or []:
            probes = [t for t in (f.get("fact"), f.get("quote")) if t]
            cos, j = best_cos(emb, probes, cands)
            nok, nmiss = numbers_ok(f.get("fact") or "", ans)
            sem = cos >= thr
            in_ctx = any(d == f["document_id"] and quote_coverage(f["quote"], t) >= QUOTE_COV - 1e-9 for d, t in ctx.values())
            recalled = sem and not r.get("refusal")
            facts.append({"fact": f.get("fact"), "document_id": f["document_id"], "page": f.get("page"),
                          "quote": f["quote"], "cos": round(cos, 3), "best_sentence": cands[j] if j >= 0 else None,
                          "semantic": sem, "numbers_ok": nok, "strict": recalled and nok, "numbers_missing": nmiss, "recalled": recalled,
                          "in_context": in_ctx, "in_context_record": _rec_ctx(r, f),
                          "miss_class": None if recalled else classify_miss(in_ctx, bool(r.get("refusal")))})
        res.append({"id": r["id"], "game": r["game"], "answer_type": r.get("answer_type"), "qtype": r.get("qtype"),
                    "refusal": bool(r.get("refusal")), "facts": facts, "label": r.get("label")})
    return res


def _rec_ctx(r: dict, f: dict):
    for x in (r.get("coverage") or {}).get("facts") or []:
        if x.get("fact") == f.get("fact"):
            return x.get("in_model_context")
    return None


def unsupported(emb: Emb, db, rows: list[dict], qs: dict[str, dict]) -> tuple[list[dict], float]:
    """Per answer sentence: max cosine to the windows of the context chunks the model saw + numbers absent from the context.
    Low-support flag = below the 10th percentile of the support of sentences that carry a citation."""
    out = []
    for r in rows:
        if r.get("refusal") or not r.get("answer"):
            continue
        ans = r["answer"]
        ctx = context_chunks(db, r.get("context_chunk_ids") or [])
        cwin = []
        for _, (_, t) in ctx.items():
            cwin += windows(sentences_of_flat(t))
        ctx_nums = sig_numbers(" ".join(t for _, t in ctx.values()))
        ctx_text = " ".join(t for _, t in ctx.values())
        spans = [(s["start"], s["end"]) for s in r.get("citation_spans") or []]
        from rulesapp.qa import cite_align as ca
        for a, b in ca.split_sentences(ans):
            s = ans[a:b].strip()
            if len(s.split()) < 5 or s.endswith(":"):      # too short / a lead-in line, not a claim
                continue
            sc = best_cos(emb, [s], cwin)[0] if cwin else 0.0
            miss = sorted(sig_numbers(s) - ctx_nums - ({"1"} if "1" in ctx_text else set()))
            # number words/digits written differently are not seen: only digit numbers absent from the context text
            cited = any(sa < b and a < sb for sa, sb in spans)
            out.append({"id": r["id"], "game": r["game"], "sentence": s, "support": round(sc, 3),
                        "numbers_missing": miss, "cited": cited})
    cited = [x["support"] for x in out if x["cited"]]
    thr = float(np.percentile(cited, 10)) if cited else 0.0
    for x in out:
        x["flag_low"] = x["support"] < thr
    return out, thr


def sentences_of_flat(text: str) -> list[str]:
    return sentences_of(flat_text(text))


# ---------------------------------------------------------------- report
def pct(a: int, b: int) -> str:
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "-"


def report(cal: dict, results: dict[str, list[dict]], names: list[str], uns: list[dict], uns_thr: float, n_uns: int) -> str:
    L = ["# Answer fact recall (no LLM)", "",
         "Script: `scripts/system_answer_fact_recall.py`. Gold: `key_facts` of `annotations/questions/quality_demo.jsonl` "
         "(each: fact text in Ukrainian, English quote, page). A fact counts as RECALLED when (a) the best 1-2 sentence window "
         "of the answer has cosine >= threshold (bge-m3, max over fact text and English quote) and (b) the answer is not a refusal. "
         "Headline = this semantic recall. STRICT recall additionally requires every digit number of the fact text (except 0 and 1) "
         "to occur as a digit in the answer; because numbers written in words fail this, strict is a lower bound and the "
         "semantic-hit/number-differs cases are listed for human reading.", "",
         "## Threshold from data", "",
         f"Pairs: {cal['n_pairs']} verified citations of answers of both runs. Positive = citation quote (translation or original) "
         f"vs the best window of its own answer; negative = same quote vs the best window of another answer of the same game. "
         f"Chosen threshold **{cal['threshold']}** (best balanced accuracy {cal['balanced_accuracy']}; TPR {cal['tpr']}, FPR {cal['fpr']}).", "",
         f"- positive percentiles: {cal['pos_pct']}", f"- negative percentiles: {cal['neg_pct']}", ""]
    L += ["## Overall recall", "", "| run | facts | recalled (semantic) | strict (+digits) | missed RETRIEVAL | missed GENERATION | missed REFUSAL |",
          "|---|---|---|---|---|---|---|"]
    for n in names:
        fs = [f for r in results[n] for f in r["facts"]]
        c = lambda k: sum(1 for f in fs if f["miss_class"] == k)
        L.append(f"| {n} | {len(fs)} | {pct(sum(f['recalled'] for f in fs), len(fs))} | "
                 f"{pct(sum(f['strict'] for f in fs), len(fs))} | {c('RETRIEVAL')} | {c('GENERATION')} | {c('REFUSAL')} |")
    L += ["", "## Per game", "", "| game | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    games = sorted({r["game"] for r in results[names[0]]})
    for g in games:
        cells = []
        for n in names:
            fs = [f for r in results[n] if r["game"] == g for f in r["facts"]]
            cells.append(pct(sum(f["recalled"] for f in fs), len(fs)))
        L.append(f"| {g} | " + " | ".join(cells) + " |")
    L += ["", "## Per answer type", "", "| answer_type | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for at in sorted({str(r["answer_type"]) for r in results[names[0]]}):
        cells = []
        for n in names:
            fs = [f for r in results[n] if str(r["answer_type"]) == at for f in r["facts"]]
            cells.append(pct(sum(f["recalled"] for f in fs), len(fs)))
        L.append(f"| {at} | " + " | ".join(cells) + " |")
    L += ["", "## Per question (recalled/facts; miss classes R=retrieval, G=generation, F=refusal)", "",
          "| id | game | type | " + " | ".join(names) + " |", "|---|---|---|" + "---|" * len(names)]
    byid = {n: {r["id"]: r for r in results[n]} for n in names}
    for r in results[names[0]]:
        if not r["facts"]:
            continue
        cells = []
        for n in names:
            x = byid[n].get(r["id"])
            if not x:
                cells.append("-")
                continue
            k, t = recall_stats(x["facts"])
            cl = "".join(sorted({f["miss_class"][0] for f in x["facts"] if f["miss_class"]}))
            cells.append(f"{k}/{t}" + (f" ({cl})" if cl else ""))
        L.append(f"| {r['id']} | {r['game']} | {r['answer_type']} | " + " | ".join(cells) + " |")
    for n in names:
        L += ["", f"## Misses of {n}", ""]
        for cls in ("RETRIEVAL", "GENERATION", "REFUSAL"):
            ms = [(r, f) for r in results[n] for f in r["facts"] if f["miss_class"] == cls]
            L += [f"### {cls} ({len(ms)})", ""]
            for r, f in ms:
                extra = f" numbers missing: {f['numbers_missing']};" if f["numbers_missing"] else ""
                L.append(f"- {r['id']}: {f['fact']} (p.{f['page']}; cos {f['cos']};{extra} semantic={f['semantic']})")
            L.append("")
        nd = [(r, f) for r in results[n] for f in r["facts"] if f["recalled"] and not f["numbers_ok"]]
        L += [f"### Semantic hit but a digit number of the fact is absent from the answer ({len(nd)}; check by eye)", ""]
        L += [f"- {r['id']}: {f['fact']} missing {f['numbers_missing']}; best sentence: {f['best_sentence']}" for r, f in nd]
        L.append("")
        dis = sum(1 for r in results[n] for f in r["facts"] if f["in_context_record"] is not None and f["in_context_record"] != f["in_context"])
        L.append(f"(context check by quote in the DB chunks vs `coverage` in the run record: {dis} disagreements)")
    L += ["", f"## Suspicious answer sentences ({names[0]}, top {len(uns)} of {n_uns} sentences)", "",
          f"Flag = a digit number (not 0/1) that is absent from all context chunks the model saw, or max cosine to any 1-3 sentence "
          f"context window below {uns_thr:.3f} (10th percentile of the cited sentences). Ranked: numbers first, then lowest support. "
          "For human reading; many are legitimate (own explanation, example, count in words).", ""]
    for i, x in enumerate(uns, 1):
        L.append(f"{i}. [{x['id']}] support {x['support']}, cited={x['cited']}, numbers not in context: {x['numbers_missing'] or '-'}  \n   {x['sentence']}")
    L += ["", "## Limits of the method", "",
          "- Embedding similarity measures topical closeness, not entailment: a sentence with the right topic but a wrong condition can pass; "
          "a fact paraphrased into two distant sentences can fail (windows are at most 2 adjacent sentences).",
          "- Numbers are checked as digits only; a number written in words (e.g. 'two') is not compared, and digits in the answer that the "
          "fact writes in words are accepted only via the same digit string.",
          "- Gold facts are the annotators' selection, not all rules in the answer: the opposite check cannot say 'wrong', only 'not found in context'.",
          "- Context presence = quote words >= 80% in a chunk the model saw (same rule as `system_retrieval_coverage.py`); a fact split over two chunks counts as absent.",
          "- The threshold comes from citation-vs-answer pairs (answers close to the quoted wording), so it may be lenient for heavily reworded facts.", "",
          MARK, ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", default=",".join(DEFAULT_RUNS))
    ap.add_argument("--out", default="reports/system/answer_fact_recall.md")
    ap.add_argument("--data-out", default="runs/2026-10-22_answer_fact_recall")
    ap.add_argument("--threshold", type=float, default=None, help="fixed cosine threshold (default: calibrated on the given runs); use it to compare a new run with an old report")
    a = ap.parse_args(argv)
    import os
    os.environ.setdefault("RULESAPP_LLM", "fake")
    from sqlalchemy.orm import Session
    from rulesapp.db import get_engine
    qs = {q["id"]: q for q in load_jsonl(QUESTIONS)}
    paths = [ROOT / p for p in a.runs.split(",")]
    names = [p.parent.name.replace("_demo_final_", "_") for p in paths]
    runs = [load_jsonl(p) for p in paths]
    emb, db = Emb(), Session(get_engine())
    cal = calibrate(emb, runs)
    if a.threshold is not None:
        cal = {**cal, "threshold": a.threshold, "calibrated_threshold": cal["threshold"]}
    print("calibration", cal, flush=True)
    results = {n: analyse_run(emb, db, rows, qs, cal["threshold"]) for n, rows in zip(names, runs)}
    uns_all, uns_thr = unsupported(emb, db, runs[0], qs)
    uns = rank_unsupported(uns_all)
    out = ROOT / a.out
    keep = ""
    if out.exists() and MARK in out.read_text(encoding="utf-8"):
        keep = out.read_text(encoding="utf-8").split(MARK, 1)[1]
    out.write_text(report(cal, results, names, uns, uns_thr, len(uns_all)) + keep.lstrip("\n"), encoding="utf-8")
    d = ROOT / a.data_out
    d.mkdir(parents=True, exist_ok=True)
    (d / "results.jsonl").write_text("".join(json.dumps({"run": n, **r}, ensure_ascii=False) + "\n"
                                             for n in names for r in results[n]), encoding="utf-8")
    (d / "unsupported.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in uns_all), encoding="utf-8")
    from ragrules.runmeta import write_config
    write_config(d, {"runs": a.runs, "threshold": cal["threshold"], "calibration": cal, "llm_calls": 0, "unsupported_low_thr": uns_thr}, seed=0)
    for n in names:
        fs = [f for r in results[n] for f in r["facts"]]
        print(n, "recalled", sum(f["recalled"] for f in fs), "/", len(fs))
    print("->", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
