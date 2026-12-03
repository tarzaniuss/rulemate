"""Re-derive citation sources (source_kind/source_ref) of the finished forum run from SAVED data: no LLM, no network.
Reads forum_state.jsonl + pdf_contexts.jsonl + cache/forum; rewrites state, results.jsonl and the review sheet with the
SAME shuffle (review_seed), migrating ratings already written in the old sheet. Old sheet/key are kept as *.prev.*.

  python scripts/forum_recompute_sources.py [--run runs/2026-10-18_forum_exp]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402

import run_forum_exp as rf  # noqa: E402  (no network is touched on import)
from ragrules.forum import review as rv  # noqa: E402
from ragrules.forum.recompute import fragment_index, recompute_state  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="runs/2026-10-18_forum_exp")
    ap.add_argument("--config", default="experiments/forum.yaml")
    ap.add_argument("--annotations-dir", default="annotations")
    a = ap.parse_args(argv)
    out, ann = ROOT / a.run, ROOT / a.annotations_dir
    cfg = yaml.safe_load((ROOT / a.config).read_text(encoding="utf-8"))
    qpath = ROOT / cfg["questions_file"]
    qs = rf.load_questions(qpath, cfg.get("dev_questions", []))
    questions = {q.id: q for q in qs}
    state_path = out / "forum_state.jsonl"
    records = rf.read_jsonl(state_path)
    pdf_by_q = {r["question_id"]: {c["chunk_id"]: c for c in r["ranked"]} for r in rf.read_jsonl(out / "pdf_contexts.jsonl")}
    idx = fragment_index(ROOT / "cache/forum", cfg["forum"]["bgg_max_articles"], cfg["forum"]["fragment_words"])
    st = recompute_state(records, pdf_by_q, idx, questions, cfg["max_completion_tokens"])

    old_md, old_key = ann / "forum_review.md", ann / "forum_review_key.json"
    for src, dst in ((old_md, ann / "forum_review.prev.md"), (old_key, ann / "forum_review_key.prev.json")):
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)
    prev_md = (ann / "forum_review.prev.md").read_text(encoding="utf-8")
    prev_key = json.loads((ann / "forum_review_key.prev.json").read_text(encoding="utf-8"))

    first = rf.read_jsonl(out / "results.jsonl")[0]
    if not (out / "forum_state.prev.jsonl").exists():
        shutil.copy2(state_path, out / "forum_state.prev.jsonl")
    state_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    with (out / "results.jsonl").open("w", encoding="utf-8") as f:
        for r in records:
            for name in rf.CONFIGS:
                f.write(json.dumps(rf.short_row(r, name, r["configs"][name], first["run_id"], first["config_hash"]),
                                   ensure_ascii=False) + "\n")

    md, key = rv.build_review(records, questions, cfg["review_seed"], rf.pdf_checks(qpath))
    if key != prev_key:
        raise SystemExit("review key differs from the old one: shuffle not preserved, nothing written")
    md, moved = rv.migrate_ratings(prev_md, md)
    old_filled = len(rv.raw_ratings(prev_md))
    old_md.write_text(md, encoding="utf-8")
    old_key.write_text(rv.dump_key(key), encoding="utf-8")
    print(json.dumps({**{k: v for k, v in st.items() if k not in ("no_data", "ctx_mismatch")},
                      "no_data": st["no_data"], "ctx_mismatch": st["ctx_mismatch"],
                      "old_sheet_filled_fields": old_filled, "ratings_migrated": moved}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
