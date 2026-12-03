"""Thesis figures (chapters 4-5) from EXISTING tables and results files only. No models, no LLM calls.

  python scripts/make_figures.py [--out reports/figures] [--only fig1,fig3]

For every figure <name> writes <out>/<name>.png (dpi 200, A5-readable width) and <out>/<name>.csv with the plotted
numbers. A figure whose source is missing is skipped and listed at the end. Statistics are reused from
ragrules.eval.retrieval (bootstrap_ci); nothing is recomputed that a table already contains, except the P10 shares
and per-qtype CIs, which come straight from results_common.jsonl.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402,F401
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.eval.retrieval import bootstrap_ci  # noqa: E402

TABLES = ROOT / "reports" / "tables"
RUNS = ROOT / "runs"
# Okabe-Ito colour-blind-safe palette
BLUE, ORANGE, GREEN, VERMILION, SKY, PURPLE, YELLOW, GREY = ("#0072B2", "#E69F00", "#009E73", "#D55E00",
                                                              "#56B4E9", "#CC79A7", "#F0E442", "#7f7f7f")
W = 5.8  # inches, about A5 text width
plt.rcParams.update({"font.size": 8, "axes.titlesize": 9, "axes.labelsize": 8, "legend.fontsize": 7,
                     "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.spines.top": False,
                     "axes.spines.right": False, "figure.dpi": 100})


class Missing(Exception):
    pass


def need(path: Path) -> Path:
    if not path.exists():
        raise Missing(f"missing source {path.relative_to(ROOT)}")
    return path


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in need(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def save(fig, out: Path, name: str, df: pd.DataFrame) -> None:
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / f"{name}.png", dpi=200, bbox_inches="tight")
    plt.close(fig)
    df.to_csv(out / f"{name}.csv", index=False)


# ---------------------------------------------------------------- 1. P8 context-size curve
def fig_p8_context_curve(out: Path) -> None:
    d = pd.read_csv(need(TABLES / "p8_context_curve.csv"))
    d = d[(d.scope == "A") & (d.group == "all") & d.variant.isin(
        ["k3", "k4", "k5", "k6", "k8", "tok1000", "tok1500", "tok2500"])].copy()
    d["series"] = d.variant.map(lambda v: "top-k chunks" if v.startswith("k") else "token budget")
    fig, ax = plt.subplots(figsize=(W, 3.2))
    for s, col, mk in (("top-k chunks", BLUE, "o"), ("token budget", VERMILION, "s")):
        g = d[d.series == s].sort_values("tok_mean")
        ax.errorbar(g.tok_mean, g.allrec_mean, yerr=[g.allrec_mean - g.allrec_lo, g.allrec_hi - g.allrec_mean],
                    color=col, marker=mk, capsize=2, lw=1.2, label=s)
        for _, r in g.iterrows():
            off = (-7, 7) if s == "token budget" else (7, -9)
            ax.annotate(r.variant, (r.tok_mean, r.allrec_mean), textcoords="offset points",
                        xytext=off, ha="right" if s == "token budget" else "left", fontsize=6.5, color=col)
    ax.set_xlabel("Mean context size (estimated tokens)")
    ax.set_ylabel("All-evidence recall")
    ax.set_title("Context size vs all-evidence recall (n=67)")
    ax.set_ylim(0.4, 1.0)
    ax.legend(loc="lower right", frameon=False)
    ax.grid(alpha=0.25)
    cols = ["series", "variant", "n", "tok_mean", "tok_p95", "allrec_mean", "allrec_lo", "allrec_hi", "rec_mean"]
    save(fig, out, "fig1_p8_context_curve", d[cols])


# ---------------------------------------------------------------- 2. P8 choices
def fig_p8_choices(out: Path) -> None:
    panels = [  # (title, file, metric prefix, label for axis)
        ("Chunking", "p8_chunking.csv", "all5", "top-5"),
        ("Embedding", "p8_embedding.csv", "all5", "top-5"),
        ("Reranker", "p8_reranker.csv", "all5", "top-5"),
        ("Retrieval strategy", "p8_strategy.csv", "allrec", "budget 1500"),
    ]
    fig, axes = plt.subplots(2, 2, figsize=(W, 4.6))
    frames = []
    for ax, (title, fn, m, note) in zip(axes.flat, panels):
        d = pd.read_csv(need(TABLES / fn))
        d = d[(d.scope == "A") & (d.group == "all") & ~d.variant.str.contains("-minus-")].reset_index(drop=True)
        y = range(len(d))[::-1]
        mean, lo, hi = d[f"{m}_mean"], d[f"{m}_lo"], d[f"{m}_hi"]
        ax.barh(list(y), mean, xerr=[mean - lo, hi - mean], color=BLUE, ecolor="black", capsize=2, height=0.6)
        ax.set_yticks(list(y))
        ax.set_yticklabels([v.replace("-embedding", "") for v in d.variant])
        ax.set_xlim(0, 1)
        ax.set_title(f"{title} ({note})")
        ax.set_xlabel("All-evidence recall")
        ax.grid(axis="x", alpha=0.25)
        f = d[["variant", "n", f"{m}_mean", f"{m}_lo", f"{m}_hi"]].copy()
        f.columns = ["variant", "n", "allevid_mean", "allevid_lo", "allevid_hi"]
        f.insert(0, "panel", title)
        f["metric"] = note
        frames.append(f)
    fig.tight_layout()
    save(fig, out, "fig2_p8_choices", pd.concat(frames, ignore_index=True))


# ---------------------------------------------------------------- 3. P9 graph vs no graph
def _p9_pairs() -> list[dict]:
    rows = []

    def paired(run, pred):
        for x in read_jsonl(RUNS / run / "results.jsonl"):
            if x.get("record") == "paired" and pred(x):
                yield x

    def cnt(v):
        return len(v) if isinstance(v, list) else int(v)

    for b in (2500, 1500):
        for x in paired("2026-10-09_p9", lambda x, b=b: x["scope"] == "A" and x["budget"] == b
                        and x["group"] == "all" and x["pair"] == "A1-minus-A0skip"):
            rows.append(dict(budget=b, dataset="dev (run 1)", arm="graph A1", n=x["n"], wins=cnt(x["wins"]),
                             losses=cnt(x["losses"]), source="runs/2026-10-09_p9"))
        for run, label_map in (("2026-10-09_p9_repeat", {"dev": "dev", "control": "control v1"}),
                               ("2026-10-09_p9_repeat2", {"control": "control2"})):
            for x in paired(run, lambda x, b=b: x["scope"] == "A" and x["budget"] == b and x["group"] == "all"
                            and x["pair"] == "A1p-minus-A0skip"):
                if x["dataset"] in label_map:
                    rows.append(dict(budget=b, dataset=label_map[x["dataset"]], arm="graph A1p", n=x["n"],
                                     wins=cnt(x["wins"]), losses=cnt(x["losses"]), source=f"runs/{run}"))
        for x in paired("2026-10-09_p9_explore", lambda x, b=b: x.get("budget") == b and "arm_x" in x
                        and x["group"].startswith("dataset=") and x["arm_x"] == "E2" and x["arm_y"] == "A0skip"):
            ds = {"dev": "dev", "control": "control v1", "control2": "control2"}[x["group"].split("=")[1]]
            rows.append(dict(budget=b, dataset=ds, arm="explore E2", n=x["n"], wins=cnt(x["wins"]),
                             losses=cnt(x["losses"]), source="runs/2026-10-09_p9_explore"))
    return rows


def fig_p9_graph(out: Path) -> None:
    df = pd.DataFrame(_p9_pairs())
    if df.empty:
        raise Missing("no p9 paired records")
    order = [("dev (run 1)", "graph A1"), ("dev", "graph A1p"), ("dev", "explore E2"), ("control v1", "graph A1p"),
             ("control v1", "explore E2"), ("control2", "graph A1p"), ("control2", "explore E2")]
    fig, axes = plt.subplots(2, 1, figsize=(W, 4.6), sharey=True)
    for ax, b in zip(axes, (2500, 1500)):
        g = df[df.budget == b].set_index(["dataset", "arm"])
        sel = [(k, g.loc[k]) for k in order if k in g.index]
        xs = range(len(sel))
        ax.bar(xs, [r.wins for _, r in sel], color=BLUE, label="graph better (wins)")
        ax.bar(xs, [-r.losses for _, r in sel], color=VERMILION, label="graph worse (losses)")
        ax.axhline(0, color="black", lw=0.6)
        ax.set_xticks(list(xs))
        ax.set_xticklabels([f"{k[0]}\n{k[1].split()[-1]}\nn={int(r.n)}" for k, r in sel], fontsize=6.5)
        for x_, (_, r) in zip(xs, sel):
            ax.text(x_, r.wins + 0.08, str(int(r.wins)), ha="center", fontsize=7)
            ax.text(x_, -r.losses - 0.1, str(int(r.losses)), ha="center", va="top", fontsize=7)
        ax.set_ylim(-2.6, 2.6)
        ax.set_title(f"Budget {b} tokens")
        ax.set_yticks(range(-2, 3))
        ax.grid(axis="y", alpha=0.25)
    for ax in axes:
        ax.set_ylabel("Questions vs no-graph")
    axes[0].legend(frameon=False, loc="upper right", fontsize=6)
    fig.tight_layout()
    save(fig, out, "fig3_p9_graph_vs_nograph", df[["budget", "dataset", "arm", "n", "wins", "losses", "source"]])


# ---------------------------------------------------------------- 4. P10 common judge
P10_RUNS = (("Gemini 3.5 Flash-Lite", "2026-10-09_p10_gemini"), ("gpt-oss-120b", "2026-10-09_p10_gptoss120b"))
VERDICTS = ("correct", "partial", "incorrect")


def _p10_common() -> tuple[dict[str, list[dict]], list[str]]:
    recs = {}
    for label, run in P10_RUNS:
        recs[label] = {x["question_id"]: x for x in read_jsonl(RUNS / run / "results_common.jsonl")
                       if (x.get("judge") or {}).get("verdict")}
    ids = sorted(set.intersection(*(set(v) for v in recs.values())))
    return {k: [v[i] for i in ids] for k, v in recs.items()}, ids


def fig_p10_common(out: Path) -> None:
    recs, ids = _p10_common()
    labels = [l for l, _ in P10_RUNS]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(W, 3.0), gridspec_kw={"width_ratios": [1, 1.5]})
    rows, bottoms = [], [0.0, 0.0]
    cols = {"correct": BLUE, "partial": ORANGE, "incorrect": VERMILION}
    for v in VERDICTS:
        sh = [sum(1 for x in recs[l] if x["judge"]["verdict"] == v) / len(ids) for l in labels]
        a1.bar(range(2), sh, bottom=bottoms, color=cols[v], label=v, width=0.6)
        for i, s in enumerate(sh):
            if s >= 0.05:
                a1.text(i, bottoms[i] + s / 2, f"{100 * s:.0f}%", ha="center", va="center", fontsize=7,
                        color="white" if v != "partial" else "black")
            rows.append(dict(panel="verdict share", generator=labels[i], group="all", verdict=v, n=len(ids),
                             share=s, ci_lo="", ci_hi=""))
        bottoms = [b + s for b, s in zip(bottoms, sh)]
    a1.set_xticks(range(2))
    a1.set_xticklabels([l.replace(" ", "\n", 1) for l in labels])
    a1.set_ylabel("Share of answers")
    a1.set_title(f"Common judge (n={len(ids)})")
    a1.legend(frameon=False, fontsize=6, loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=3)
    # by qtype: share correct with bootstrap CI
    qtypes = sorted({x["qtype"] for x in recs[labels[0]]})
    h, ys = 0.38, range(len(qtypes))[::-1]
    for j, (l, col) in enumerate(zip(labels, (BLUE, ORANGE))):
        for y, q in zip(ys, qtypes):
            vals = [1.0 if x["judge"]["verdict"] == "correct" else 0.0 for x in recs[l] if x["qtype"] == q]
            m, lo, hi = bootstrap_ci(vals)
            a2.barh(y + (0.2 if j == 0 else -0.2), m, height=h, color=col, label=l if y == list(ys)[0] else None)
            a2.errorbar(m, y + (0.2 if j == 0 else -0.2), xerr=[[m - lo], [hi - m]], color="black", capsize=1.5, lw=0.8)
            rows.append(dict(panel="correct by qtype", generator=l, group=q, verdict="correct", n=len(vals),
                             share=m, ci_lo=lo, ci_hi=hi))
    nby = {q: sum(1 for x in recs[labels[0]] if x["qtype"] == q) for q in qtypes}
    a2.set_yticks(list(ys))
    a2.set_yticklabels([f"{q} (n={nby[q]})".replace("rule_exception", "rule_exc.") for q in qtypes])
    a2.set_xlim(0, 1.05)
    a2.set_xlabel("Share correct (95% CI)")
    a2.set_title("By question type")
    a2.legend(frameon=False, fontsize=6, loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=2)
    a2.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    save(fig, out, "fig4_p10_common_judge", pd.DataFrame(rows))


# ---------------------------------------------------------------- 5. P11
def fig_p11(out: Path) -> None:
    d = pd.read_csv(need(TABLES / "p11_ukrainian.csv"))
    d = d[d.kind == "variant"]
    metrics = [("recall5", "Recall@5"), ("allrec_ctx", "All-evidence"), ("mrr", "MRR")]
    variants = ["EN", "UA-direct", "UA-translated"]
    fig, ax = plt.subplots(figsize=(W, 3.0))
    w = 0.26
    for j, (v, col) in enumerate(zip(variants, (BLUE, ORANGE, GREEN))):
        g = d[d.name == v].set_index("metric").loc[[m for m, _ in metrics]]
        xs = [i + (j - 1) * w for i in range(3)]
        ax.bar(xs, g.mean_or_diff, w, color=col, label=v,
               yerr=[g.mean_or_diff - g.ci_lo, g.ci_hi - g.mean_or_diff], capsize=2, ecolor="black")
    ax.set_xticks(range(3))
    ax.set_xticklabels([l for _, l in metrics])
    ax.set_ylabel("Score")
    ax.set_ylim(0, 1.1)
    ax.set_title("Ukrainian questions vs English twins (n=10)")
    ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.1))
    ax.grid(axis="y", alpha=0.25)
    save(fig, out, "fig5_p11_ukrainian", d[["name", "n", "metric", "mean_or_diff", "ci_lo", "ci_hi"]])


# ---------------------------------------------------------------- 6. P4 throughput
def fig_p4_throughput(out: Path) -> None:
    d = pd.read_csv(need(TABLES / "p4_throughput.csv"))
    d = d[d.section == "throughput"].copy()
    d["n_frag"] = d.name.str.extract(r"^(\d+)x")[0].astype(int)
    d["answers_per_day"] = d.per_day_or_days
    d["model"] = d.model_or_effort
    models = list(dict.fromkeys(d.model))
    cols = [BLUE, SKY, ORANGE, VERMILION]
    fig, ax = plt.subplots(figsize=(W, 3.0))
    w = 0.2
    for j, (m, col) in enumerate(zip(models, cols)):
        g = d[d.model == m].sort_values("n_frag")
        ax.bar([i + (j - 1.5) * w for i in range(len(g))], g.answers_per_day, w, color=col, label=m)
    ax.set_xticks(range(3))
    ax.set_xticklabels([f"{n} fragments" for n in sorted(d.n_frag.unique())])
    ax.set_yscale("log")
    ax.set_ylim(10, 2500)
    ax.set_yticks([10, 20, 50, 100, 200, 500, 1000])
    ax.get_yaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    ax.minorticks_off()
    ax.set_ylabel("Answers per day (log scale)")
    ax.set_title("Daily free-tier capacity, 200-token fragments")
    ax.legend(frameon=False, fontsize=6, ncol=2, loc="upper right")
    ax.grid(axis="y", alpha=0.25)
    save(fig, out, "fig6_p4_throughput", d[["n_frag", "model", "requests", "tokens_used", "answers_per_day"]])


FIGS = {"fig1": fig_p8_context_curve, "fig2": fig_p8_choices, "fig3": fig_p9_graph, "fig4": fig_p10_common,
        "fig5": fig_p11, "fig6": fig_p4_throughput}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "reports" / "figures"))
    ap.add_argument("--only", default="")
    a = ap.parse_args(argv)
    out = Path(a.out)
    only = [x for x in a.only.split(",") if x] or list(FIGS)
    skipped = []
    for k in only:
        try:
            FIGS[k](out)
            print("ok", k)
        except Missing as e:
            skipped.append((k, str(e)))
            print("SKIPPED", k, e)
    return 1 if skipped else 0


if __name__ == "__main__":
    sys.exit(main())
