"""scripts/system_s1_grouping_check.py with a mocked classifier (no LLM): subset rule, resume, exit code 3."""
import importlib.util
import json
from pathlib import Path

import pytest
import yaml

from ragrules.llm import router as R
from rulesapp.config import REPO_ROOT
from rulesapp.games import classify as cl

SPEC = importlib.util.spec_from_file_location("grp", REPO_ROOT / "scripts" / "system_s1_grouping_check.py")
grp = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(grp)
RULES = yaml.safe_load((REPO_ROOT / "experiments" / "s1_grouping_subset.yaml").read_text(encoding="utf-8"))
TRUTH = grp.load_truth(REPO_ROOT / "experiments" / "doctype_truth.yaml")
pytestmark = pytest.mark.skipif(not (REPO_ROOT / "data" / "pdfs" / "catan-seafarers.pdf").exists(), reason="no pilot PDFs")


def test_subset_is_deterministic_10_with_type_split():
    sub = grp.select_subset(TRUTH, RULES)
    assert sub == grp.select_subset(list(reversed(TRUTH)), RULES) or {t["id"] for t in sub} == {
        t["id"] for t in grp.select_subset(list(reversed(TRUTH)), RULES)}
    kinds = [t["kind"] for t in sub]
    assert len(sub) == 10 and kinds.count("standalone") == 4 and kinds.count("expansion") == 3
    assert kinds.count("appendix") == 2 and kinds.count("standalone_compatible") == 1


@pytest.fixture()
def run(monkeypatch, tmp_path):
    monkeypatch.setattr(grp, "REPORT", tmp_path / "report.md")
    truth = {t["id"]: t for t in TRUTH}
    calls = []

    def fake(doc, pages, router, model, **kw):
        calls.append(doc["id"])
        if len(calls) > state["fail_after"]:
            raise R.DailyLimitExceeded("200k")
        t = truth[doc["id"]]
        st = t["kind"] == "standalone"
        return {"document_id": doc["id"], "kind": t["kind"], "final_kind": t["kind"], "base_game": t.get("base"),
                "evidence": {"page": 1, "quote": "q"}, "evidence_not_found": False,
                "check": {"supports": True}, "base_document_id": None if st else t.get("base"),
                "usage": {"models": [model], "prompt": 1000, "completion": 100, "reasoning": 0, "calls": 2}}
    state = {"fail_after": 4}
    monkeypatch.setattr(cl.dt, "classify_document", fake)
    return state, calls, tmp_path / "out"


def test_quota_stop_exit_3_then_resume(run):
    state, calls, out = run
    assert grp.main(["--out", str(out)]) == 3
    rows = [json.loads(x) for x in (out / "results.jsonl").read_text().splitlines()]
    assert len(rows) == 4
    assert grp.main(["--out", str(out)]) == 1                       # existing results need --resume
    state["fail_after"] = 100
    assert grp.main(["--out", str(out), "--resume"]) == 0
    rows = [json.loads(x) for x in (out / "results.jsonl").read_text().splitlines()]
    assert len(rows) == 10 and len(set(calls)) == 10 and len(calls) == 11   # 4 done, 1 failed try, 6 more
    assert all(r["kind_ok"] and r["base_ok"] for r in rows)
    assert "PASS" in grp.REPORT.read_text(encoding="utf-8") and "Deviation" in grp.REPORT.read_text(encoding="utf-8")


def test_limit(run):
    state, calls, out = run
    state["fail_after"] = 100
    assert grp.main(["--out", str(out), "--limit", "3"]) == 0
    assert len(calls) == 3
