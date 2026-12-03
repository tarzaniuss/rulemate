"""Forum experiment: analysis AFTER Vadym filled annotations/forum_review.md.

  python scripts/forum_exp_analyze.py [--run runs/<date>_forum_exp] [--sheet annotations/forum_review.md]
                                      [--key annotations/forum_review_key.json] [--out reports/forum_exp.md]

Reads the ratings (корисно / по темі / хибно), maps letters to configurations with the hidden key, and writes
reports/forum_exp.md (shares + Wilson 95% CI per source and language, tokens, time, share of questions with a
relevant source, helped/hurt lists, decision by experiments/forum.yaml) and reports/tables/forum_exp_ratings.csv.
Only human ratings are used. No network, no LLM."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import yaml  # noqa: E402

from ragrules.forum import analysis as an  # noqa: E402
from ragrules.forum import review as rv  # noqa: E402


def pct(t) -> str:
    return "n/a" if t[0] != t[0] else f"{100 * t[0]:.0f}% [{100 * t[1]:.0f}, {100 * t[2]:.0f}]"


def build_report(records, rows, rule, run_id: str, n_unrated: int, dev_questions=()) -> str:
    summ = an.summarize(rows, rule)
    cost = an.cost_stats(records)
    helped, hurt = an.helped_hurt(rows)
    L = [f"# Forum experiment: does a forum help when the PDF does not answer?", "",
         f"Run `{run_id}`. Ratings by Vadym (three labels); Wilson 95% CI in brackets, percent. Population: "
         f"questions where the PDF failed (best reranker score below the threshold or refusal): "
         f"{cost['n_triggered']} of {cost['n_all']} processed; unrated answers (excluded): {n_unrated}. "
         "No LLM-judge ratings are used.", "",
         f"Rule (experiments/forum.yaml, fixed before the run): useful >= {rule['useful_min']:.0%} and harmful <= "
         f"{rule['harmful_max']:.0%}, judged by CI: PASS = useful lower bound >= {rule['useful_min']:.0%} and harmful "
         f"upper bound <= {rule['harmful_max']:.0%}; FAIL = useful upper bound < {rule['useful_min']:.0%} or harmful "
         f"lower bound > {rule['harmful_max']:.0%}; else BORDERLINE (add ~20 questions); n < {rule['min_n']} = INSUFFICIENT.", "",
         "| config | language | n | useful | on topic, no answer | harmful | status |", "|---|---|---|---|---|---|---|"]
    for s in summ:
        L.append(f"| {s['config']} | {s['lang']} | {s['n']} | {pct(s['useful'])} | {pct(s['ontopic'])} | "
                 f"{pct(s['harmful'])} | {s['status']} |")
    L += ["", "## Decision", ""]
    for cfg in ("bgg_only", "se_only", "both"):
        by = {s["lang"]: s["status"] for s in summ if s["config"] == cfg}
        note = ""
        if by["all"] == "PASS" and "FAIL" in (by["en"], by["uk"]):
            note = " (but FAIL in one language - see table)"
        L.append(f"- **{cfg}**: {by['all']}{note} (EN {by['en']}, UA {by['uk']})")
    st = {s["config"]: s["status"] for s in summ if s["lang"] == "all"}
    if any(v == "BORDERLINE" for v in st.values()):
        L.append("- At least one source is on the boundary: add about 20 questions and re-run the analysis.")
    elif all(st[c] == "FAIL" for c in ("bgg_only", "se_only", "both")):
        L.append("- Negative result: no forum configuration meets the criteria; it is reported as such.")
    elif any(v == "INSUFFICIENT" for v in st.values()):
        L.append("- Not enough rated questions for a decision.")
    L += ["", "## Cost and coverage (triggered questions)", "",
          f"- mean tokens per question (rewrite + all distinct generations, prompt + completion): {cost['mean_tokens']:.0f}",
          f"- mean wall time per question: {cost['mean_total_s']:.1f} s (of which forum retrieval {cost['mean_retrieval_s']:.1f} s)",
          f"- forum fragments found: BGG {cost['fragments_found']['bgg']:.0%}, "
          f"SE {cost['fragments_found']['se']:.0%} of triggered questions"]
    L += ["", "## Source relevant (rated `корисно` or `по темі`) among triggered questions", ""]
    for cfg in ("bgg_only", "se_only", "both"):
        rs = [r for r in rows if r["config"] == cfg and r["rating"]]
        k = sum(r["rating"] in ("useful", "ontopic") for r in rs)
        L.append(f"- {cfg}: {an.wilson(k, len(rs))[0]:.0%} ({k}/{len(rs)})" if rs else f"- {cfg}: n/a")
    cs = an.citation_sources(records)
    L += ["", "## Citations by the source that confirmed them", "",
          "Source = the context fragment containing >= 80% of the quote words (best coverage over all fragments), not the "
          "document id written by the model. Counted over distinct generated answers of triggered questions.", "",
          "| config | answers | with citation | with forum citation | pdf | bgg | se | unverified |",
          "|---|---|---|---|---|---|---|---|"]
    for name in ("pdf_only", "bgg_only", "se_only", "both"):
        d = cs.get(name)
        if d:
            L.append(f"| {name} | {d['answers']} | {d['with_citation']} | {d['with_forum_citation']} | {d['pdf']} | "
                     f"{d['bgg']} | {d['se']} | {d['unverified']} |")
    L += ["", "## Helped / hurt (forum configuration vs pdf_only, per question)", "",
          f"Helped (forum answer `корисно`, pdf_only was not): {len(helped)}"]
    L += [f"- {q} / {c} (pdf_only: {b or 'unrated'})" for q, c, b in helped]
    L += ["", f"Hurt (forum answer `хибно`, pdf_only was not): {len(hurt)}"]
    L += [f"- {q} / {c} (pdf_only: {b or 'unrated'})" for q, c, b in hurt]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", help="run directory (default: the newest runs/*_forum_exp)")
    ap.add_argument("--config", default="experiments/forum.yaml")
    ap.add_argument("--sheet", default="annotations/forum_review.md")
    ap.add_argument("--key", default="annotations/forum_review_key.json")
    ap.add_argument("--out", default="reports/forum_exp.md")
    ap.add_argument("--tables", default="reports/tables/forum_exp_ratings.csv")
    a = ap.parse_args(argv)
    run = Path(a.run) if a.run else sorted((ROOT / "runs").glob("*_forum_exp"))[-1]
    run = run if run.is_absolute() else ROOT / run
    ycfg = yaml.safe_load((ROOT / a.config).read_text(encoding="utf-8"))
    rule = ycfg["decision"]
    records = [json.loads(x) for x in (run / "forum_state.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    key = json.loads((ROOT / a.key).read_text(encoding="utf-8"))
    parsed = rv.parse_review((ROOT / a.sheet).read_text(encoding="utf-8"))
    rows = an.collect_ratings(records, key, parsed)
    n_unrated = sum(1 for qid, lt in key["questions"].items() for l in lt if (parsed.get(qid) or {}).get(l) is None)
    if n_unrated == sum(len(v) for v in key["questions"].values()):
        print("No ratings found in the sheet yet.")
        return 2
    out = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_report(records, rows, rule, run.name, n_unrated, ycfg.get('dev_questions', [])), encoding="utf-8")
    tp = Path(a.tables) if Path(a.tables).is_absolute() else ROOT / a.tables
    tp.parent.mkdir(parents=True, exist_ok=True)
    with tp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["question_id", "language", "config", "rating"])
        w.writeheader()
        w.writerows(rows)
    print(f"written {out} and {tp}; unrated answers: {n_unrated}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
