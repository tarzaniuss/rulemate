"""T2.10e: why does pymupdf_layout2 beat pymupdf_layout in P8 (structural chunking, bge-m3, scope A)?

python scripts/p8_explain_v2_gain.py [--device cpu] [--no-ablation]
Parts: (1) question classes from P8 v2 results.jsonl, (2-3) per-question diagnosis of the "fixed" ones and one
main cause, (4) ablation: variants of pymupdf_layout2 rules built as post-processing of the v1 blocks
(same per-block decision code as the parser, only the layout step is not rerun), retrieved with the SAME
functions as run_p8_parser_choice.py. Embeddings come from cache/embeddings; only new chunk texts are embedded
(CPU by default). Writes runs/2026-10-08_p8_explain_v2/{config.yaml,cases.jsonl,summary.md} and
reports/tables/p8_explain_v2.csv. No full rule text is written (quotes <= 120 chars).
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import shutil
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pymupdf  # noqa: E402

from ragrules.chunking.structural import chunk_blocks, est_tokens  # noqa: E402
from ragrules.corpus.registry import load_registry  # noqa: E402
from ragrules.embed.dense import embed_texts  # noqa: E402
from ragrules.eval.evidence_check import quote_coverage  # noqa: E402
from ragrules.eval.retrieval import bootstrap_ci, evidence_ranks, recall_at_k  # noqa: E402
from ragrules.index.qdrant_index import build_index  # noqa: E402
from ragrules.parsing.base import read_blocks_jsonl  # noqa: E402
from ragrules.parsing.pymupdf_layout2 import (_PageSpans, classify_picture_block,  # noqa: E402
                                              level_for_size)
from ragrules.retrieve.dense import scope_docs, search  # noqa: E402
from ragrules.runmeta import write_config  # noqa: E402

_spec = importlib.util.spec_from_file_location("run_p8_parser_choice", ROOT / "scripts/run_p8_parser_choice.py")
p8 = importlib.util.module_from_spec(_spec)
sys.modules["run_p8_parser_choice"] = p8
_spec.loader.exec_module(p8)

OUT = ROOT / "runs/2026-10-08_p8_explain_v2"
P8_RES = ROOT / "runs/2026-10-08_p8_parser_choice_v2/results.jsonl"
V1, V2 = "pymupdf_layout", "pymupdf_layout2"
CAUSES = ["page_interleaving", "completeness", "structure", "section_path", "other"]
CAUSE_TXT = {"page_interleaving": "v1 blocks have per-page `order`, so v1 chunks mix several pages (v1 artifact)",
             "completeness": "text from picture blocks is now in chunks",
             "structure": "different chunk boundaries/size (text was already in a chunk)",
             "section_path": "section_path/headings changed", "other": "other"}
VARIANTS = ["v1", "v1_pageorder", "pageorder+text_only", "pageorder+title_only", "pageorder+titles_as_text",
            "pageorder+no_noise_filter", "pageorder+all_rules", "v2_stored"]
VAR_DESC = {"v1": "pymupdf_layout blocks as stored (reproduces P8)",
            "v1_pageorder": "v1 blocks, `order` renumbered by (page, order) only; no other change",
            "pageorder+text_only": "v1_pageorder + only picture blocks classified 'text' are promoted",
            "pageorder+title_only": "v1_pageorder + only picture blocks classified 'title' are promoted",
            "pageorder+titles_as_text": "v1_pageorder + 'title' and 'text' picture blocks promoted as plain text (no headings)",
            "pageorder+no_noise_filter": "v1_pageorder + noise rule off: every picture block becomes text/title",
            "pageorder+all_rules": "v1_pageorder + all picture rules (v1 header levels, no whole-doc re-parse)",
            "v2_stored": "stored pymupdf_layout2 blocks (whole-doc re-parse: also other header levels, extra blocks)"}


# ---------------- helpers (tested) ----------------
def classify_cause(v1_best_cov: float, v2_best_cov: float, same_text: bool, v1_pages: int,
                   same_path: bool) -> str:
    """One main cause for a fixed evidence item (checked in this order).
    page_interleaving: the closest v1 chunk spans >= 3 pages (v1 order restarts on every page).
    completeness     : no v1 chunk on the page holds >=80% of the quote, but a v2 chunk does.
    structure        : text already in a v1 chunk; the hit chunk text differs (boundaries/size).
    section_path     : same chunk text, different section_path.
    other            : identical chunk text and path (rank changed only through competing chunks)."""
    if v1_pages >= 3:
        return "page_interleaving"
    if v1_best_cov < 0.8 <= v2_best_cov:
        return "completeness"
    if not same_text:
        return "structure"
    if not same_path:
        return "section_path"
    return "other"


def fix_class(r1_hit5: bool, r2_hit5: bool) -> str:
    if r2_hit5 and not r1_hit5:
        return "fixed"
    if r1_hit5 and not r2_hit5:
        return "broken"
    return "same_hit" if r1_hit5 else "same_miss"


def hit5(ranks) -> bool:
    return recall_at_k(ranks, 5) == 1.0


def decide_picture_blocks(blocks, pdf_path):
    """Same decisions as PyMuPDFLayout2Parser.parse: {block_id: (kind, header_level)} for picture blocks."""
    if not any(b.region == "picture" for b in blocks):
        return {}
    cache = {}
    dec = {}
    with pymupdf.open(str(pdf_path)) as doc:
        def ps(p):
            if p not in cache:
                cache[p] = _PageSpans(doc[p - 1])
            return cache[p]
        by_level = defaultdict(list)
        for b in blocks:
            if b.region == "title":
                sp = ps(b.page).in_block(b.bbox, b.text)
                if sp:
                    by_level[b.header_level or 1].append(max(s["size"] for s in sp))
        level_sizes = {lv: statistics.fmean(v) for lv, v in by_level.items()}
        for b in blocks:
            if b.region != "picture":
                continue
            page = ps(b.page)
            sp = page.in_block(b.bbox, b.text)
            kind = classify_picture_block(b.text, sp, page.median)
            hl = level_for_size(max(s["size"] for s in sp), level_sizes, page.median) if kind == "title" else None
            dec[b.id] = (kind, hl, bool(b.text.split()))
    return dec


def renumber_page_order(blocks):
    """Sort by (page, order) and renumber order 0..n-1 (v1 blocks have `order` restarting on every page)."""
    srt = sorted(blocks, key=lambda b: (b.page, b.order))
    return [b.model_copy(update={"order": n}) for n, b in enumerate(srt)]


def apply_variant(blocks, dec, variant):
    """Post-process v1 blocks: page-order renumbering and/or a subset of the v2 picture rules."""
    if variant == "v1":
        return list(blocks)
    blocks = renumber_page_order(blocks)
    rule = variant.split("+", 1)[1] if "+" in variant else None
    if rule is None:
        return blocks
    out = []
    for b in blocks:
        d = dec.get(b.id)
        if d is None:
            out.append(b)
            continue
        kind, hl, _ = d
        new = None
        if rule == "all_rules":
            new = (kind, hl) if kind != "picture" else None
        elif rule == "text_only":
            new = ("text", None) if kind == "text" else None
        elif rule == "title_only":
            new = ("title", hl) if kind == "title" else None
        elif rule == "titles_as_text":
            new = ("text", None) if kind in ("title", "text") else None
        elif rule == "no_noise_filter":
            new = (kind, hl) if kind != "picture" else ("text", None)
        else:
            raise ValueError(variant)
        out.append(b.model_copy(update={"region": new[0], "header_level": new[1]}) if new else b)
    return out


def bkey(b):
    return (b.page, b.text, tuple(round(v, 1) for v in b.bbox))


def page_stats(chunks, doc, page):
    cs = [c for c in chunks if c.document_id == doc and page in c.pages]
    return len(cs), (statistics.fmean(est_tokens(c.text) for c in cs) if cs else 0.0)


def best_chunk(chunks, ev):
    best, bc = -1.0, None
    for c in chunks:
        if c.document_id == ev.document_id and ev.page in c.pages:
            cv = quote_coverage(ev.quote, c.text)
            if cv > best:
                best, bc = cv, c
    return max(best, 0.0), bc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--no-ablation", action="store_true")
    a = ap.parse_args()
    write_config(OUT, {"stage": "T2.10e explain pymupdf_layout2 gain over pymupdf_layout (scope A, structural, bge-m3)",
                       "source": str(P8_RES.relative_to(ROOT)), "variants": VAR_DESC, "device": a.device,
                       "ablation": not a.no_ablation, "hit_threshold": 0.8}, seed=0,
                 extra_packages=["qdrant-client", "sentence-transformers", "torch", "pymupdf"])
    reg = load_registry(ROOT / "data/registry.jsonl")
    reg_by = {e.id: e for e in reg}
    game_docs, doc_game = defaultdict(list), {}
    for e in reg:
        game_docs[e.game].append(e.id)
        doc_game[e.id] = e.game
    qs = {q.id: q for q in p8.load_questions([ROOT / p for p in
          ["annotations/questions/bgg.jsonl", "annotations/questions/agent.jsonl"]]) if q.evidence}
    rows = [json.loads(l) for l in P8_RES.read_text(encoding="utf-8").splitlines() if l.strip()]
    res = {(r["parser"], r["question_id"]): r for r in rows if r["scope_mode"] == "A"}
    qids = [i for i in qs if (V1, i) in res and (V2, i) in res]

    blocks = {V1: {}, V2: {}}
    chunks = {V1: {}, V2: {}}
    for p in (V1, V2):
        for f in sorted((ROOT / p8.RUN_DIRS[p] / "blocks").glob("*.jsonl")):
            bl = read_blocks_jsonl(f)
            blocks[p][f.stem] = bl
            chunks[p][f.stem] = chunk_blocks(bl)
    flat = {p: [c for cs in chunks[p].values() for c in cs] for p in (V1, V2)}
    by_id = {p: {c.id: c for c in flat[p]} for p in (V1, V2)}

    # ---- (1) classes
    cls = {i: fix_class(hit5(res[(V1, i)]["evidence_ranks"]), hit5(res[(V2, i)]["evidence_ranks"])) for i in qids}
    ccount = Counter(cls.values())
    r5 = {p: statistics.fmean(float(hit5(res[(p, i)]["evidence_ranks"])) for i in qids) for p in (V1, V2)}

    # ---- (2-3) fixed cases
    cases = []
    for i in qids:
        if cls[i] != "fixed":
            continue
        q = qs[i]
        r1, r2 = res[(V1, i)]["evidence_ranks"], res[(V2, i)]["evidence_ranks"]
        k = next(j for j, (x, y) in enumerate(zip(r1, r2)) if y is not None and y <= 5 and (x is None or x > 5))
        ev = q.evidence[k]
        d, pg = ev.document_id, ev.page
        b1 = [b for b in blocks[V1][d] if b.page == pg]
        b2 = {bkey(b): b for b in blocks[V2][d] if b.page == pg}
        changed = [b for b in b1 if bkey(b) in b2 and b2[bkey(b)].region != b.region]
        hl_changed = sum(1 for b in b1 if bkey(b) in b2 and b.region == "title" and b2[bkey(b)].header_level != b.header_level)
        extra_v2 = len(set(b2) - {bkey(b) for b in b1})
        pic1 = [b for b in b1 if b.region == "picture"]
        pic_cov = quote_coverage(ev.quote, "\n".join(b.text for b in pic1)) if pic1 else 0.0
        page_cov1 = quote_coverage(ev.quote, "\n".join(b.text for b in b1 if b.region not in ("picture", "header_footer")) or " ")
        cv1, c1 = best_chunk(chunks[V1][d], ev)
        cv2, c2 = best_chunk(chunks[V2][d], ev)
        cause = classify_cause(cv1, cv2, c1 is not None and c2 is not None and c1.text == c2.text,
                               len(c1.pages) if c1 else 0, bool(c1 and c2 and c1.section_path == c2.section_path))
        n1, m1 = page_stats(chunks[V1][d], d, pg)
        n2, m2 = page_stats(chunks[V2][d], d, pg)
        cases.append({
            "question_id": i, "game": q.game, "qtype": q.qtype, "language": q.language, "evidence_index": k,
            "document_id": d, "page": pg, "quote_head": ev.quote[:120],
            "rank_v1": r1[k], "rank_v2": r2[k],
            "page_blocks": len(b1), "blocks_changed": len(changed), "title_levels_changed": hl_changed, "blocks_only_in_v2": extra_v2,
            "changed_picture_to": dict(Counter(b2[bkey(b)].region for b in changed)),
            "quote_cov_in_v1_picture_blocks": round(pic_cov, 3), "quote_cov_in_v1_nonskipped_blocks": round(page_cov1, 3),
            "v1_best_chunk_cov": round(cv1, 3), "v2_best_chunk_cov": round(cv2, 3),
            "v1_chunk": {"tokens": est_tokens(c1.text) if c1 else None, "blocks": len(c1.block_ids) if c1 else None,
                         "section_path": c1.section_path if c1 else None, "pages": c1.pages if c1 else None},
            "v2_chunk": {"tokens": est_tokens(c2.text) if c2 else None, "blocks": len(c2.block_ids) if c2 else None,
                         "section_path": c2.section_path if c2 else None, "pages": c2.pages if c2 else None},
            "page_chunks_v1": n1, "page_chunks_v2": n2, "page_mean_tok_v1": round(m1, 1), "page_mean_tok_v2": round(m2, 1),
            "cause": cause})
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "cases.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for c in cases:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    cause_cnt = Counter(c["cause"] for c in cases)
    tok = lambda key, p: [c[p]["tokens"] for c in cases if c[p]["tokens"] is not None]  # noqa: E731

    # ---- (4) ablation
    abl = {}
    abl_note = ""
    if not a.no_ablation:
        sc_docs = sorted({d for q in (qs[i] for i in qids) for d in scope_docs(q, "A", game_docs, doc_game)})
        dec = {}
        for d in sc_docs:
            pdf = ROOT / reg_by[d].local_path if getattr(reg_by[d], "local_path", None) else None
            dec[d] = decide_picture_blocks(blocks[V1][d], pdf) if pdf else {}
        # sanity: rules on top of v1 vs stored v2: region/header_level per matched block (page, text, bbox)
        mism = hl_mism = matched = 0
        for d in sc_docs:
            rb = {bkey(b): b for b in apply_variant(blocks[V1][d], dec[d], "pageorder+all_rules")}
            for b in blocks[V2][d]:
                r = rb.get(bkey(b))
                if r is None:
                    continue
                matched += 1
                mism += r.region != b.region
                hl_mism += r.header_level != b.header_level
        n_pic = sum(len(v) for v in dec.values())
        uniq = sum(len({b.order for b in blocks[V1][d]}) == len(blocks[V1][d]) for d in sc_docs)
        abl_note = (f"Picture rules rebuilt from v1 vs stored v2 blocks ({len(sc_docs)} scope-A documents, {n_pic} v1 picture blocks): "
                    f"of {matched} matched blocks, {mism} differ in region and {hl_mism} in header_level "
                    f"(header_level differences come from the whole-document re-parse of v2). "
                    f"v1 blocks with a unique `order` per document: {uniq} of {len(sc_docs)} documents.")
        qvecs = embed_texts([qs[i].text for i in qids], device=a.device)
        qvec = {i: qvecs[n] for n, i in enumerate(qids)}
        for var in VARIANTS:
            ch = []
            for d in sc_docs:
                ch += chunk_blocks(blocks[V2][d] if var == "v2_stored" else apply_variant(blocks[V1][d], dec[d], var))
            vecs = embed_texts([c.text for c in ch], device=a.device)
            path = ROOT / "data" / f"qdrant_tmp_explain_{var}"
            client = build_index(path, ch, vecs)
            idm = {c.id: c for c in ch}
            hits, ranks_all = [], {}
            for i in qids:
                docs = scope_docs(qs[i], "A", game_docs, doc_game)
                ret = [idm[x] for x in search(client, qvec[i], docs, k=10)]
                rk = evidence_ranks(ret, qs[i].evidence)
                ranks_all[i] = rk
                hits.append(recall_at_k(rk, 5))
            client.close()
            shutil.rmtree(path, ignore_errors=True)
            m, lo, hi = bootstrap_ci(hits, 2000, 0)
            toks = [est_tokens(c.text) for c in ch]
            abl[var] = {"r5": m, "lo": lo, "hi": hi, "chunks": len(ch), "median_tok": statistics.median(toks),
                        "n_fixed_vs_v1": None, "ranks": ranks_all}
        base = abl["v1"]["ranks"]
        for var in VARIANTS:
            rk = abl[var]["ranks"]
            abl[var]["n_fixed_vs_v1"] = sum(1 for i in qids if hit5(rk[i]) and not hit5(base[i]))
            abl[var]["n_broken_vs_v1"] = sum(1 for i in qids if hit5(base[i]) and not hit5(rk[i]))
            abl[var]["ranks"] = None

    # ---- outputs
    tdir = ROOT / "reports/tables"
    tdir.mkdir(parents=True, exist_ok=True)
    with (tdir / "p8_explain_v2.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["section", "key", "value", "lo", "hi", "extra"])
        for k in ("fixed", "broken", "same_hit", "same_miss"):
            w.writerow(["class", k, ccount[k], "", "", ""])
        for k in CAUSES:
            w.writerow(["cause_of_fixed", k, cause_cnt[k], "", "", ""])
        for var, v in abl.items():
            w.writerow(["ablation_r5_scopeA", var, round(v["r5"], 4), round(v["lo"], 4), round(v["hi"], 4),
                        f"chunks={v['chunks']};fixed_vs_v1={v['n_fixed_vs_v1']};broken_vs_v1={v['n_broken_vs_v1']}"])

    md = ["# T2.10e: why pymupdf_layout2 beats pymupdf_layout (P8 v2, structural chunking, bge-m3, scope A)", "",
          f"Source: {P8_RES.relative_to(ROOT)} (ranks, no re-search for parts 1-3). Questions with evidence and results for both: {len(qids)}. "
          f"Recall@5 (>=1 evidence hit): {V1} {r5[V1]:.3f}, {V2} {r5[V2]:.3f}. Hit = same rule as P8 (page + >=80% quote words).", "",
          "## 1. Question classes", "", "| class | n |", "|---|---|"]
    md += [f"| {k} | {ccount[k]} |" for k in ("fixed", "broken", "same_hit", "same_miss")]
    md += ["", "fixed = v1 misses top-5, v2 hits; broken = reverse; rest = same outcome.", ""]
    if cases:
        md += ["## 2. Fixed questions: evidence page and hit chunk", "",
               f"n = {len(cases)} (evidence item = first one hit by v2 in top-5 and not by v1).", "",
               f"- Page blocks changed (region) on the evidence page: >=1 in {sum(1 for c in cases if c['blocks_changed'] > 0)} of {len(cases)}; "
               f"mean {statistics.fmean(c['blocks_changed'] for c in cases):.1f} of {statistics.fmean(c['page_blocks'] for c in cases):.1f} blocks.",
               f"- Quote words found in v1 picture blocks of that page (cov >= 0.8): {sum(1 for c in cases if c['quote_cov_in_v1_picture_blocks'] >= 0.8)} of {len(cases)}.",
               f"- v1 had a chunk on the page with >=80% of the quote: {sum(1 for c in cases if c['v1_best_chunk_cov'] >= 0.8)} of {len(cases)}; "
               f"v2: {sum(1 for c in cases if c['v2_best_chunk_cov'] >= 0.8)} of {len(cases)}.",
               f"- Hit chunk size, tokens (median): v1 closest chunk {statistics.median(tok(0,'v1_chunk')):.0f}, v2 {statistics.median(tok(0,'v2_chunk')):.0f}; "
               f"blocks per chunk (median) {statistics.median(c['v1_chunk']['blocks'] for c in cases if c['v1_chunk']['blocks']):.0f} vs "
               f"{statistics.median(c['v2_chunk']['blocks'] for c in cases if c['v2_chunk']['blocks']):.0f}; "
               f"non-empty section_path {sum(1 for c in cases if c['v1_chunk']['section_path'])} vs {sum(1 for c in cases if c['v2_chunk']['section_path'])} of {len(cases)}.",
               f"- Rank (median) v1: {statistics.median([c['rank_v1'] for c in cases if c['rank_v1']] or [float('nan')]):.1f} "
               f"(outside top-10 in {sum(1 for c in cases if c['rank_v1'] is None)}); v2: {statistics.median(c['rank_v2'] for c in cases):.1f}.",
               f"- Page context: chunks on the evidence page v1 {statistics.fmean(c['page_chunks_v1'] for c in cases):.1f} vs v2 "
               f"{statistics.fmean(c['page_chunks_v2'] for c in cases):.1f}; mean chunk tokens v1 {statistics.fmean(c['page_mean_tok_v1'] for c in cases):.0f} vs v2 "
               f"{statistics.fmean(c['page_mean_tok_v2'] for c in cases):.0f}.", "",
               "## 3. Main cause per fixed question", "", "| cause | n | meaning |", "|---|---|---|"]
        md += [f"| {k} | {cause_cnt[k]} | {CAUSE_TXT[k]} |" for k in CAUSES]
        md += ["", "Order of rules: page_interleaving (closest v1 chunk spans >= 3 pages) > completeness (v1 best chunk cov < 0.8 <= v2) > structure (hit chunk text differs) > section_path > other.", ""]
    if abl:
        md += ["## 4. Ablation (scope A, post-processing of v1 blocks, same chunking/embedding/retrieval/metric code as P8)", "",
               abl_note, "", "| variant | rule | chunks | median tok | Recall@5 [95% CI] | fixed vs v1 | broken vs v1 |", "|---|---|---|---|---|---|---|"]
        for var, v in abl.items():
            md.append(f"| {var} | {VAR_DESC[var]} | {v['chunks']} | {v['median_tok']:.0f} | {v['r5']:.3f} [{v['lo']:.3f}, {v['hi']:.3f}] | "
                      f"{v['n_fixed_vs_v1']} | {v['n_broken_vs_v1']} |")
        md.append("")
    else:
        md += ["## 4. Ablation", "", "skipped (--no-ablation).", ""]
    md += ["## 5. Examples (quote head <= 120 chars)", ""]
    seen, shown = set(), []
    for c in sorted(cases, key=lambda c: (c["cause"], c["game"])):
        if (c["cause"], c["game"]) in seen or len(shown) >= 4:
            continue
        seen.add((c["cause"], c["game"]))
        shown.append(c)
    for c in shown:
        md.append(f"- `{c['question_id']}` ({c['game']}, {c['qtype']}), cause **{c['cause']}**, rank {c['rank_v1']} -> {c['rank_v2']}, "
                  f"{c['document_id']} p.{c['page']}: {c['blocks_changed']}/{c['page_blocks']} blocks changed; "
                  f"v1 closest chunk cov {c['v1_best_chunk_cov']} ({c['v1_chunk']['tokens']} tok, {c['v1_chunk']['blocks']} blocks) vs "
                  f"v2 hit chunk cov {c['v2_best_chunk_cov']} ({c['v2_chunk']['tokens']} tok, {c['v2_chunk']['blocks']} blocks). Quote: \"{c['quote_head']}\"")
    md.append("")
    (OUT / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(dict(ccount), dict(cause_cnt), {k: round(v["r5"], 3) for k, v in abl.items()})


if __name__ == "__main__":
    main()
