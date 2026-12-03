"""Figure descriptions (experiments/figure_descriptions.yaml): detect figure regions, describe each with the vision model
(router, mode=system, role content, one request per region), check numbers, write results + report.

  python scripts/figdesc_run.py detect   [--games ark-nova,pandemic]     # no LLM: regions + counts per page, crops to cache/figdesc/
  python scripts/figdesc_run.py describe [--games ...] [--limit N]       # LLM; resumes (done region ids skipped)
  python scripts/figdesc_run.py report                                   # reports/system/figure_descriptions.md from results.jsonl
Out: runs/<date>_figdesc/{config.yaml,results.jsonl,summary.md}. The live app DB / Qdrant are not touched. Crops (cache/) and the
PDF are never committed."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]

import pymupdf  # noqa: E402

RUN = ROOT / "runs" / "2026-11-17_figdesc"
CROPS = ROOT / "cache" / "figdesc"
GAMES = ["ark-nova", "pandemic"]


def regions_for(game: str) -> tuple[list, dict]:
    from ragrules.parsing.pymupdf_layout import PyMuPDFLayoutParser, is_label_cluster
    from rulesapp.figdesc import detect as D
    pdf = ROOT / "data" / "pdfs" / f"{game}.pdf"
    out, per_page = [], {}
    with pymupdf.open(str(pdf)) as doc:
        lay = PyMuPDFLayoutParser()._layout_pages(pdf, list(range(1, doc.page_count + 1)))
        for pno in range(1, doc.page_count + 1):
            page = doc[pno - 1]
            boxes = lay.get(pno, [])
            lb = [(b["x0"], b["y0"], b["x1"], b["y1"]) for b in boxes
                  if b["boxclass"] == "text" and is_label_cluster(b.get("textlines") or [])]
            regs, cnt = D.detect_page(page, pno, boxes, lb)
            titles = [(b["y1"], " ".join(s["text"].strip() for l in (b.get("textlines") or []) for s in l.get("spans", []))
                       .strip()) for b in boxes if b["boxclass"] in ("title", "section-header")]
            for i, r in enumerate(regs):
                D.attach_context(page, r, titles)
                d = CROPS / game
                d.mkdir(parents=True, exist_ok=True)
                (d / f"p{pno}_r{i}.png").write_bytes(D.render_crop(page, r.bbox))
            per_page[pno] = {"candidates": cnt, "regions": len(regs)}
            out += [(i, r) for i, r in enumerate(regs)]
    return out, per_page


def rid(game, r, i):
    return f"{game}:figdesc:p{r.page}r{i}"


def load_results() -> list[dict]:
    p = RUN / "results.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def cmd_detect(a):
    for g in a.games:
        regs, pp = regions_for(g)
        print(g, "regions:", len(regs))
        for p, v in pp.items():
            print("  page", p, v)


def cmd_describe(a):
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from rulesapp.deps import make_router
    from rulesapp.figdesc import describe as F
    router = make_router()
    model = router.model_for("content")
    RUN.mkdir(parents=True, exist_ok=True)
    done = {r["id"] for r in load_results()}
    n_req = 0
    stop = False
    for g in a.games:
        if stop:
            break
        regs, pp = regions_for(g)
        with pymupdf.open(str(ROOT / "data" / "pdfs" / f"{g}.pdf")) as doc:
            ptext = {p: doc[p - 1].get_text() for p in range(1, doc.page_count + 1)}
        for i, r in regs:
            _id = rid(g, r, i)
            if _id in done:
                continue
            if a.limit and n_req >= a.limit:
                stop = True
                break
            png = (CROPS / g / f"p{r.page}_r{i}.png").read_bytes()
            row = {"id": _id, "game": g, "document_id": g, "page": r.page, "bbox": list(r.bbox), "sources": r.sources,
                   "title": r.title, "n_context_words": len(r.context.split()), "png_bytes": len(png)}
            msgs = F.build_messages(png, r)
            t0 = time.time()
            try:
                resp = router.complete(model, msgs, F.MAX_COMPLETION, "figdesc", temperature=0, use_cache=True,
                                       allow_fallback=False, max_wait_s=90)   # the chat model keeps its own quota
                n_req += 1
                d = F.parse_reply(resp.text)
                row.update(model=resp.model, tokens={"prompt": resp.prompt_tokens, "completion": resp.completion_tokens},
                           latency_s=round(time.time() - t0, 1), raw=resp.text if d is None else None)
                if d is None:
                    row["parse_failed"] = True
                else:
                    row.update(F.check_description(d, ptext[r.page], r.context))
            except Exception as e:  # noqa: BLE001
                row["error"] = f"{type(e).__name__}: {str(e)[:200]}"
                print("ERROR", _id, row["error"])
                if "Daily" in row["error"] or "Exhausted" in row["error"]:
                    stop = True
                    break
            with (RUN / "results.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(_id, row.get("relevant"), row.get("unverified_numbers"), flush=True)
    import yaml
    cfg = {"experiment": "figure_descriptions", "yaml": "experiments/figure_descriptions.yaml", "model_role": "content",
           "model": model, "prompt_version": F.PROMPT_VERSION, "games": a.games, "date": dt.date.today().isoformat()}
    (RUN / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")


def cmd_report(a):
    rows = [r for r in load_results() if not r.get("error")]
    L = ["# Figure descriptions (index-time, vision model)", "",
         "Run: runs/2026-11-17_figdesc (results.jsonl). Rules: experiments/figure_descriptions.yaml. Descriptions are model text, "
         "never verbatim quotes. `numbers?` lists numbers of the description that the page text layer does not contain "
         "(a visible count / numeral the text layer lacks: to be checked by eye).", ""]
    for g in GAMES:
        gr = [r for r in rows if r["game"] == g]
        rel = [r for r in gr if r.get("keep")]
        okn = [r for r in rel if r.get("number_check")]
        L += [f"## {g}", "", f"regions {len(gr)}; kept (relevant, valid) {len(rel)}; number check passed {len(okn)}/{len(rel)}", ""]
        for r in gr:
            if r.get("parse_failed"):
                L.append(f"- p{r['page']} {r['id']}: PARSE FAILED")
                continue
            tag = "KEPT" if r.get("keep") else ("not relevant" if not r.get("relevant") else "dropped (length/language)")
            L.append(f"- **p{r['page']}** `{r['id']}` bbox {r['bbox']} [{tag}] model {r.get('model')}")
            if r.get("relevant"):
                L.append(f"  - {r['description']}")
                if r.get("unverified_numbers"):
                    L.append(f"  - numbers? {r['unverified_numbers']}")
                if r.get("uncertain"):
                    L.append(f"  - uncertain: {r['uncertain']}")
        L.append("")
    out = ROOT / "reports" / "system" / "figure_descriptions.md"
    out.write_text("\n".join(L), encoding="utf-8")
    rel = [r for r in rows if r.get("keep")]
    (RUN / "summary.md").write_text(
        f"# figdesc run\n\nregions described: {len(rows)}; kept: {len(rel)}; number check ok: "
        f"{sum(1 for r in rel if r.get('number_check'))}/{len(rel)}\n\nFull list: reports/system/figure_descriptions.md\n",
        encoding="utf-8")
    print(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["detect", "describe", "report"])
    ap.add_argument("--games", default=",".join(GAMES))
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    a.games = [x for x in a.games.split(",") if x]
    {"detect": cmd_detect, "describe": cmd_describe, "report": cmd_report}[a.cmd](a)
