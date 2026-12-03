"""P8 error analysis (read-only): why does mineru hit in top-5 where pymupdf_layout does not (and vice versa)?

python scripts/p8_error_analysis.py
Reads runs/2026-10-08_p8_parser_choice/results.jsonl (scope A), rebuilds chunks from blocks (same code as P8),
no GPU, no embedding. Writes runs/2026-10-08_p8_error_analysis/{config.yaml,cases.jsonl,summary.md}
and reports/tables/p8_error_causes.csv.
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.chunking.structural import chunk_blocks, est_tokens  # noqa: E402
from ragrules.eval.evidence_check import quote_coverage  # noqa: E402
from ragrules.parsing.base import read_blocks_jsonl  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402
from ragrules.schemas import Question  # noqa: E402

RUN_DIRS = {"pymupdf_layout": "runs/2026-10-07_parse_pymupdf_layout", "mineru": "runs/2026-10-08_parse_mineru"}
P8 = ROOT / "runs/2026-10-08_p8_parser_choice/results.jsonl"
OUT = ROOT / "runs/2026-10-08_p8_error_analysis"
QFILES = ["annotations/questions/bgg.jsonl", "annotations/questions/agent.jsonl"]
CAUSES = ["text_lost", "split_or_order", "altered_text", "ranking", "other"]
CAUSE_RU = {"text_lost": "текст втрачено", "split_or_order": "цитата розірвана / порядок читання",
            "altered_text": "інший текст цитати", "ranking": "ранжування", "other": "інше"}
# how close to a hit an evidence is: pick the most "recoverable" evidence of a question as its main cause
CLOSENESS = {"ranking": 0, "altered_text": 1, "split_or_order": 2, "other": 3, "text_lost": 4}


def classify_cause(page_cov: float, best_chunk_cov: float, rank: int | None, n_page_chunks: int = 1) -> str:
    """One main cause for one missed evidence item (checked in this order).

    page_cov       : share of quote words found in the concatenated blocks of the evidence page
    best_chunk_cov : max share over chunks that include the evidence page
    rank           : rank of the first hitting chunk in the P8 top-10 (None = not in top-10)
    A hitting chunk (best_chunk_cov >= 0.8) means the text is intact -> 'ranking'.
    """
    if page_cov < 0.2 or n_page_chunks == 0:
        return "text_lost"                      # >=80% of quote words absent from the page's blocks
    if best_chunk_cov >= 0.8:
        return "ranking"
    if page_cov >= 0.8 and best_chunk_cov < 0.4:
        return "split_or_order"                 # whole quote is on the page, but spread over chunks
    if 0.4 <= best_chunk_cov < 0.8:
        return "altered_text"
    return "other"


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


def diagnose_evidence(ev, chunks_by_doc, blocks_by_doc, retrieved_ids, rank, by_id) -> dict:
    page_blocks = [b for b in blocks_by_doc.get(ev.document_id, []) if b.page == ev.page]
    page_text = "\n".join(b.text for b in page_blocks)
    page_cov = quote_coverage(ev.quote, page_text) if page_text.strip() else 0.0
    cands = [c for c in chunks_by_doc.get(ev.document_id, []) if ev.page in c.pages]
    covs = [(quote_coverage(ev.quote, c.text), c) for c in cands]
    best_cov, best_c = max(covs, key=lambda t: t[0], default=(0.0, None))
    cause = classify_cause(page_cov, best_cov, rank, len(cands))
    info = {"document_id": ev.document_id, "page": ev.page, "cause": cause, "page_cov": round(page_cov, 3),
            "best_chunk_cov": round(best_cov, 3), "n_page_chunks": len(cands),
            "rank_in_top10": rank, "quote_head": ev.quote[:120]}
    if cause == "ranking" and best_c is not None:
        hit_tok = est_tokens(best_c.text)
        top5 = [by_id[i] for i in retrieved_ids[:5] if i in by_id]
        info.update({"hit_chunk_id": best_c.id, "hit_chunk_tokens": hit_tok,
                     "top1_tokens": est_tokens(top5[0].text) if top5 else None,
                     "top5_mean_tokens": round(sum(est_tokens(c.text) for c in top5) / len(top5), 1) if top5 else None})
    return info


def main() -> int:
    qs = {q.id: q for q in load_questions() if q.evidence}
    rows = [json.loads(l) for l in P8.read_text(encoding="utf-8").splitlines() if l.strip()]
    res = {(r["parser"], r["question_id"]): r for r in rows if r["scope_mode"] == "A"}
    write_config(OUT, {"stage": "P8 error analysis (read-only, scope A)", "source": str(P8.relative_to(ROOT)),
                       "parsers": RUN_DIRS, "thresholds": {"lost_page_cov_lt": 0.2, "hit": 0.8, "altered": [0.4, 0.8]},
                       "device": "none (no embedding)"}, seed=None)

    chunks_by_doc, blocks_by_doc, by_id = {}, {}, {}
    for p, d in RUN_DIRS.items():
        cd, bd = defaultdict(list), {}
        for f in sorted((ROOT / d / "blocks").glob("*.jsonl")):
            bl = read_blocks_jsonl(f)
            bd[f.stem] = bl
            cd[f.stem] = chunk_blocks(bl)
        chunks_by_doc[p], blocks_by_doc[p] = cd, bd
        by_id[p] = {c.id: c for cs in cd.values() for c in cs}

    def hit5(p, qid):
        return any(r is not None and r <= 5 for r in res[(p, qid)]["evidence_ranks"])

    classes = Counter()
    cases = []
    for qid, q in qs.items():
        if ("mineru", qid) not in res or ("pymupdf_layout", qid) not in res:
            continue
        h = {p: hit5(p, qid) for p in RUN_DIRS}
        if h["mineru"] and h["pymupdf_layout"]:
            classes["both_hit"] += 1
            continue
        if not h["mineru"] and not h["pymupdf_layout"]:
            classes["neither_hit"] += 1
        elif h["mineru"]:
            classes["mineru_only"] += 1
        else:
            classes["pymupdf_layout_only"] += 1
        for p in RUN_DIRS:
            if h[p]:
                continue
            r = res[(p, qid)]
            diags = [diagnose_evidence(ev, chunks_by_doc[p], blocks_by_doc[p], r["retrieved_chunk_ids"], rk, by_id[p])
                     for ev, rk in zip(q.evidence, r["evidence_ranks"])]
            main = min(diags, key=lambda d: CLOSENESS[d["cause"]])
            cases.append({"question_id": qid, "game": q.game, "qtype": q.qtype, "parser_missed": p,
                          "other_parser_hit": h["mineru" if p != "mineru" else "pymupdf_layout"],
                          "cause": main["cause"], "main_evidence": main, "n_evidence": len(diags)})

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "cases.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for c in cases:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    # tables: cause x parser, for all misses and for the discordant questions only
    def count(filt):
        t = {c: {p: 0 for p in RUN_DIRS} for c in CAUSES}
        for c in cases:
            if filt(c):
                t[c["cause"]][c["parser_missed"]] += 1
        return t
    all_t, disc_t = count(lambda c: True), count(lambda c: c["other_parser_hit"])
    tdir = ROOT / "reports/tables"
    tdir.mkdir(parents=True, exist_ok=True)
    with (tdir / "p8_error_causes.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["subset", "cause", "pymupdf_layout_missed", "mineru_missed"])
        for name, t in (("all_misses", all_t), ("discordant_only", disc_t)):
            for c in CAUSES:
                w.writerow([name, c, t[c]["pymupdf_layout"], t[c]["mineru"]])
        for k in ("both_hit", "neither_hit", "mineru_only", "pymupdf_layout_only"):
            w.writerow(["question_classes", k, classes[k], ""])

    md = ["# P8 error analysis: mineru vs pymupdf_layout (scope A, Recall@5)", "",
          f"Questions with evidence and results for both parsers: {sum(classes.values())}. "
          "Source: P8 results.jsonl (top-10 ids and evidence ranks, no re-search, no GPU); chunks rebuilt from blocks "
          "with the same `chunk_blocks`.", "",
          "## Question classes", "", "| class | n |", "|---|---|"]
    md += [f"| {k} | {classes[k]} |" for k in ("both_hit", "mineru_only", "pymupdf_layout_only", "neither_hit")]
    for title, t in (("Causes of miss, discordant questions only (the other parser hit)", disc_t),
                     ("Causes of miss, all misses (including questions missed by both)", all_t)):
        md += ["", f"## {title}", "", "| cause | pymupdf_layout missed | mineru missed |", "|---|---|---|"]
        md += [f"| {c} ({CAUSE_RU[c]}) | {t[c]['pymupdf_layout']} | {t[c]['mineru']} |" for c in CAUSES]
    md += ["", "Cause order: text_lost (page cov < 0.2) > ranking (a chunk with cov >= 0.8 exists) > "
           "split_or_order (page cov >= 0.8, best chunk < 0.4) > altered_text (best chunk 0.4-0.8) > other. "
           "Causes (2) and (3) of the task are merged into `split_or_order`: with only block text and no "
           "reading-order ground truth we cannot reliably tell a quote cut by a chunk boundary from one scrambled "
           "by reading order. For a question with several evidence items the item closest to a hit is used."]
    rk = [c for c in cases if c["cause"] == "ranking"]
    if rk:
        pos = Counter("outside top-10" if c["main_evidence"]["rank_in_top10"] is None else
                      f"rank {c['main_evidence']['rank_in_top10']}" for c in rk)
        longer = sum(1 for c in rk if c["main_evidence"]["hit_chunk_tokens"] > (c["main_evidence"]["top1_tokens"] or 0))
        md += ["", "## Ranking misses", "", f"n={len(rk)}. Position of the hitting chunk: {dict(pos)}. "
               "Hitting chunk longer than the top-1 chunk in "
               f"{longer} of {len(rk)} cases. Mean tokens: hitting chunk "
               f"{sum(c['main_evidence']['hit_chunk_tokens'] for c in rk) / len(rk):.0f}, top-1 "
               f"{sum(c['main_evidence']['top1_tokens'] or 0 for c in rk) / len(rk):.0f}, top-5 mean "
               f"{sum(c['main_evidence']['top5_mean_tokens'] or 0 for c in rk) / len(rk):.0f}."]
    md += ["", "## Examples (quote head <= 120 characters)", ""]
    shown, seen_k = [], set()
    order = sorted(cases, key=lambda c: (not c["other_parser_hit"], CAUSES.index(c["cause"])))
    for c in order:
        k = (c["cause"], c["parser_missed"], c["game"])   # spread examples over games
        if k in seen_k or len(shown) >= 8:
            continue
        seen_k.add(k)
        shown.append(c)
    for c in shown:
        e = c["main_evidence"]
        extra = ""
        if c["cause"] == "ranking":
            extra = f", hit chunk {e['hit_chunk_tokens']} tok vs top-1 {e['top1_tokens']} tok"
        md.append(f"- `{c['question_id']}` ({c['game']}, {c['qtype']}), missed by {c['parser_missed']}, cause "
                  f"**{c['cause']}**: {e['document_id']} p.{e['page']}, page cov {e['page_cov']}, best chunk cov "
                  f"{e['best_chunk_cov']}, rank {e['rank_in_top10']}{extra}. Quote: \"{e['quote_head']}\"")
    md.append("")
    (OUT / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(dict(classes), "cases", len(cases))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
