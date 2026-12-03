"""experiments/cite_margin.yaml: variants of the margin guard of the citation-adding step on STORED answers (no LLM).

  python scripts/cite_margin_check.py      -> runs/<date>_cite_margin/{config.yaml,results.jsonl,summary.md}
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cite_add_calibrate as cal  # noqa: E402  (loads answers / chunks / embeddings the same way as the calibration)
from rulesapp.qa import cite_align as ca, cite_refine as cr  # noqa: E402

THR = 0.70
TWIN = 0.85
VARIANTS = ["base", "m05", "m03", "twin", "both"]


def chosen(v: str, sims: np.ndarray, pool: list[str], wv: np.ndarray) -> int | None:
    order = np.argsort(-sims)
    best = int(order[0])
    top = float(sims[best])
    if top < THR:
        return None
    rk = next((int(k) for k in order[1:] if not cr._same_place(pool[int(k)], pool[best])), None)
    rival = float(sims[rk]) if rk is not None else 0.0
    margin = {"base": 0.08, "m05": 0.05, "m03": 0.03}.get(v, 0.08)
    if top - rival >= margin:
        return best
    if v == "twin" and rk is not None and float(wv[best] @ wv[rk]) >= TWIN:
        return best
    if v == "both" and rival >= THR:
        return best
    return None


def main() -> None:
    answers = cal.load_answers()
    chunks = cal.load_chunks(sorted({i for r in answers for i in r["_chunk_ids"]}))
    rows = []
    for r in answers:
        text, cs = r["answer"], r["citations"]
        pool = [w for cid in r["_chunk_ids"] if (ch := chunks.get(cid)) for w in cr._windows(ch.text)]
        if not pool:
            continue
        wv = ca._unit(cal.embed(pool))
        for sp in r.get("citation_spans") or []:
            sent = text[sp["start"]:sp["end"]]
            if ca._n_content(sent) < ca.MIN_CONTENT_WORDS:
                continue
            c = cs[sp["citation_indexes"][0]]
            own = cr._windows(c.get("quote") or "")
            if not own or c.get("verified") is False:
                continue
            sv = ca._unit(cal.embed([sent]))[0]
            ov = ca._unit(cal.embed(own))
            sims = wv @ sv
            row = {"file": r["_file"], "cross": bool(c.get("quote_translation")), "sentence": sent[:160]}
            for v in VARIANTS:
                k = chosen(v, sims, pool, wv)
                if k is None:
                    row[v] = None
                    continue
                strict = any(cr._same_place(pool[k], o) for o in own)
                twin = strict or float((ov @ wv[k]).max()) >= TWIN
                row[v] = {"strict": strict, "twin": twin}
            rows.append(row)

    out = ROOT / "runs" / f"{dt.date.today():%Y-%m-%d}_cite_margin"
    out.mkdir(parents=True, exist_ok=True)
    try:
        from ragrules import runmeta
        runmeta.write_config(out, {"experiment": "experiments/cite_margin.yaml", "threshold": THR, "twin": TWIN, "variants": VARIANTS})
    except Exception:  # noqa: BLE001
        (out / "config.yaml").write_text(f"experiment: experiments/cite_margin.yaml\nthreshold: {THR}\ntwin: {TWIN}\n", encoding="utf8")
    with open(out / "results.jsonl", "w", encoding="utf8") as f:
        for x in rows:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    lines = ["# cite_margin (experiments/cite_margin.yaml)\n", f"pairs: {len(rows)} (stored answers: {len(answers)})\n"]
    for cross in (True, False):
        R = [x for x in rows if x["cross"] == cross]
        lines += [f"## {'cross-lingual' if cross else 'same language'}: {len(R)} pairs\n",
                  "| variant | made | strict_correct | twin_correct |", "|---|---|---|---|"]
        for v in VARIANTS:
            made = [x[v] for x in R if x[v]]
            s = sum(m["strict"] for m in made) / len(made) if made else float("nan")
            t = sum(m["twin"] for m in made) / len(made) if made else float("nan")
            lines.append(f"| {v} | {len(made)} | {s:.3f} | {t:.3f} |")
        lines.append("")
    (out / "summary.md").write_text("\n".join(lines), encoding="utf8")
    print("\n".join(lines))
    print(out)


if __name__ == "__main__":
    main()
