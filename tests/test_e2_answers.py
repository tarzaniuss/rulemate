import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_e2_answers as m  # noqa: E402
import run_p10 as p10  # noqa: E402

from ragrules.llm.router import Router  # noqa: E402
from ragrules.schemas import Evidence, Question  # noqa: E402


def Q(i, lang="en", paired=None, qtype="fact", ev=True):
    return Question(id=i, game="g", text=f"Question {i}?", language=lang, qtype=qtype, scope=["d"],
                    evidence=[Evidence(document_id="d", page=1, quote="some quote here")] if ev else [],
                    reference_answer="ref", author="human", paired_with=paired)


def test_select_pairs():
    qs = [Q("a"), Q("b"), Q("c", qtype="unanswerable", ev=False), Q("a_uk", "uk", "a"), Q("b_uk", "uk", "b", ev=False),
          Q("c_uk", "uk", "c", qtype="unanswerable", ev=False), Q("z_uk", "uk", "zzz")]
    assert [(u.id, e.id) for u, e in m.select_pairs(qs)] == [("a_uk", "a")]


def _rows(vs):
    return [{"question_id": k, "judge": {"verdict": v}} for k, v in vs.items()]


def test_paired_summary_numbers():
    pairs = [(Q(f"u{i}", "uk", f"e{i}"), Q(f"e{i}")) for i in range(4)]
    rows = _rows({"u0": "correct", "e0": "correct", "u1": "incorrect", "e1": "correct",
                  "u2": "partial", "e2": "incorrect", "u3": "correct", "e3": None})
    s = m.paired_summary(rows, pairs, 200, 0)
    assert s["n_pairs"] == 3                      # pair 3 has no EN verdict
    assert (s["both_correct"], s["ua_only"], s["en_only"], s["both_not"]) == (1, 0, 1, 1)
    assert abs(s["ua_correct"][0] - 1 / 3) < 1e-9 and abs(s["en_correct"][0] - 2 / 3) < 1e-9
    assert abs(s["diff_correct"][0] + 1 / 3) < 1e-9
    assert abs(s["diff_score"][0] - (1.5 / 3 - 2 / 3)) < 1e-9


def test_resume_and_run_with_mock_transport(tmp_path):
    pairs = [(Q(f"u{i}", "uk", f"e{i}"), Q(f"e{i}")) for i in range(3)]
    qs = [q for u, e in pairs for q in (u, e)]
    p10.synthetic_contexts(qs, tmp_path / "c.jsonl")
    from ragrules.generate import load_contexts
    ctxs = load_contexts(tmp_path / "c.jsonl")
    calls = []

    def tr(provider, model, messages, mct, temperature, effort, rf):
        calls.append((provider, model))
        return p10.fake_transport(provider, model, messages, mct, temperature, effort, rf)

    def mk():
        return Router(cache_dir=tmp_path / "cache", ledger_path=tmp_path / "cache/l.jsonl", transport=tr,
                      sleep=lambda s: None, mode="experiment")

    assert m.run_answers(mk(), qs, ctxs, tmp_path, limit=2) is None      # interrupted: 2 gen, 2 judge
    assert sum(1 for c in calls if c[1] == m.GEN) == 2
    assert m.run_answers(mk(), qs, ctxs, tmp_path) is None               # resume: only the rest
    assert sum(1 for c in calls if c[1] == m.GEN) == 6 and len(calls) == 12
    assert all(c[0] == "cerebras" for c in calls if c[1] != m.GEN)
    rows = p10.build_results(qs, tmp_path, "t", "h")
    s = m.write_summary(rows, pairs, tmp_path, "t", None, 100, 0)
    assert s["n_pairs"] == 3 and s["diff_correct"][0] == 0.0
    assert (tmp_path / "summary.md").exists()


def test_estimate_under_cap():
    ctx = {"a": [{"chunk_id": "c", "document_id": "d", "page": 1, "section_path": ["S"], "text": "word " * 1800}]}
    e = m.estimate([Q("a")], ctx)
    assert e["gen_max_request"] <= 6000 and e["cerebras_usd"] > 0
