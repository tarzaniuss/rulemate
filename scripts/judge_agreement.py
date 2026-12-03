"""Agreement between the primary judge (judgments.jsonl) and the common judge (judgments_common.jsonl) of P10 runs.

  python scripts/judge_agreement.py runs/2026-10-09_p10_gemini [runs/2026-10-09_p10_gptoss120b ...]

Per run: items judged by both (verdict not null), agreement share, Cohen's kappa (3 classes and binary
correct-vs-not) with 95% bootstrap CI (2000 resamples, seed 0), 3x3 confusion matrix.
Writes runs/<run>/judge_agreement.md and reports/tables/p10_judge_agreement.csv (rows merged per run).
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragrules.eval.agreement import (CLASSES3, agreement, binarize, bootstrap_stat, cohen_kappa,  # noqa: E402
                                     confusion)


def _read(p: Path) -> dict[str, dict]:
    if not p.exists():
        return {}
    return {r["question_id"]: r for r in (json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip())}


def _config_judge(run: Path) -> str | None:
    cfg = run / "config.yaml"
    if cfg.exists():
        for line in cfg.read_text(encoding="utf-8").splitlines():
            if line.startswith("judge:"):
                return line.split(":", 1)[1].strip() or None
    return None


def _model(rec: dict, fallback: str | None = None) -> str:
    m = rec.get("judge_model") or (rec.get("judge") or {}).get("judge_model")
    if m:
        return str(m)
    return f"{fallback} (inferred from config.yaml)" if fallback else "None"


def paired(run: Path):
    prim, com = _read(run / "judgments.jsonl"), _read(run / "judgments_common.jsonl")
    ids = sorted(k for k in prim if k in com and prim[k]["judge"].get("verdict") and com[k]["judge"].get("verdict"))
    a = [prim[k]["judge"]["verdict"] for k in ids]
    b = [com[k]["judge"]["verdict"] for k in ids]
    fb = _config_judge(run)
    pm = sorted({_model(prim[k], fb) for k in ids})
    cm = sorted({_model(com[k]) for k in ids})
    return ids, a, b, pm, cm


def analyse(run: Path) -> dict:
    ids, a, b, pm, cm = paired(run)
    out = {"run": run.name, "n_paired": len(ids), "primary_judge": "/".join(pm), "common_judge": "/".join(cm)}
    ag = bootstrap_stat(a, b, agreement)
    k3 = bootstrap_stat(a, b, cohen_kappa)
    ba, bb = binarize(a), binarize(b)
    agb = bootstrap_stat(ba, bb, agreement)
    kb = bootstrap_stat(ba, bb, cohen_kappa)
    for name, t in (("agreement", ag), ("kappa3", k3), ("agreement_binary", agb), ("kappa_binary", kb)):
        out[name], out[name + "_lo"], out[name + "_hi"] = t
    out["confusion"] = confusion(a, b).tolist()
    out["share_primary"] = {c: (sum(1 for x in a if x == c) / len(a) if a else float("nan")) for c in CLASSES3}
    out["share_common"] = {c: (sum(1 for x in b if x == c) / len(b) if b else float("nan")) for c in CLASSES3}
    return out


def f(x):
    return "n/a" if x != x else f"{x:.3f}"


def write_md(r: dict, run: Path) -> None:
    c = r["confusion"]
    L = [f"# Judge agreement: {r['run']}", "",
         f"Primary judge: `{r['primary_judge']}`; common judge: `{r['common_judge']}`. Items judged by both: {r['n_paired']}. "
         "95% bootstrap CI (2000 resamples, seed 0). Computed by `scripts/judge_agreement.py`.", "",
         "| measure | value | 95% CI |", "|---|---|---|",
         f"| agreement, 3 classes | {f(r['agreement'])} | [{f(r['agreement_lo'])}, {f(r['agreement_hi'])}] |",
         f"| Cohen's kappa, 3 classes | {f(r['kappa3'])} | [{f(r['kappa3_lo'])}, {f(r['kappa3_hi'])}] |",
         f"| agreement, correct vs not | {f(r['agreement_binary'])} | [{f(r['agreement_binary_lo'])}, {f(r['agreement_binary_hi'])}] |",
         f"| Cohen's kappa, correct vs not | {f(r['kappa_binary'])} | [{f(r['kappa_binary_lo'])}, {f(r['kappa_binary_hi'])}] |",
         "", "Confusion matrix (rows = primary judge, columns = common judge):", "",
         "| primary (rows) / common (cols) | " + " | ".join(CLASSES3) + " |", "|---|---|---|---|"]
    for name, row in zip(CLASSES3, c):
        L.append(f"| {name} | " + " | ".join(str(v) for v in row) + " |")
    L += ["", "Verdict shares on these items: primary "
          + ", ".join(f"{k} {100 * v:.0f}%" for k, v in r["share_primary"].items()) + "; common "
          + ", ".join(f"{k} {100 * v:.0f}%" for k, v in r["share_common"].items()) + "."]
    (run / "judge_agreement.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def write_table(path: Path, res: list[dict], keys: list[str]) -> None:
    """Merge rows by run name into an existing CSV: runs not given now are kept, given ones replaced."""
    header = keys + [f"confusion_{a}_{b}" for a in CLASSES3 for b in CLASSES3]
    rows: dict[str, list] = {}
    if path.exists():
        with path.open(encoding="utf-8", newline="") as fh:
            rd = csv.reader(fh)
            old_h = next(rd, None)
            if old_h == header:
                for row in rd:
                    if row:
                        rows[row[0]] = row
    for r in res:
        rows[r["run"]] = [r[k] for k in keys] + [v for row in r["confusion"] for v in row]
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        for name in sorted(rows):
            w.writerow(rows[name])


def main(argv=None) -> int:
    runs = [Path(x) for x in (argv if argv is not None else sys.argv[1:])]
    if not runs:
        print(__doc__)
        return 2
    res = []
    for run in runs:
        r = analyse(run)
        write_md(r, run)
        res.append(r)
        print(run.name, "n", r["n_paired"], "agree", f(r["agreement"]), "kappa3", f(r["kappa3"]),
              "kappa_bin", f(r["kappa_binary"]))
    tdir = ROOT / "reports" / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    keys = ["run", "primary_judge", "common_judge", "n_paired", "agreement", "agreement_lo", "agreement_hi",
            "kappa3", "kappa3_lo", "kappa3_hi", "agreement_binary", "agreement_binary_lo", "agreement_binary_hi",
            "kappa_binary", "kappa_binary_lo", "kappa_binary_hi"]
    write_table(tdir / "p10_judge_agreement.csv", res, keys)
    return 0


if __name__ == "__main__":
    sys.exit(main())
