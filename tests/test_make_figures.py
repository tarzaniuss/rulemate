import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import make_figures  # noqa: E402


def test_all_figures_and_csv_written(tmp_path):
    assert make_figures.main(["--out", str(tmp_path)]) == 0
    pngs = sorted(p.stem for p in tmp_path.glob("*.png"))
    assert len(pngs) == 6 and all((tmp_path / f"{n}.csv").exists() for n in pngs)


def test_p10_common_uses_only_questions_in_both_runs():
    recs, ids = make_figures._p10_common()
    a, b = recs.values()
    assert len(a) == len(b) == len(ids) and [x["question_id"] for x in a] == [x["question_id"] for x in b]


def test_fig4_csv_shares_sum_to_one(tmp_path):
    make_figures.fig_p10_common(tmp_path)
    d = pd.read_csv(tmp_path / "fig4_p10_common_judge.csv")
    s = d[d.panel == "verdict share"].groupby("generator").share.sum()
    assert all(abs(v - 1) < 1e-9 for v in s)
