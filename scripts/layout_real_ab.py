"""Real-pipeline A/B of layout variants B0 / B2 / B3 on Ark Nova + Pandemic (experiments/layout_figure_split.yaml, amendment_1).

Per variant a SCRATCH in-memory sqlite + Qdrant is built with the app's own ingest code (scripts/figdesc_ab.Scratch; only the
parse+chunk step differs per variant), figdesc chunks (product filter) are in all arms, then the real rulesapp.qa.service.ask
(planner, select_with_slots, figdesc_pool, generation) answers every question. Live DB / Qdrant are never touched.
Understanding layers are not in the scratch DB (equal for all arms).

  python scripts/layout_real_ab.py chunks                             # Build chunk texts per variant + purity (no LLM)
  python scripts/layout_real_ab.py run [--arms B0,B2,B3] [--ids ..]   # LLM; resumes; runs/<date>_layout_real_ab/results.jsonl
  python scripts/layout_real_ab.py report                             # reports/system/layout_real_ab.md (numbers only)
  python scripts/layout_real_ab.py pairs                              # blind pairs annotations/layout_pairs.md + layout_key.json
"""
from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend"), str(ROOT / "scripts")]

OUT = ROOT / "runs" / "2026-11-18_layout_real_ab"
CACHE = ROOT / "cache" / "layout_real_ab"
GAMES = {"Ark Nova": "ark-nova", "Pandemic": "pandemic"}
THRESH = 0.8
B2P = {"figure_chunks": True, "geometric_break": True, "split_on_path_change": True}
VARIANTS = {   # name -> (parser figure_blocks, chunker params)
    "B0": (False, {}),
    "B2": (True, B2P),
    "B3": (True, {**B2P, "column_order": True, "title_box_break": True}),
}
BUILD_MARK = "In addition, you now have the opportunity to build several"
LEAD_IN = "Build as many different buildings as you like"
BLOCKS: dict[str, dict[str, list]] = {}      # variant -> doc -> blocks
CHUNKS: dict[str, dict[str, list]] = {}      # variant -> doc -> chunks


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def parse_chunk(variant: str, path, doc_id: str, method: str = "structural"):
    from layout_figure_split import parse_variants
    from ragrules.chunking import chunk_document
    fb, params = VARIANTS[variant]
    CACHE.mkdir(parents=True, exist_ok=True)
    blocks = parse_variants(Path(path), doc_id, CACHE)["B1" if fb else "B0"]
    chunks = chunk_document(blocks, method, **params)
    BLOCKS.setdefault(variant, {})[doc_id] = blocks
    CHUNKS.setdefault(variant, {})[doc_id] = chunks
    return chunks, blocks


def patch_pipeline(variant: str):
    """Make the app's ingest use the variant's parse/chunk (layout pass cached on disk, shared by variants)."""
    from rulesapp.ingest import pipeline
    pipeline.parse_blocks_and_chunk = lambda path, doc_id, method: parse_chunk(variant, path, doc_id, method)


def questions() -> list[dict]:
    import figdesc_ab
    have = {q["id"]: q for q in figdesc_ab.questions()}
    for q in load_jsonl(ROOT / "annotations" / "questions" / "quality_demo.jsonl"):     # all quality_demo questions of the two games
        if q["game"] in GAMES and q["id"] not in have:
            have[q["id"]] = {**q, "gold": " | ".join(f["fact"] for f in q.get("key_facts") or [])}
    return list(have.values())             # quality_demo (12) + 4 fd_* extra (hrag_questions.jsonl has none for these games)


def build_info(chunks) -> dict:
    c = next((c for c in chunks if BUILD_MARK in c.text), None)
    if c is None:
        return {"found": False}
    i = c.text.index(BUILD_MARK)
    return {"found": True, "chunk": c.id, "section_path": list(c.section_path), "n_words": len(c.text.split()),
            "lead_in_in_chunk": LEAD_IN in c.text, "preceding": c.text[:i].strip()[-260:], "following": c.text[i:i + 260]}


def purity_rows(variant: str) -> list[dict]:
    from ragrules.eval.chunk_purity import purity
    from ragrules.eval.evidence_check import quote_coverage
    rows = []
    for q in load_jsonl(ROOT / "annotations" / "questions" / "quality_demo.jsonl"):
        if q["game"] not in GAMES:
            continue
        for f in q.get("key_facts") or []:
            doc = f["document_id"]
            if doc not in CHUNKS[variant]:
                continue
            mine = CHUNKS[variant][doc]
            covs = [(quote_coverage(f["quote"], c.text), i) for i, c in enumerate(mine)]
            bc, bi = max(covs, key=lambda x: (x[0], -x[1]))
            rec = {"q": q["id"], "doc": doc, "quote": f["quote"], "holds": bc >= THRESH - 1e-9}
            if rec["holds"]:
                byid = {b.id: b for b in BLOCKS[variant][doc]}
                rec["purity"] = purity(f["quote"], mine[bi], byid)
            rows.append(rec)
    return rows


def make_chunks_only(v: str):
    for doc in GAMES.values():
        parse_chunk(v, ROOT / "data" / "pdfs" / f"{doc}.pdf", doc)


def summarize_purity(v: str):
    pur = purity_rows(v)
    pu = [r["purity"] for r in pur if "purity" in r]
    return (sum(r["holds"] for r in pur), len(pur), statistics.fmean(p["boxes"] for p in pu),
            statistics.fmean(p["outside"] for p in pu if p["outside"] is not None))


def cmd_chunks(a):
    for v in VARIANTS:
        make_chunks_only(v)
        h, n, bx, out = summarize_purity(v)
        print(f"== {v}: chunks {sum(len(c) for c in CHUNKS[v].values())}; holds {h}/{n}; boxes {bx:.3f}; outside {out:.3f}")
        print(json.dumps(build_info(CHUNKS[v]["ark-nova"]), ensure_ascii=False, indent=1))


def cmd_run(a):
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    import figdesc_ab
    from ragrules.eval.evidence_check import quote_coverage
    from rulesapp.deps import make_router
    from rulesapp.qa import generation
    router = make_router()
    OUT.mkdir(parents=True, exist_ok=True)
    rf = OUT / "results.jsonl"
    done = {(r["id"], r["arm"]) for r in load_jsonl(rf) if not r.get("error")}
    qs = questions()
    if a.ids:
        qs = [q for q in qs if q["id"] in a.ids.split(",")]
    qd = {q["id"]: q for q in load_jsonl(ROOT / "annotations" / "questions" / "quality_demo.jsonl")}
    for arm in a.arms.split(","):
        todo = [q for q in qs if (q["id"], arm) not in done]
        if not todo:
            continue
        patch_pipeline(arm)
        sc = figdesc_ab.Scratch(strict=True)
        print(arm, "scratch ready; figdesc:", getattr(sc, "n_figdesc", 0), flush=True)
        for q in todo:
            used_txt: list = []
            orig = generation.build_messages

            def spy(*x, _orig=orig, **k):
                r = _orig(*x, **k)
                used_txt[:] = [(c.id, c.text) for c in r[1]]
                return r
            generation.build_messages = spy
            try:
                row = figdesc_ab.ask_arm(sc, router, q, "B")   # production path (no cap wrapper); Qdrant sc.B = text + figdesc
            except Exception as e:  # noqa: BLE001
                row = {"id": q["id"], "arm": arm, "error": f"{type(e).__name__}: {str(e)[:300]}"}
                print("ERROR", row, flush=True)
            finally:
                generation.build_messages = orig
            if "error" not in row:
                row["arm"] = arm
                facts = (qd.get(q["id"]) or {}).get("key_facts") or []
                row["fact_hits"] = [any(i.startswith(f["document_id"] + ":") and quote_coverage(f["quote"], t) >= THRESH - 1e-9
                                        for i, t in used_txt) for f in facts]
                row["build_in_context"] = [{"chunk": i, "lead_in_in_chunk": LEAD_IN in t} for i, t in used_txt if BUILD_MARK in t]
            with rf.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(q["id"], arm, row.get("fact_hits"), row.get("build_in_context"), flush=True)
        for c in (sc.A, sc.B):
            c.close()


def load_results():
    return {(r["id"], r["arm"]): r for r in load_jsonl(OUT / "results.jsonl") if not r.get("error")}


def cmd_report(a):
    L = ["# layout_real_ab: B0 / B2 / B3, real pipeline, Ark Nova + Pandemic", "",
         f"Run: {OUT.relative_to(ROOT).as_posix()} (config.yaml, results.jsonl). Experiment: experiments/layout_figure_split.yaml amendment_1.",
         "Scratch DB per variant built with the app ingest code; figdesc chunks (product filter) in all arms; no understanding layers "
         "(not in the scratch DB, equal for all arms). hrag_questions.jsonl holds no Ark Nova / Pandemic questions.", ""]
    res = load_results()
    qs = questions()
    L += ["## (a) gold facts in the model context (quality_demo, 34 facts; rule >= 80% quote words)", "", "| arm | facts in context |", "|---|---|"]
    for arm in VARIANTS:
        hits = [h for q in qs for h in (res.get((q["id"], arm)) or {}).get("fact_hits", [])]
        L.append(f"| {arm} | {sum(hits)}/{len(hits)} |")
    L += ["", "## (b) chunk purity (best chunk holding each gold quote)", "",
          "| arm | chunks | holds quote | mean boxes | mean outside share |", "|---|---|---|---|---|"]
    for v in VARIANTS:
        make_chunks_only(v)
        h, n, bx, out = summarize_purity(v)
        L.append(f"| {v} | {sum(len(c) for c in CHUNKS[v].values())} | {h}/{n} | {bx:.3f} | {out:.3f} |")
    L += ["", "## Ark Nova Build case (chunk with the upgrade-only paragraph)", ""]
    for v in VARIANTS:
        info = build_info(CHUNKS[v]["ark-nova"])
        L += [f"### {v}", "", f"- chunk: {info.get('chunk')}; section_path: {' > '.join(info.get('section_path', []))}",
              f"- upgrade lead-in ('{LEAD_IN}...') in the same chunk: {info.get('lead_in_in_chunk')}",
              f"- text just before 'In addition, ...': {info.get('preceding')!r}", ""]
    L += ["## Build questions: chunk with the upgrade-only paragraph in the model context", "",
          "| question | arm | chunk | lead-in in chunk |", "|---|---|---|---|"]
    for q in qs:
        if q["game"] != "Ark Nova":
            continue
        for arm in VARIANTS:
            for b in (res.get((q["id"], arm)) or {}).get("build_in_context", []):
                L.append(f"| {q['id']} | {arm} | {b['chunk']} | {b['lead_in_in_chunk']} |")
    (ROOT / "reports" / "system" / "layout_real_ab.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


def cmd_pairs(a):
    res = load_results()
    qs = [q for q in questions() if all((q["id"], v) in res for v in VARIANTS)]
    rnd = random.Random(20261118)
    key, L = {}, ["# Blind answers: layout variants (answers 1 / 2 / 3 per question, order random)", "",
                  "For each question: rank the answers (correct, complete, clear); note any wrong statement.", ""]
    for n, q in enumerate(qs, 1):
        order = list(VARIANTS)
        rnd.shuffle(order)
        key[f"P{n:02d}"] = {"id": q["id"], **{str(i + 1): v for i, v in enumerate(order)}}
        L += [f"## P{n:02d} - {q['game']}", "", f"**Question:** {q['text']}", ""]
        if q.get("gold"):
            L += [f"**Gold (rulebook):** {q['gold']}", ""]
        for i, v in enumerate(order, 1):
            L += [f"### Answer {i}", "", res[(q["id"], v)]["answer"], ""]
    (ROOT / "annotations" / "layout_pairs.md").write_text("\n".join(L), encoding="utf-8")
    (ROOT / "annotations" / "layout_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8")
    print("pairs:", len(key))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["chunks", "run", "report", "pairs"])
    ap.add_argument("--ids", default="")
    ap.add_argument("--arms", default="B0,B2,B3")
    a = ap.parse_args()
    {"chunks": cmd_chunks, "run": cmd_run, "report": cmd_report, "pairs": cmd_pairs}[a.cmd](a)
