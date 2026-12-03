import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import judge_agreement  # noqa: E402
import run_p10  # noqa: E402
from ragrules.eval import judge as J  # noqa: E402
from ragrules.eval.agreement import agreement, binarize, bootstrap_stat, cohen_kappa, confusion  # noqa: E402
from test_generate_judge import GOOD, make_router, mkq, pipeline_setup  # noqa: E402


def test_kappa_hand_computed():
    # A: c c c i ; B: c c i i  -> po=3/4; pA(c)=3/4,pA(i)=1/4; pB(c)=1/2,pB(i)=1/2; pe=3/8+1/8=1/2; kappa=0.5
    a, b = ["correct"] * 3 + ["incorrect"], ["correct"] * 2 + ["incorrect"] * 2
    assert agreement(a, b) == 0.75
    assert cohen_kappa(a, b) == pytest.approx(0.5)


def test_kappa_three_classes_and_edges():
    # 10 items: A = 5c 3p 2i ; B = c,c,c,c,p,p,p,i,i,c ; matches: first4 c, p at idx5,6? build explicitly
    a = ["correct"] * 5 + ["partial"] * 3 + ["incorrect"] * 2
    b = ["correct"] * 4 + ["partial"] + ["partial", "partial", "correct"] + ["incorrect"] * 2
    # equal at positions 0-3, 4? a=c,b=p no; 5,6 p=p yes; 7 a=p,b=c no; 8,9 yes -> po = 4+2+2 = 8/10
    assert agreement(a, b) == 0.8
    # pA = (.5,.3,.2); pB: c=5 (0-3,7) p=3 (4,5,6) i=2 -> (.5,.3,.2); pe=.25+.09+.04=.38; kappa=(.8-.38)/.62
    assert cohen_kappa(a, b) == pytest.approx(0.42 / 0.62)
    m = confusion(a, b)
    assert m.tolist() == [[4, 1, 0], [1, 2, 0], [0, 0, 2]]
    assert cohen_kappa(["correct"] * 3, ["correct"] * 3) == 1.0
    assert math.isnan(cohen_kappa([], []))
    # chance-level: independent-looking, kappa 0
    assert cohen_kappa(["correct", "correct", "incorrect", "incorrect"],
                       ["correct", "incorrect", "correct", "incorrect"]) == pytest.approx(0.0)
    assert binarize(["correct", "partial", "incorrect"]) == ["correct", "not_correct", "not_correct"]


def test_bootstrap_deterministic_and_brackets():
    a = ["correct"] * 30 + ["incorrect"] * 10
    b = ["correct"] * 28 + ["incorrect"] * 2 + ["incorrect"] * 10
    v1 = bootstrap_stat(a, b, agreement, 500, 0)
    v2 = bootstrap_stat(a, b, agreement, 500, 0)
    assert v1 == v2 and v1[1] <= v1[0] <= v1[2] and v1[0] == pytest.approx(38 / 40)


def test_summary_columns_over_refusal(tmp_path):
    rows = [{"qtype": "fact", "refusal_marker": True, "judge": {"verdict": "incorrect"}, "tokens": {"prompt": 1, "completion": 1},
             "context_truncated": True, "finish_reason": "stop"},
            {"qtype": "fact", "refusal_marker": False, "judge": {"verdict": "correct"}, "tokens": {"prompt": 1, "completion": 1}},
            {"qtype": "unanswerable", "refusal_marker": True, "judge": {"verdict": "correct", "refusal_correct": True},
             "tokens": {"prompt": 1, "completion": 1}}]
    g = J.summarize_group("x", rows)
    assert g["over_refusal"] == 0.5 and g["n_answerable"] == 2 and g["context_truncated_n"] == 1
    # old rows without the fields stay readable
    g2 = J.summarize_group("y", [{"qtype": "fact", "judge": {"verdict": "correct"}, "tokens": {}}])
    assert g2["over_refusal"] == 0.0 and g2["context_truncated_n"] == 0


def test_parse_strips_think():
    d = J.parse_judge_json('<think>maybe {"verdict": "x"} hmm</think>\n\n' + GOOD)
    assert d["verdict"] == "correct"
    assert J.parse_judge_json("reasoning...</think>" + GOOD)["verdict"] == "correct"


def test_family_qwen_is_third():
    for g in ("openai/gpt-oss-120b", "gemini-3.5-flash-lite", "gpt-oss-120b"):
        J.check_families(g, "qwen-3.8-27b")
    assert J.model_family("qwen-3.8-27b") not in ("google", "openai-gpt-oss")


def test_common_judge_separate_file_resumable(tmp_path):
    qs, ctxs, out = pipeline_setup(tmp_path, 4)
    r, _ = make_router(tmp_path, ["answer [doc, p.1]"])
    run_p10.run_generation(r, qs, ctxs, out, "openai/gpt-oss-120b", "medium", 1600)
    rp, _ = make_router(tmp_path / "p", [GOOD.replace("null", "true")])
    run_p10.run_judging(rp, qs, ctxs, out, "gemini-3.1-flash-lite", None, 900)
    before = (out / "judgments.jsonl").read_text(encoding="utf-8")
    rc, calls = make_router(tmp_path / "c", [GOOD.replace("correct", "partial", 1).replace("null", "false")])
    assert run_p10.run_judging(rc, qs, ctxs, out, "qwen-3.8-27b", None, 1500, jfile="judgments_common.jsonl",
                               role="common", limit=2) is None
    assert len(calls) == 2
    assert run_p10.run_judging(rc, qs, ctxs, out, "qwen-3.8-27b", None, 1500, jfile="judgments_common.jsonl",
                               role="common") is None
    assert len(calls) == 4                                   # only the 2 missing
    assert (out / "judgments.jsonl").read_text(encoding="utf-8") == before
    recs = run_p10.read_jsonl(out / "judgments_common.jsonl")
    assert len(recs) == 4 and all(x["judge_role"] == "common" and x["judge_model"] == "qwen-3.8-27b" for x in recs)
    rows = run_p10.build_results(qs, out, "run", "h", "judgments_common.jsonl", write=False)
    assert not (out / "results.jsonl").exists() and rows[0]["judge_model"] == "qwen-3.8-27b"
    # agreement on the run
    res = judge_agreement.analyse(out)
    assert res["n_paired"] == 4 and sum(map(sum, res["confusion"])) == 4
    judge_agreement.write_md(res, out)
    assert "Cohen" in (out / "judge_agreement.md").read_text(encoding="utf-8")
    run_p10.write_summary(rows, out, {"run_id": "run", "generator": "openai/gpt-oss-120b", "judge": "qwen-3.8-27b",
                                      "reasoning_effort": "medium", "max_completion_tokens": 1600}, 4,
                          tmp_path / "tables", common=True)
    s = (out / "summary_common.md").read_text(encoding="utf-8")
    assert "request tokens (prompt+completion)" in s and "over-refusal" in s and not (out / "summary.md").exists()


def test_write_table_merges_rows_and_infers_model(tmp_path):
    keys = ["run", "n_paired"]
    mk = lambda name, n: {"run": name, "n_paired": n, "confusion": [[n, 0, 0], [0, 0, 0], [0, 0, 0]]}
    path = tmp_path / "t.csv"
    judge_agreement.write_table(path, [mk("a", 1), mk("b", 2)], keys)
    judge_agreement.write_table(path, [mk("b", 5)], keys)          # single-run call must not drop "a"
    lines = path.read_text(encoding="utf-8").splitlines()
    assert [x.split(",")[0] for x in lines[1:]] == ["a", "b"] and lines[2].split(",")[1] == "5"
    run = tmp_path / "r"
    run.mkdir()
    (run / "config.yaml").write_text("judge: gemini-3.1-flash-lite\n", encoding="utf-8")
    assert judge_agreement._model({"judge": {}}, judge_agreement._config_judge(run)) == \
        "gemini-3.1-flash-lite (inferred from config.yaml)"
    assert judge_agreement._model({"judge_model": "x"}, "y") == "x"
