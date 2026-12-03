"""Offline calibration of confidence for variant B (verbatim fragment on term click). Config: experiments/term_hint_confidence.yaml.
No LLM calls; reranker (GPU/CPU) + PDF text only.   python scripts/term_hint_confidence.py [--features-only]"""
from __future__ import annotations

import itertools
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "src", ROOT / "app" / "backend", ROOT / "scripts"):
    sys.path.insert(0, str(p))

import numpy as np  # noqa: E402

from ragrules.textnorm import normalize  # noqa: E402

RUN1 = ROOT / "runs" / "2026-10-11_term_on_demand" / "results.json"
RUN2 = ROOT / "runs" / "2026-10-11_term_on_demand_v2" / "results.json"
OUT = ROOT / "reports" / "system" / "term_hint_confidence.md"
FEAT = ROOT / "reports" / "tables" / "term_hint_features.csv"
S, P, N = "so", "part", "no"   # right / partly / wrong (verifier grades of the explanation)

# iteration 1: 28 graded pairs (term_on_demand_check.md table)
G1 = {"Catan": {"knight card": S, "settlement": P, "victory point card": S, "bank": S, "longest road": S, "harbor": S,
                "victory points": S, "development card": S, "robber": S, "maritime trade": S},
      "Dominion": {"action": S, "moat": P, "throne room": S, "victory points": P, "feast": P, "attack": S, "discard pile": S, "smithy": S},
      "Scythe": {"combat card": P, "worker": P, "territory": S, "encounter": S, "technology cube": S, "deploy": S, "mech": S,
                 "oil": S, "character": S, "move": S}}
# iteration 2: 38 pairs (term_on_demand_v2_check.md). For the 6 'unsupported' pairs the grade is of the RAW explanation:
# action/supply(Dom)/throne room/faction = wrong; outbreak = partly (almost right); research station = right.
G2 = {"Catan": {"domestic trade": S, "harbor": S, "maritime trade": S, "resource card": S, "settlement": S, "victory points": S,
                "victory point card": S, "supply": P},
      "Dominion": {"action": N, "feast": P, "smithy": S, "supply": N, "throne room": N, "victory points": S},
      "Pandemic": {"cure": P, "event card": S, "outbreak": P, "research station": S, "scientist": S},
      "Scythe": {"combat": S, "combat card": S, "encounter": S, "mech": S, "popularity": S, "power track": S, "territory": S,
                 "faction": N, "power dial": P},
      "Wingspan": {"action cube": P, "bird card": P, "bonus card": S, "food token": P, "player mat": P},
      "Game of Thrones HBO": {"challenge": S, "house banner": S, "kneeling position": S, "power counter": S, "standing position": S}}

DEF = re.compile(r"\b(is|are|means|mean|refers? to|is called|are called|known as|represents?|represented by|defined as)\b|:|— це|означає", re.I)


def stem(w: str) -> str:
    w = w.lower()
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("es") and len(w) > 4 and w[-3] in "sxz":
        return w[:-2]
    if w.endswith("s") and len(w) > 3 and not w.endswith("ss"):
        return w[:-1]
    return w


def stems(t: str) -> list[str]:
    return [stem(w) for w in normalize(t).split()]


def find_sub(tw: list[str], ws: list[str]) -> list[int]:
    n = len(tw)
    return [i for i in range(len(ws) - n + 1) if ws[i:i + n] == tw] if n else []


def sentences(q: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", q.replace("\n", " ").strip()) if s]


def feats(term, quote, doc, page, pages, rr_top1, rr_quote):
    f = dict(quote_ok=bool(quote and doc and page), term_in_quote=False, def_pattern=False, single_sentence=False,
             quote_words=0, rr_top1=rr_top1, rr_quote=rr_quote, mentions=0)
    if not f["quote_ok"]:
        return f
    tw = stems(term)
    qw = [stem(w) for w in normalize(quote).split()]
    f["quote_words"] = len(qw)
    f["term_in_quote"] = bool(find_sub(tw, qw))
    sents = sentences(quote)
    f["single_sentence"] = len(sents) <= 1
    f["def_pattern"] = any(find_sub(tw, [stem(w) for w in normalize(s).split()]) and DEF.search(s) for s in sents)
    txt = pages[page - 1] if 1 <= page <= len(pages) else ""
    f["mentions"] = len(find_sub(tw, [stem(w) for w in normalize(txt).split()]))
    return f


def collect():
    from sqlalchemy import select
    from sqlalchemy.orm import sessionmaker
    import glossary_v3 as v3
    from rulesapp import models as m
    from rulesapp.db import get_engine
    from rulesapp.qa import retrieval
    from ragrules.eval.evidence_check import quote_coverage
    rows = []
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as db:
        for split, path, G in (("train", RUN1, G1), ("heldout", RUN2, G2)):
            res = json.loads(path.read_text(encoding="utf-8"))
            for game, terms in G.items():
                gm = db.scalar(select(m.Game).where(m.Game.title == game))
                ex = {e["original"].lower(): e for e in res[game]["explanations"].values()}
                for term, grade in terms.items():
                    e = ex[term]
                    quote, doc, page = e.get("quote"), e.get("document_id"), e.get("page")
                    if e.get("status") == "not_confirmed":
                        quote = None
                    r = retrieval.retrieve(db, gm.id, [], f"{e['original']} definition meaning", mode="dense", budget_tokens=2000)
                    top1 = r.candidates[0].rerank_score if r.candidates else None
                    rq = None
                    if quote:
                        best = max(((quote_coverage(quote, c.text), c.rerank_score) for c in r.candidates), default=(0, None),
                                   key=lambda x: (x[0] >= 0.8, x[1] if x[1] is not None else -1e9))
                        rq = best[1] if best[0] >= 0.8 else None
                    pages = v3.pdf_pages(doc, {}) if doc else []
                    f = feats(e["original"], quote, doc, page, pages, top1, rq)
                    rows.append(dict(split=split, game=game, term=e["original"], grade=grade, status=e.get("status"), quote=quote,
                                     page=page, expl=e.get("definition_uk") or e.get("raw_definition_uk"), **f))
    return rows


# ------------------------------------------------------------------------------------------------ rules
def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def conditions(train):
    q = [0.2, 0.4, 0.5, 0.6, 0.8]
    t1 = [r["rr_top1"] for r in train if r["rr_top1"] is not None]
    t2 = [r["rr_quote"] for r in train if r["rr_quote"] is not None]
    C = {"term_in_quote": lambda r: r["term_in_quote"], "def_pattern": lambda r: r["def_pattern"],
         "single_sentence": lambda r: r["single_sentence"]}
    for t in (20, 30, 40, 60):
        C[f"quote_words<={t}"] = lambda r, t=t: 0 < r["quote_words"] <= t
    for x in q:
        a = float(np.quantile(t1, x)); b = float(np.quantile(t2, x))
        C[f"rr_top1>={a:.2f}(q{x})"] = lambda r, a=a: r["rr_top1"] is not None and r["rr_top1"] >= a
        C[f"rr_quote>={b:.2f}(q{x})"] = lambda r, b=b: r["rr_quote"] is not None and r["rr_quote"] >= b
    for n in (1, 2, 3, 5):
        C[f"mentions>={n}"] = lambda r, n=n: r["mentions"] >= n
    return C


def evaluate(rule, rows):
    sh = [r for r in rows if r["quote_ok"] and all(c(r) for c in rule)]
    return dict(n=len(rows), shown=len(sh), right=sum(r["grade"] == S for r in sh), cov=len(sh) / len(rows) if rows else 0,
                prec=(sum(r["grade"] == S for r in sh) / len(sh)) if sh else float("nan"))


def main():
    rows = collect()
    FEAT.parent.mkdir(parents=True, exist_ok=True)
    keys = ["split", "game", "term", "grade", "status", "page", "quote_ok", "term_in_quote", "def_pattern", "single_sentence",
            "quote_words", "rr_top1", "rr_quote", "mentions"]
    FEAT.write_text("\n".join([",".join(keys)] + [",".join(str(round(r[k], 3) if isinstance(r[k], float) else r[k]) for k in keys)
                                                  for r in rows]), encoding="utf-8")
    tr = [r for r in rows if r["split"] == "train"]
    ho = [r for r in rows if r["split"] == "heldout"]
    C = conditions(tr)
    names = list(C)
    cands = [()] + [(n,) for n in names] + list(itertools.combinations(names, 2))
    table = []
    for cn in cands:
        rule = [C[n] for n in cn]
        a, b = evaluate(rule, tr), evaluate(rule, ho)
        table.append((cn, a, b))
    ok = [(cn, a, b) for cn, a, b in table if a["shown"] and b["shown"] and a["prec"] >= 0.90 and b["prec"] >= 0.85]
    # coverage objective: max of the pooled coverage (train+heldout shown / all); the acceptance check uses both sets
    def key(x):
        cn, a, b = x
        return (-(a["shown"] + b["shown"]), -b["prec"], len(cn))
    ok.sort(key=key)
    chosen = ok[0] if ok else None
    L = ["# Term hint confidence (variant B), offline calibration", "",
         "Config: `experiments/term_hint_confidence.yaml` (written before the search). Script: `scripts/term_hint_confidence.py`. "
         "Features: `reports/tables/term_hint_features.csv`. No LLM calls. Labels = verifier grades of the explanation "
         "(strict: right = 'так'). Train = iteration 1 (28 pairs), heldout = iteration 2 (38 pairs).", "",
         f"Baseline (show for every term with a verified quote): train {evaluate([], tr)['right']}/{evaluate([], tr)['shown']}, "
         f"heldout {evaluate([], ho)['right']}/{evaluate([], ho)['shown']}.", "",
         "Reranker: query `<term> definition meaning`, dense retrieval of the pilot stack (top-30, bge-reranker-v2-m3), "
         "`rr_top1` = best candidate, `rr_quote` = the candidate containing the quote.", "",
         "## Single feature -> precision / coverage (right = strict)", "",
         "| condition | train shown | train precision | train cov | heldout shown | heldout precision | heldout cov |", "|---|---|---|---|---|---|---|"]
    f = lambda x: "n/a" if x != x else f"{x:.0%}"
    for cn, a, b in table:
        if len(cn) == 1:
            L.append(f"| {cn[0]} | {a['shown']} | {a['right']}/{a['shown']} = {f(a['prec'])} | {a['cov']:.0%} | {b['shown']} | "
                     f"{b['right']}/{b['shown']} = {f(b['prec'])} | {b['cov']:.0%} |")
    L += ["", f"Rules of the family satisfying the yaml (prec train >= 90% and heldout >= 85%): **{len(ok)}** of {len(table)}.", ""]
    if ok:
        L += ["Top 8 by selection rule:", "", "| rule | train | heldout |", "|---|---|---|"]
        for cn, a, b in ok[:8]:
            L.append(f"| {' AND '.join(cn) or '(none)'} | {a['right']}/{a['shown']} ({a['cov']:.0%}) | {b['right']}/{b['shown']} ({b['cov']:.0%}) |")
    # best by heldout-independent view: show best-effort rules even when not satisfying
    near = sorted([x for x in table if x[1]["shown"] and x[2]["shown"]], key=lambda x: -(min(x[1]["prec"], x[2]["prec"] + 0.05)))[:5]
    L += ["", "Best-effort rules by min(precision) regardless of coverage (for context):", "", "| rule | train | heldout |", "|---|---|---|"]
    for cn, a, b in near:
        L.append(f"| {' AND '.join(cn)} | {a['right']}/{a['shown']} ({a['cov']:.0%}) | {b['right']}/{b['shown']} ({b['cov']:.0%}) |")
    L += ["", "## Chosen rule", ""]
    verdict = "NO"
    if chosen:
        cn, a, b = chosen
        rule = [C[n] for n in cn]
        accept = a["cov"] >= 0.25 and b["cov"] >= 0.25
        verdict = "YES" if accept else "NO (coverage < 25%)"
        L += [f"`{' AND '.join(cn) or '(none)'}` (precondition quote_ok). Train: precision {a['right']}/{a['shown']} = {f(a['prec'])} "
              f"(Wilson 95% {wilson(a['right'], a['shown'])[0]:.0%}-{wilson(a['right'], a['shown'])[1]:.0%}), coverage {a['cov']:.0%}. "
              f"Heldout: precision {b['right']}/{b['shown']} = {f(b['prec'])} "
              f"(Wilson {wilson(b['right'], b['shown'])[0]:.0%}-{wilson(b['right'], b['shown'])[1]:.0%}), coverage {b['cov']:.0%}.",
              f"Acceptance (coverage >= 25% on both sets): **{verdict}**.", "",
              "Caveat: the rule was chosen from ~%d candidates on 66 pairs in total; heldout is used in the selection (as pre-registered), "
              "so the numbers are optimistic." % len(table), "",
              "### Shown / hidden examples", "", "| set | shown | game | term | grade | rr_top1 | words | quote |", "|---|---|---|---|---|---|---|---|"]
        for sp, rr in (("train", tr), ("heldout", ho)):
            sh = [r for r in rr if r["quote_ok"] and all(c(r) for c in rule)]
            hd = [r for r in rr if r not in sh]
            for tag, lst in (("shown", sh[:5]), ("hidden", hd[:6])):
                for r in lst:
                    qq = (r["quote"] or "-").replace("\n", " ").replace("|", "/")[:110]
                    rt = "-" if r["rr_top1"] is None else f"{r['rr_top1']:.2f}"
                    L.append(f"| {sp} | {tag} | {r['game']} | {r['term']} | {r['grade']} | {rt} | {r['quote_words']} | {qq} |")
        # extra report: explanation quality pass vs fail
        L += ["", "## Extra: quality of EXPLANATIONS (uk) for pairs that pass vs fail the chosen rule", "",
              "Not used in selection. strict = share 'так'; half = ('так' + 0.5 'част') share.", "",
              "| set | group | n | так | част | ні | strict | with partial = half |", "|---|---|---|---|---|---|---|---|"]
        for sp, rr in (("train", tr), ("heldout", ho)):
            sh = [r for r in rr if r["quote_ok"] and all(c(r) for c in rule)]
            hd = [r for r in rr if r not in sh]
            for tag, lst in (("pass", sh), ("fail", hd)):
                n = len(lst); s_ = sum(r["grade"] == S for r in lst); p_ = sum(r["grade"] == P for r in lst); w_ = sum(r["grade"] == N for r in lst)
                L.append(f"| {sp} | {tag} | {n} | {s_} | {p_} | {w_} | {f(s_ / n) if n else 'n/a'} | {f((s_ + .5 * p_) / n) if n else 'n/a'} |")
    else:
        L += ["No rule of the declared family satisfies the yaml.", "", "## Extra: explanation quality pass vs fail", "",
              "No rule was chosen; the table below is ILLUSTRATIVE for the two reranker thresholds with coverage >= 25% / ~21% "
              "(NOT selected; train precision < 90%). strict = share 'so'; half = so + 0.5 part.", "",
              "| rule | set | group | n | right | part | wrong | strict | half |", "|---|---|---|---|---|---|---|---|---|"]
        for nm in [n for n in names if n.startswith("rr_top1") and ("q0.6" in n or "q0.8" in n)]:
            rule = [C[nm]]
            for sp, rr in (("train", tr), ("heldout", ho)):
                sh = [r for r in rr if r["quote_ok"] and all(c(r) for c in rule)]
                hd = [r for r in rr if r not in sh]
                for tag, lst in (("pass", sh), ("fail", hd)):
                    n = len(lst); s_ = sum(r["grade"] == S for r in lst); p_ = sum(r["grade"] == P for r in lst); w_ = sum(r["grade"] == N for r in lst)
                    L.append(f"| {nm} | {sp} | {tag} | {n} | {s_} | {p_} | {w_} | {f(s_ / n) if n else 'n/a'} | {f((s_ + .5 * p_) / n) if n else 'n/a'} |")
    L += ["", f"## Conclusion", "", f"Rule satisfying the yaml: **{'yes' if chosen else 'no'}**; feature accepted (coverage >= 25%): **{verdict}**."]
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(OUT, "ok rules:", len(ok), "chosen:", chosen and chosen[0])


if __name__ == "__main__":
    main()
