"""S2.6 logic: criterion, stratified sample, summaries, and a mock run of part 2 (fake transports, no LLM)."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "app" / "backend"))
import system_regression as sr  # noqa: E402

from ragrules.llm.router import Router, TransportResult  # noqa: E402
from ragrules.schemas import Evidence, Question  # noqa: E402


def test_criterion_tolerance():
    assert sr.criterion(0.8657, 0.851)["ok"]          # 58/67, diff 0.0147
    assert not sr.criterion(0.8806, 0.851)["ok"]      # 59/67, diff 0.0296
    assert sr.criterion(0.871, 0.851)["ok"]           # exactly 0.02 passes


def test_allocate_and_sample_deterministic():
    al = sr.allocate({"fact": 22, "expansion": 13, "cross_ref": 12, "rule_exception": 10, "ukrainian": 10,
                      "unanswerable": 9}, 20)
    assert sum(al.values()) == 20 and al["fact"] == 6 and al["unanswerable"] == 2
    qs = [NS(id=f"q{i}", qtype="a" if i % 3 else "b") for i in range(30)]
    s1, s2 = sr.pick_sample(qs, 9, 1), sr.pick_sample(qs, 9, 1)
    assert [q.id for q in s1] == [q.id for q in s2] and len(s1) == 9
    assert sum(q.qtype == "b" for q in s1) == 3


def chunk(i, text, doc="d", pages=(1,)):
    return NS(id=i, document_id=doc, pages=list(pages), text=text, tokens=10, section_path="S > T")


def question(qid="q1", qtype="fact", quote="the quick brown fox jumps over", unans=False):
    ev = [] if unans else [Evidence(document_id="d", page=1, quote=quote)]
    return Question(id=qid, game="G", language="en", text="What does the fox do?", qtype=qtype,
                    reference_answer="jumps", author="human", evidence=ev, scope=["d"])


def test_retrieval_row_and_summary():
    q = question()
    good, bad = chunk("d:s:0", "the quick brown fox jumps over the dog"), chunk("d:s:1", "nothing here")
    res = NS(chunks=[bad, good], candidates=[bad, good], lang="en")
    r = sr.retrieval_row("hybrid", q, res)
    assert r["allrec"] == 1.0 and r["r5"] == 1.0 and r["evidence_ranks_ctx"] == [2] and r["mrr"] == 0.5
    pilot = {"q1": {"allrec": 1.0, "rec": 1.0, "retrieved_chunk_ids": ["d:s:1", "d:s:0"]}}
    ref = {"per_question": {"q1": {"r5": 1.0}}}
    d = {**r, "mode": "dense"}
    s = sr.summarize_retrieval([r, d], pilot, ref)
    assert s["criteria"]["allrec"]["ok"] and s["criteria"]["r5"]["ok"] and s["same_context_as_pilot"] == (1, 1)
    assert s["dense_vs_hybrid"]["allrec"][0] == 0.0


def test_compare_answers():
    sysf = {f"q{i}": float(i < 16) for i in range(20)}                 # 80%
    pil_all = {f"p{i}": float(i < 64) for i in range(76)}              # 84%
    pil_all.update({f"q{i}": 1.0 for i in range(20)})
    pil_same = {k: pil_all[k] for k in sysf}
    c = sr.compare_answers(sysf, pil_same, pil_all)
    assert c["n_pairs"] == 20 and abs(c["paired"][0] - (0.8 - 1.0)) < 1e-9
    assert c["inside_pilot_ci"] == (c["pilot_all"][1] <= 0.8 <= c["pilot_all"][2])


def fake_transport(provider, model, messages, mct, temperature, effort, rf):
    if "strict grader" in messages[0]["content"]:
        unans = "UNANSWERABLE" in messages[-1]["content"]
        d = {"verdict": "correct", "refusal_correct": True if unans else None, "faithfulness": "yes", "reasons": "mock"}
        return TransportResult(text=json.dumps(d), prompt_tokens=100, completion_tokens=20, finish_reason="stop")
    ans = {"answer": "The fox jumps.", "refusal": False,
           "citations": [{"doc": "d", "page": 1, "quote": "the quick brown fox jumps over"}]}
    return TransportResult(text=json.dumps(ans), prompt_tokens=100, completion_tokens=20, finish_reason="stop")


def test_part2_mock(tmp_path):
    kw = dict(cache_dir=tmp_path / "c", ledger_path=tmp_path / "c/l.jsonl", transport=fake_transport,
              sleep=lambda s: None, mode="experiment")
    gen = Router(limits_path=sr.SYSTEM_LIMITS, **kw)
    judge = Router(**kw)
    qs = [question("q1"), question("q2")]
    ch = chunk("d:s:0", "the quick brown fox jumps over the dog")
    calls = []

    def retrieve(q):
        calls.append(q.id)
        return NS(chunks=[ch], lang="en")

    assert sr.run_generation(qs, retrieve, gen, tmp_path) is None
    assert sr.run_generation(qs, retrieve, gen, tmp_path) is None      # resume: nothing is redone
    assert calls == ["q1", "q2"]
    assert sr.run_judging(qs, judge, tmp_path) is None
    rows = sr.answer_rows(qs, tmp_path)
    assert len(rows) == 2 and all(r["judge"]["verdict"] == "correct" and not r["fallback_used"] for r in rows)
    assert rows[0]["citations_verified"] == 1
    led = [json.loads(x) for x in (tmp_path / "c/l.jsonl").read_text().splitlines()]
    assert {r["mode"] for r in led} == {"experiment"}
    text = sr.render_report(tmp_path, {}, qs, True)
    assert "Part 2" in text and "correct" in text
