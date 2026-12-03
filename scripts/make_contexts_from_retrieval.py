"""STUB: builds contexts.jsonl for scripts/run_p10.py from a retrieval run (written by the P8/P9 stage).

Output format, one line per question (all 76 questions, unanswerable ones too):
  {"question_id": "ag_wingspan_01",
   "contexts": [{"chunk_id": str, "document_id": str, "page": int (1-based), "section_path": [str, ...],
                 "text": str}, ...]}
Contexts are ordered best-first and already limited to the experiment's equal context budget
(e.g. 3/5/8 chunks or 1000/1500/2500 tokens); run_p10 only trims further if the 6000-token cap is exceeded.
Retrieval must be filtered by question.scope (docs/DECISIONS.md #12).

Not implemented here: it depends on the retrieval run format chosen in P8/P9. `--check FILE` validates a file.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ragrules.generate import load_contexts, validate_contexts  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", help="validate an existing contexts.jsonl")
    a = ap.parse_args()
    if not a.check:
        raise NotImplementedError("stub: the retrieval-to-contexts conversion is written in P8/P9")
    c = load_contexts(a.check)
    errs = validate_contexts(c, list(c))
    print("OK" if not errs else "\n".join(errs[:30]), f"({len(c)} questions)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
