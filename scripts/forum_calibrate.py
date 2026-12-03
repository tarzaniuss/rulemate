"""Forum experiment, step 0: choose the reranker threshold that triggers the forum (local, no network, no LLM).

Best bge-reranker-v2-m3 score of the E2 pipeline (dense, structural, 2500 tok, scope A) for every pilot question:
answerable ones (with evidence) vs unanswerable ones (no evidence). Rule (written before looking at the numbers):
threshold = 10th percentile of the best scores of answerable questions, rounded DOWN to 0.5
(so about 10% of answerable questions trigger the forum needlessly). Output: runs/<date>_forum_calibration/summary.md.

  python scripts/forum_calibrate.py [--device cuda]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import yaml  # noqa: E402

import run_forum_exp as fx  # noqa: E402

FILES = ["annotations/questions/bgg.jsonl", "annotations/questions/agent.jsonl", "annotations/questions/dev_uk.jsonl"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", default="cuda")
    a = ap.parse_args()
    cfg = yaml.safe_load((ROOT / "experiments/forum.yaml").read_text(encoding="utf-8"))
    out = ROOT / "runs" / f"{date.today().isoformat()}_forum_calibration"
    out.mkdir(parents=True, exist_ok=True)
    qs = []
    for f in FILES:
        qs += fx.load_questions(ROOT / f)
    pdf = fx.pdf_phase(qs, out, cfg, a.device)
    ans = [(q, pdf[q.id]["best_score"]) for q in qs if q.qtype != "unanswerable" and q.evidence]
    una = [(q, pdf[q.id]["best_score"]) for q in qs if q.qtype == "unanswerable"]
    a_s = np.array([s for _, s in ans if s is not None])
    u_s = np.array([s for _, s in una if s is not None])
    p10 = float(np.percentile(a_s, 10))
    thr = math.floor(p10 * 2) / 2
    lines = [f"# Forum trigger threshold calibration (run `{out.name}`)", "",
             "Best bge-reranker-v2-m3 logit of the E2 retrieval per question. Rule: threshold = 10th percentile of "
             "answerable questions, rounded down to 0.5.", "",
             f"- answerable (with evidence): n={len(a_s)}, quantiles 5/10/25/50/75: "
             + ", ".join(f"{np.percentile(a_s, p):.2f}" for p in (5, 10, 25, 50, 75)),
             f"- unanswerable: n={len(u_s)}, scores: " + ", ".join(f"{x:.2f}" for x in sorted(u_s)),
             f"- p10 of answerable = {p10:.2f} -> **threshold {thr}**",
             f"- answerable below threshold: {int((a_s < thr).sum())}/{len(a_s)}; "
             f"unanswerable below threshold: {int((u_s < thr).sum())}/{len(u_s)}"]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "scores.json").write_text(json.dumps({"answerable": a_s.tolist(), "unanswerable": u_s.tolist()}), encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
