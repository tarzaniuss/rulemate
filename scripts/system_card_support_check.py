"""Sentence-support statistics of the stored overview/checklist content rows (NO LLM; real bge-m3 on GPU).

For the latest stored row of every (game, kind, lang) it splits every section/item into sentences and scores each against the
section's own citations (quote_translation, else the verbatim quote; qa/cite_align.support_scores, threshold
content/support.THRESHOLD). Sentences of sections without a verified quote are 'unchecked'.
Writes a markdown report (+ a json sidecar with the per-row numbers, used for before/after comparisons).

  python scripts/system_card_support_check.py --out reports/system/card_support_check_before.md
  python scripts/system_card_support_check.py --only ark-nova:overview,wingspan:checklist --out ..._after.md \
         --compare reports/system/card_support_check_before.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app" / "backend"), str(ROOT / "src")]

import numpy as np  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402


def units_of(kind: str, js: dict) -> list[dict]:
    items = js.get("paragraphs") if kind == "overview" else js.get("items")
    out = []
    for it in items or []:
        cits = []
        if (it.get("quote") or "").strip():
            cits.append({"quote": it["quote"], "quote_translation": it.get("quote_translation")})
        for e in it.get("extra_quotes") or []:
            cits.append({"quote": e["quote"], "quote_translation": e.get("quote_translation")})
        out.append({"heading": it.get("heading"), "text": it["text"], "cits": cits})
    return out


def analyse(kind: str, js: dict, embed, thr: float) -> dict:
    from rulesapp.content import support
    sents = []        # (section index, sentence, score|None, citation)
    for i, u in enumerate(units_of(kind, js)):
        if not u["cits"]:
            for s, _ in support.sentence_scores(u["text"], [], embed, thr):
                sents.append((i, s, None, None))
            continue
        for s, sc in support.sentence_scores(u["text"], u["cits"], embed, thr):
            sents.append((i, s, sc, u["cits"][0]["quote"]))
    judged = [x for x in sents if x[2] is not None]
    bad = [x for x in judged if x[2] < thr]
    return {"sentences": len(sents), "judged": len(judged), "unchecked": len(sents) - len(judged), "below": len(bad),
            "share_below": round(len(bad) / len(judged), 4) if judged else 0.0,
            "scores": [round(float(x[2]), 4) for x in judged],
            "worst": [{"section": x[0], "sentence": x[1], "score": round(float(x[2]), 4), "citation": x[3]}
                      for x in sorted(bad, key=lambda x: x[2])[:10]],
            "all": [{"section": x[0], "sentence": x[1], "score": None if x[2] is None else round(float(x[2]), 4)}
                    for x in sents]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="", help="comma-separated slug:kind rows (default: all)")
    ap.add_argument("--compare", default="", help="json sidecar of an earlier run: add before/after columns")
    ap.add_argument("--lang", default="uk")
    ap.add_argument("--threshold", type=float, default=None)
    a = ap.parse_args()

    import rulesapp.jobs  # noqa: F401
    from rulesapp import models as m
    from rulesapp.content import support
    from rulesapp.db import get_engine
    from rulesapp.ingest import indexer
    thr = support.THRESHOLD if a.threshold is None else a.threshold
    embed = indexer.get_encoder()
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    rows = {}
    with Session(get_engine()) as db:
        slugs = {g.id: g.slug for g in db.scalars(select(m.Game))}
        for r in db.scalars(select(m.Content).order_by(m.Content.id)):
            if r.kind.value in ("overview", "checklist") and r.lang == a.lang:
                rows[(r.game_id, r.kind.value)] = r         # latest id wins
        res = {}
        for (gid, kind), r in sorted(rows.items(), key=lambda kv: (slugs.get(kv[0][0], ""), kv[0][1])):
            key = f"{slugs.get(gid, gid)}:{kind}"
            if only and key not in only:
                continue
            d = analyse(kind, r.json or {}, embed, thr)
            d.update(prompt_version=r.prompt_version, model=r.model, row_id=r.id, json=r.json)
            res[key] = d
            print(f"{key:40s} sentences={d['sentences']:3d} judged={d['judged']:3d} below={d['below']:3d} "
                  f"share={d['share_below']:.2f} ({r.prompt_version})", flush=True)

    before = json.loads(Path(a.compare).read_text(encoding="utf-8")) if a.compare else {}
    allsc = np.array([s for d in res.values() for s in d["scores"]]) if res else np.array([])
    shares = np.array([d["share_below"] for d in res.values()]) if res else np.array([])
    J = sum(d["judged"] for d in res.values())
    B = sum(d["below"] for d in res.values())
    L = [f"# Card support check ({Path(a.out).stem})", "",
         f"No LLM. Score = cosine(bge-m3) between a sentence and the citations of its own section/item "
         f"(quote_translation, else quote); threshold {thr} (`cite_align.SUPPORT_THRESHOLD`, the chat's weak_support). "
         f"Rows: latest stored `{a.lang}` row per game and kind ({len(res)} rows).", ""]
    if res:
        L += ["## Summary", "",
              f"- sentences judged: {J}; below threshold: {B} ({B / max(J, 1):.1%}); unchecked (no verified quote / too short): "
              f"{sum(d['unchecked'] for d in res.values())}",
              "- sentence score quantiles (all judged): " + ", ".join(
                  f"p{q}={np.percentile(allsc, q):.3f}" for q in (5, 10, 25, 50, 75, 90)) if len(allsc) else "",
              "- share of sentences below the threshold per card: " + ", ".join(
                  f"p{q}={np.percentile(shares, q):.1%}" for q in (10, 25, 50, 75, 90)) + f", max={shares.max():.1%}",
              "- sensitivity (share of judged sentences below): " + ", ".join(
                  f"{t}: {float((allsc < t).mean()):.1%}" for t in (0.45, 0.50, 0.55, 0.60, 0.65, 0.70)) if len(allsc) else "",
              "", "## Per row", "",
              "| row | prompt | model | sentences | judged | below | share below | " + ("before share | " if before else "")
              + "unchecked |", "|---|---|---|--:|--:|--:|--:|" + ("--:|" if before else "") + "--:|"]
        for k, d in res.items():
            b = before.get(k)
            L.append(f"| {k} | {d['prompt_version']} | {d['model']} | {d['sentences']} | {d['judged']} | {d['below']} | "
                     f"{d['share_below']:.1%} | " + (f"{b['share_below']:.1%} ({b['below']}/{b['judged']}) | " if b else "" if not before else "- | ")
                     + f"{d['unchecked']} |")
        L += ["", "## Worst sentences (up to 10 per row, lowest support first)", ""]
        for k, d in res.items():
            if not d["worst"]:
                continue
            L += [f"### {k}", ""]
            for w in d["worst"]:
                L += [f"- {w['score']:.3f} (section {w['section']}): {w['sentence']}",
                      f"  - citation: {(w['citation'] or '')[:300]}"]
            L.append("")
    Path(a.out).write_text("\n".join(x for x in L if x is not None) + "\n", encoding="utf-8")
    side = Path(a.out).with_suffix(".json")
    side.write_text(json.dumps({k: {x: v for x, v in d.items() if x != "json"} for k, d in res.items()},
                               ensure_ascii=False), encoding="utf-8")
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
