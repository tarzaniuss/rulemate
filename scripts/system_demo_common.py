"""Shared helpers of scripts/system_demo_run.py and scripts/system_demo_compare.py (no LLM, no DB)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
QUESTIONS = ROOT / "annotations" / "questions" / "quality_demo.jsonl"
DIALOGS = ROOT / "annotations" / "followups" / "quality_demo_dialogs.jsonl"


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def resolve_run(arg: str) -> Path:
    """RUN argument: a directory, or a name under runs/ (also accepts the label suffix: 'after_v7')."""
    p = Path(arg)
    for c in (p, RUNS / arg, ROOT / arg):
        if c.is_dir():
            return c
    cands = sorted(d for d in RUNS.glob(f"*_demo_{arg}") if d.is_dir())
    if cands:
        return cands[-1]
    raise SystemExit(f"run not found: {arg}")


def load_run(path: Path) -> dict[str, dict]:
    """id -> normalized record. Accepts demo runs and the old two_stage_ab results (variant 'off' = before)."""
    out: dict[str, dict] = {}
    for r in load_jsonl(path / "results.jsonl"):
        if "variant" in r:               # runs/*_two_stage_ab adapter
            if r["variant"] != "off":
                continue
            r = {**r, "mode": None, "citation_spans": None, "continues": None, "auto_documents": [],
                 "context_chunk_ids": None, "context_numbers": None, "coverage": None, "cached": False,
                 "pdf_has_answer": None, "legacy": True}
        if r.get("error"):
            continue
        out[r["id"]] = r
    return out


def numbers_not_in_sources(answer: str, sources: list[str], extra_numbers: set[str] | None = None) -> list[str]:
    import sys
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app" / "backend")]
    from rulesapp.qa import quote_translation as qt
    have = qt.numbers(" ".join(sources), True) | set(extra_numbers or ())
    return sorted(qt.numbers(qt.strip_numerators(answer), True) - have)
