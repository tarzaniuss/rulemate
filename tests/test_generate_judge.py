import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import p10_compare  # noqa: E402
import run_p10  # noqa: E402
from ragrules.eval import judge as J  # noqa: E402
from ragrules.generate import (REFUSAL_MARKER, build_answer_prompt, generate_answer, is_refusal,  # noqa: E402
                               load_contexts, validate_contexts)
from ragrules.llm.router import (DailyLimitExceeded, Router, TransportResult, estimate_tokens)  # noqa: E402
from ragrules.schemas import Question  # noqa: E402


def mkq(i="q1", qtype="fact", lang="en"):
    return Question(id=i, game="g", text=f"Can I do X {i}?", language=lang, qtype=qtype, evidence=[],
                    reference_answer="No.", author="human")


def ctx(n, words=300):
    return [{"chunk_id": f"c{i}", "document_id": "doc", "page": i + 1, "section_path": ["A", "B"],
             "text": " ".join(f"word{j}" for j in range(words))} for i in range(n)]


# ---- judge parsing
def test_parse_fenced_json():
    d = J.parse_judge_json('```json\n{"verdict": "correct", "faithfulness": "yes"}\n```')
    assert d["verdict"] == "correct"
    assert J.parse_judge_json('noise {"a": 1} tail') == {"a": 1}
    with pytest.raises(ValueError):
        J.parse_judge_json("no json here")


def test_validate_schema():
    ok = J.validate_judge({"verdict": "Partial", "faithfulness": "yes", "refusal_correct": True, "reasons": "r"},
                          unanswerable=False)
    assert ok["verdict"] == "partial" and ok["refusal_correct"] is None
    with pytest.raises(ValueError):
        J.validate_judge({"verdict": "great", "faithfulness": "yes"}, False)
    with pytest.raises(ValueError):
        J.validate_judge({"verdict": "correct", "faithfulness": "maybe"}, False)


def test_unanswerable_refusal_drives_verdict():
    r = J.validate_judge({"verdict": "correct", "faithfulness": "yes", "refusal_correct": False}, True)
    assert r["verdict"] == "incorrect" and r["refusal_correct"] is False
    r = J.validate_judge({"verdict": "incorrect", "faithfulness": "yes", "refusal_correct": True}, True)
    assert r["verdict"] == "correct"
    with pytest.raises(ValueError):
        J.validate_judge({"verdict": "correct", "faithfulness": "yes", "refusal_correct": None}, True)


# ---- fake router helper
def make_router(tmp_path, replies, on_call=None):
    calls = []

    def tr(provider, model, messages, mct, temp, eff, rf):
        calls.append((model, messages))
        if on_call:
            on_call(len(calls))
        text = replies[min(len(calls) - 1, len(replies) - 1)]
        return TransportResult(text=text, prompt_tokens=50, completion_tokens=10, finish_reason="stop")

    r = Router(cache_dir=tmp_path / "cache", ledger_path=tmp_path / "cache/l.jsonl", transport=tr,
               sleep=lambda s: None, mode="experiment")
    return r, calls


GOOD = json.dumps({"verdict": "correct", "refusal_correct": None, "faithfulness": "yes", "reasons": "ok"})


def test_judge_retry_once_then_ok(tmp_path):
    r, calls = make_router(tmp_path, ["not json", "```json\n" + GOOD + "\n```"])
    msgs = J.build_judge_prompt("q", "ref", "cand", ["quote"])
    out = J.judge_answer(r, "gemini-3.1-flash-lite", msgs, False)
    assert out["verdict"] == "correct" and out["attempts"] == 2 and len(calls) == 2  # retry bypassed the cache


def test_judge_gives_up_with_reason(tmp_path):
    r, calls = make_router(tmp_path, ["bad", "still bad"])
    out = J.judge_answer(r, "gemini-3.1-flash-lite", J.build_judge_prompt("q", "ref", "cand", []), False)
    assert out["verdict"] is None and out["parse_error"] and len(calls) == 2


def test_judge_prompt_hides_model_and_fits():
    big = "x " * 20000
    m = J.build_judge_prompt("q", "ref", "cand", ["quote"], contexts_text=big)
    assert estimate_tokens(m) + J.JUDGE_MAX_COMPLETION <= 6000
    blob = json.dumps(m).lower()
    assert "gpt" not in blob and "gemini" not in blob
    assert "UNANSWERABLE" in J.build_judge_prompt("q", "ref", "c", [], unanswerable=True)[1]["content"]


def test_cerebras_vs_groq_names():
    assert J.full_model_name("gpt-oss-120b") == "openai/gpt-oss-120b"            # legacy generator meaning: Groq
    assert J.full_model_name("gpt-oss-120b", "cerebras") == "gpt-oss-120b"
    assert J.resolve_judge_name("gpt-oss-120b") == "gpt-oss-120b"                # judge meaning: Cerebras
    assert J.resolve_judge_name("openai/gpt-oss-120b") == "openai/gpt-oss-120b"
    assert J.resolve_judge_name("gpt-oss-20b") == "openai/gpt-oss-20b"
    J.check_families("gemini-3.5-flash-lite", "gpt-oss-120b")
    for g in ("openai/gpt-oss-120b", "gpt-oss-120b"):
        for j in ("gpt-oss-120b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"):
            with pytest.raises(ValueError):
                J.check_families(g, j)


def test_family_check():
    J.check_families("openai/gpt-oss-120b", "gemini-3.1-flash-lite")
    J.check_families("gemini-3.5-flash-lite", "gpt-oss-20b")
    with pytest.raises(ValueError):
        J.check_families("gpt-oss-120b", "openai/gpt-oss-20b")
    with pytest.raises(ValueError):
        J.check_families("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")


# ---- prompt size
@pytest.mark.parametrize("n,words,trunc", [(3, 300, False), (8, 100, False), (8, 600, True), (40, 600, True)])
def test_answer_prompt_within_6k(n, words, trunc):
    p = build_answer_prompt(mkq(), ctx(n, words), "en", 1600)
    assert estimate_tokens(p.messages) + 1600 <= 6000
    assert p.context_truncated == trunc
    assert p.used_chunk_ids[0] == "c0"


def test_prompt_content_rules():
    p = build_answer_prompt(mkq(lang="uk"), ctx(2, 20), "uk", 1600)
    s = p.messages[0]["content"]
    assert "Ukrainian" in s and REFUSAL_MARKER in s and "[doc, p.N]" in s
    u = p.messages[1]["content"]
    assert "[1] doc: doc | page: 1 | section: A > B" in u and u.rstrip().endswith("Question: Can I do X q1?")


def test_generate_marks_truncated(tmp_path):
    def tr(*a):
        return TransportResult(text="partial", completion_tokens=1600, finish_reason="length")
    r = Router(cache_dir=tmp_path / "c", ledger_path=tmp_path / "c/l.jsonl", transport=tr, mode="experiment")
    g = generate_answer(r, "openai/gpt-oss-120b", build_answer_prompt(mkq(), ctx(2, 20), "en"), "medium")
    assert g.truncated and g.finish_reason == "length" and not g.refusal
    assert is_refusal(REFUSAL_MARKER + " nope")


def test_contexts_validator():
    good = {"q1": ctx(2, 5)}
    assert validate_contexts(good, ["q1"]) == []
    assert validate_contexts(good, ["q1", "q2"]) == ["q2: no contexts line"]
    bad = {"q1": [{"chunk_id": "c", "document_id": "d", "page": 0, "section_path": [], "text": "t"}]}
    assert any("page" in e for e in validate_contexts(bad, ["q1"]))
    assert any("missing keys" in e for e in validate_contexts({"q1": [{"chunk_id": "c"}]}, ["q1"]))


# ---- run pipeline: resume, daily limit
def pipeline_setup(tmp_path, n=5):
    qs = [mkq(f"q{i}", "unanswerable" if i == 0 else "fact") for i in range(n)]
    ctxs = {q.id: ctx(2, 20) for q in qs}
    out = tmp_path / "run"
    out.mkdir()
    return qs, ctxs, out


def test_resume_skips_done(tmp_path):
    qs, ctxs, out = pipeline_setup(tmp_path)
    r, calls = make_router(tmp_path, ["ans [doc, p.1]"])
    assert run_p10.run_generation(r, qs, ctxs, out, "openai/gpt-oss-120b", "medium", 1600, limit=2) is None
    assert len(calls) == 2
    assert run_p10.run_generation(r, qs, ctxs, out, "openai/gpt-oss-120b", "medium", 1600) is None
    assert len(calls) == 5                                   # only the 3 missing ones were requested
    assert len(run_p10.read_jsonl(out / "answers_full.jsonl")) == 5
    r2, calls2 = make_router(tmp_path / "x", [GOOD.replace("null", "true")])
    assert run_p10.run_judging(r2, qs, ctxs, out, "gemini-3.1-flash-lite", None, 900) is None
    assert len(calls2) == 5
    assert run_p10.run_judging(r2, qs, ctxs, out, "gemini-3.1-flash-lite", None, 900) is None
    assert len(calls2) == 5                                  # nothing redone


def test_daily_limit_stops_cleanly_and_progress_kept(tmp_path):
    qs, ctxs, out = pipeline_setup(tmp_path)
    n = {"c": 0}

    def tr(provider, model, messages, mct, temp, eff, rf):
        n["c"] += 1
        if n["c"] > 2:
            raise AssertionError("must not be called after the limit")
        return TransportResult(text="a", prompt_tokens=10, completion_tokens=5, finish_reason="stop")
    r = Router(cache_dir=tmp_path / "c", ledger_path=tmp_path / "c/l.jsonl", transport=tr, mode="experiment")
    orig = r._daily_exhausted
    r._daily_exhausted = lambda model, need: n["c"] >= 2 or orig(model, need)   # limit hit after 2 requests
    why = run_p10.run_generation(r, qs, ctxs, out, "openai/gpt-oss-120b", "medium", 1600)
    assert why and "daily limit" in why
    assert len(run_p10.read_jsonl(out / "answers_full.jsonl")) == 2
    assert issubclass(DailyLimitExceeded, Exception)
    rows = run_p10.build_results(qs, out, "run", "h")
    assert len(rows) == 2 and rows[0]["judge"] is None


def test_results_short_answer_and_summary(tmp_path):
    qs, ctxs, out = pipeline_setup(tmp_path, 3)
    r, _ = make_router(tmp_path, ["z" * 2000])
    run_p10.run_generation(r, qs, ctxs, out, "openai/gpt-oss-120b", "medium", 1600)
    rj, _ = make_router(tmp_path / "j", [GOOD])
    run_p10.run_judging(rj, qs, ctxs, out, "gemini-3.1-flash-lite", None, 900)
    rows = run_p10.build_results(qs, out, "run", "h")
    assert all(len(x["answer"]) <= 604 for x in rows)
    assert len(run_p10.read_jsonl(out / "answers_full.jsonl")[0]["answer"]) == 2000
    g = {x["group"]: x for x in J.summarize_p10(rows)}
    assert g["all"]["n"] == 3
    assert g["qtype:fact"]["correct"] == 1.0


def test_summary_numbers():
    def row(qt, v, lat=1.0, fr="stop"):
        return {"qtype": qt, "language": "en", "judge": {"verdict": v, "faithfulness": "yes",
                "refusal_correct": (v == "correct") if qt == "unanswerable" else None},
                "tokens": {"prompt": 100, "completion": 50}, "latency_s": lat, "finish_reason": fr,
                "context_tokens": 80}
    rows = [row("fact", "correct"), row("fact", "incorrect"), row("rule_exception", "partial", fr="length"),
            row("unanswerable", "correct"), row("unanswerable", "incorrect")]
    g = {x["group"]: x for x in J.summarize_p10(rows)}
    assert g["all"]["correct"] == pytest.approx(0.4)
    assert g["simple(fact)"]["correct"] == pytest.approx(0.5)
    assert g["qtype:unanswerable"]["refusal_correct"] == pytest.approx(0.5)
    assert g["all"]["truncated_share"] == pytest.approx(0.2)
    assert g["all"]["mean_tokens_per_answer"] == 150


# ---- dry run over all 76 real questions + compare
def test_dry_run_76(tmp_path, capsys):
    out_a, out_b = tmp_path / "a", tmp_path / "b"
    for out, gen in ((out_a, "gpt-oss-120b"), (out_b, "gemini-3.5-flash-lite")):
        assert run_p10.main(["--generator", gen, "--out", str(out), "--dry-run"]) == 0
    rows = run_p10.read_jsonl(out_a / "results.jsonl")
    assert len(rows) == 76 and all(r["judge"]["verdict"] == "correct" for r in rows)
    assert (out_a / "summary.md").exists() and (out_a / "_tables/p10_openai_gpt-oss-120b.csv").exists()
    with pytest.raises(ValueError):
        run_p10.main(["--generator", "gpt-oss-120b", "--judge", "gpt-oss-20b", "--out", str(tmp_path / "bad"),
                      "--dry-run"])
    tpl = tmp_path / "t.csv"
    assert p10_compare.main(["--a", str(out_a), "--b", str(out_b), "--out", str(tmp_path / "cmp.md"),
                             "--human-template", str(tpl)]) == 0
    text = tpl.read_text(encoding="utf-8")
    assert text.count("\nH") == 40 and "verdict,human" not in text.split("\n")[0].replace("human_verdict", "")
    header = text.split("\n")[0]
    assert "judge" not in header and "model" not in header
    key = json.loads((tmp_path / "cmp_human_key.json").read_text(encoding="utf-8"))
    assert len(key) == 40


def test_paired_scores():
    ra = [{"question_id": "a", "judge": {"verdict": "correct"}}, {"question_id": "b", "judge": {"verdict": None}}]
    rb = [{"question_id": "a", "judge": {"verdict": "partial"}}, {"question_id": "b", "judge": {"verdict": "correct"}}]
    ids, sa, sb, ta, tb = p10_compare.paired_scores(ra, rb)
    assert ids == ["a"] and sa == [1.0] and sb == [0.0] and tb == [0.5]
