"""P8 coverage check (read-only): how many questions have evidence on pages where MinerU loses text?

python scripts/p8_coverage_check.py
Writes runs/2026-10-08_p8_coverage/{config.yaml,summary.md} and reports/tables/p8_coverage.csv.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.runmeta import write_config  # noqa: E402
from ragrules.schemas import Question  # noqa: E402

OUT = ROOT / "runs/2026-10-08_p8_coverage"
LOSS_RUNS = {"mineru": "runs/2026-10-08_parse_mineru", "pymupdf_layout": "runs/2026-10-07_parse_pymupdf_layout"}
P8 = ROOT / "runs/2026-10-08_p8_parser_choice/results.jsonl"
QFILES = ["annotations/questions/bgg.jsonl", "annotations/questions/agent.jsonl"]
THRESHOLDS = (5.0, 2.0)
TOP_GAMES = ("Dominion", "Wingspan")


def is_lossy(lost_pct, thr: float) -> bool:
    return lost_pct is not None and lost_pct > thr


def load_loss(run_dir: str) -> dict:
    """(document_id, page) -> row (last record wins, as in rescore_loss_variants)."""
    out = {}
    for ln in (ROOT / run_dir / "results.jsonl").read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            if not r.get("error") and not r.get("empty_page"):
                out[(r["document_id"], r["page"])] = r
            else:
                out.pop((r["document_id"], r["page"]), None)
    return out


def load_questions():
    qs, seen = [], set()
    for p in QFILES:
        for ln in (ROOT / p).read_text(encoding="utf-8").splitlines():
            if ln.strip():
                q = Question.model_validate(json.loads(ln))
                if q.id not in seen:
                    seen.add(q.id)
                    qs.append(q)
    return qs


def main() -> int:
    qs = [q for q in load_questions() if q.evidence]
    loss = {p: load_loss(d) for p, d in LOSS_RUNS.items()}
    write_config(OUT, {"stage": "P8 coverage check (read-only)", "loss_runs": LOSS_RUNS, "thresholds_pct": THRESHOLDS,
                       "top_pages": {"games": TOP_GAMES, "per_game": 15, "min_ref_words": 60}}, seed=None)
    reg = {}
    for ln in (ROOT / "data/registry.jsonl").read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            reg[r["id"]] = r["game"]

    ev_pages = defaultdict(list)  # (doc,page) -> [question ids]
    qinfo = {}
    for q in qs:
        mx = {}
        for e in q.evidence:
            ev_pages[(e.document_id, e.page)].append(q.id)
        for p in loss:
            vals = [loss[p].get((e.document_id, e.page), {}).get("lost_pct") for e in q.evidence]
            vals = [v for v in vals if v is not None]
            mx[p] = max(vals) if vals else None
        qinfo[q.id] = (q, mx)

    n_unscored = sum(1 for q, mx in qinfo.values() if mx["mineru"] is None)
    rows_csv, md = [], ["# P8 coverage check: evidence on pages where MinerU loses text", "",
                        f"Questions with evidence: {len(qs)}. Per question: maximum lost_pct over its evidence pages "
                        f"(MinerU results: {LOSS_RUNS['mineru']}/results.jsonl). Questions with no scored evidence page: {n_unscored}.", ""]
    for thr in THRESHOLDS:
        by = [q for q, mx in qinfo.values() if is_lossy(mx["mineru"], thr)]
        md += [f"## MinerU lost_pct > {thr:g}%: {len(by)} of {len(qs)} questions", ""]
        for key, fn in (("game", lambda q: q.game), ("qtype", lambda q: q.qtype)):
            tot, c = Counter(fn(q) for q in qs), Counter(fn(q) for q in by)
            md += [f"| {key} | lossy | total |", "|---|---|---|"]
            md += [f"| {k} | {c.get(k, 0)} | {tot[k]} |" for k in sorted(tot)]
            md.append("")
            for k in sorted(tot):
                rows_csv.append({"section": f"questions_lossy_gt_{thr:g}", "by": key, "key": k,
                                 "lossy": c.get(k, 0), "total": tot[k]})
        rows_csv.append({"section": f"questions_lossy_gt_{thr:g}", "by": "all", "key": "all",
                         "lossy": len(by), "total": len(qs)})

    # Recall@5 of the lossy questions (scope A)
    res = {}
    for ln in P8.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            if r["scope_mode"] == "A":
                res[(r["parser"], r["question_id"])] = r["evidence_ranks"]

    def r5(p, qid):
        rk = res.get((p, qid))
        return None if rk is None else float(any(x is not None and x <= 5 for x in rk))
    md += ["## Recall@5 (scope A) on questions with MinerU-lossy (> 5%) evidence vs the rest", "",
           "| group | n | mineru R@5 | pymupdf_layout R@5 |", "|---|---|---|---|"]
    lossy = [qid for qid, (q, mx) in qinfo.items() if is_lossy(mx["mineru"], 5.0)]
    rest = [qid for qid in qinfo if qid not in set(lossy)]
    for name, ids in (("lossy >5%", lossy), ("others", rest)):
        v = {p: [r5(p, i) for i in ids if r5(p, i) is not None] for p in LOSS_RUNS}
        m = {p: (sum(v[p]) / len(v[p]) if v[p] else float("nan")) for p in v}
        md.append(f"| {name} | {len(ids)} | {m['mineru']:.3f} | {m['pymupdf_layout']:.3f} |")
        rows_csv.append({"section": "recall5", "by": "group", "key": name, "lossy": len(ids),
                         "mineru_r5": round(m["mineru"], 4), "pymupdf_layout_r5": round(m["pymupdf_layout"], 4)})
    md += ["", "Lossy questions (id, game, qtype, MinerU max lost_pct, pymupdf_layout max lost_pct, R@5 mineru/pymupdf_layout):", ""]
    for qid in sorted(lossy, key=lambda i: -qinfo[i][1]["mineru"]):
        q, mx = qinfo[qid]
        pl = mx["pymupdf_layout"]
        md.append(f"- `{qid}` {q.game}, {q.qtype}, {mx['mineru']:.1f}%, {('%.1f%%' % pl) if pl is not None else 'n/a'}, "
                  f"{r5('mineru', qid)}/{r5('pymupdf_layout', qid)}")
        rows_csv.append({"section": "lossy_question", "by": "id", "key": qid, "lossy": 1, "mineru_lost_pct": round(mx["mineru"], 2),
                         "pymupdf_layout_lost_pct": "" if pl is None else round(pl, 2),
                         "mineru_r5": r5("mineru", qid), "pymupdf_layout_r5": r5("pymupdf_layout", qid)})

    # top lossy pages for target games
    for game in TOP_GAMES:
        docs = {d for d, g in reg.items() if g == game}
        pages = [(k, r) for k, r in loss["mineru"].items() if k[0] in docs and r["ref_words"] >= 60]
        pages.sort(key=lambda t: -t[1]["lost_pct"])
        md += ["", f"## {game}: top-15 pages by MinerU lost_pct (ref_words >= 60)", "",
               "| document_id | page | lost_pct | ref_words | in_pictures | pymupdf_layout lost_pct | question exists |",
               "|---|---|---|---|---|---|---|"]
        for (d, p), r in pages[:15]:
            pl = loss["pymupdf_layout"].get((d, p), {}).get("lost_pct")
            qids = ev_pages.get((d, p), [])
            md.append(f"| {d} | {p} | {r['lost_pct']:.1f} | {r['ref_words']} | {r['in_pictures']} | "
                      f"{('%.1f' % pl) if pl is not None else 'n/a'} | {('yes (' + ', '.join(sorted(set(qids))) + ')') if qids else 'no'} |")
            rows_csv.append({"section": f"top_pages_{game}", "by": "page", "key": f"{d}:{p}", "lossy": 1,
                             "mineru_lost_pct": round(r["lost_pct"], 2), "ref_words": r["ref_words"],
                             "in_pictures": r["in_pictures"],
                             "pymupdf_layout_lost_pct": "" if pl is None else round(pl, 2),
                             "has_question": bool(qids)})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    keys = sorted({k for r in rows_csv for k in r}, key=lambda k: (k not in ("section", "by", "key", "lossy"), k))
    tdir = ROOT / "reports/tables"
    tdir.mkdir(parents=True, exist_ok=True)
    with (tdir / "p8_coverage.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows_csv)
    print("lossy>5:", len(lossy), "of", len(qs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
