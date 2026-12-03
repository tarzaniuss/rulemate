"""Answer critic (qa/critic.py, flag ANSWER_CRITIC): ok -> unchanged, revised -> used, invalid/error -> unchanged, off -> no call."""
import json

from ragrules.llm.router import Router, TransportError, TransportResult
from rulesapp.deps import LIMITS_SYSTEM
from rulesapp.qa import critic as cr
from rulesapp.qa import generation as g
from rulesapp.qa.retrieval import RetrievedChunk

CH = [RetrievedChunk("c1", "base-game", [3], None, "Each player draws three cards at the start of the turn and may play one of them.", 1.0, 50)]
DRAFT = "Each player draws three cards."
CIT = [{"doc": "base-game", "page": 3, "quote": "draws three cards at the start of the turn"}]


def make(tmp_path, critic_reply):
    calls = {"answer": 0, "critic": 0, "critic_msgs": None}

    def tr(provider, model, messages, *a):
        if "strict reviewer" in messages[0]["content"]:
            calls["critic"] += 1
            calls["critic_msgs"] = (model, messages)
            if isinstance(critic_reply, Exception):
                raise critic_reply
            return TransportResult(text=critic_reply, prompt_tokens=50, completion_tokens=30)
        calls["answer"] += 1
        return TransportResult(text=json.dumps({"answer": DRAFT, "refusal": False, "citations": CIT}), prompt_tokens=100, completion_tokens=20)

    r = Router(LIMITS_SYSTEM, tmp_path / "cache", tmp_path / "cache/ledger.jsonl", transport=tr, clock=lambda: 0.0,
               sleep=lambda s: None, mode="system")
    return r, calls


def run(tmp_path, reply, critic=True):
    r, calls = make(tmp_path, reply)
    return g.answer(r, "How many cards?", CH, "en", critic=critic), calls


def test_ok_keeps_draft(tmp_path):
    res, calls = run(tmp_path, '{"ok": true, "issues": [], "revised": null}')
    assert res.answer == DRAFT and calls["critic"] == 1 and res.critic["status"] == "ok" and not res.critic["used_revision"]
    assert res.prompt_version.endswith("+critic2") and res.prompt_tokens == 150 and res.completion_tokens == 50
    model, msgs = calls["critic_msgs"]
    assert model == "gemini-3.1-flash-lite" and "[1] (document base-game, page 3)" in msgs[1]["content"]
    assert "DRAFT ANSWER:\n" + DRAFT in msgs[1]["content"] and "Each player draws three cards at the start" in msgs[1]["content"]


def test_revised_is_used_and_issues_recorded(tmp_path):
    rep = json.dumps({"ok": False, "issues": [{"type": "missing_condition", "detail": "at the start of the turn", "excerpt": 1},
                                              {"type": "bogus", "detail": "x"}],
                      "revised": "At the start of the turn each player draws three cards."})
    res, calls = run(tmp_path, rep)
    assert res.answer == "At the start of the turn each player draws three cards."
    assert res.critic["used_revision"] and res.critic["issues"] == [{"type": "missing_condition", "detail": "at the start of the turn", "excerpt": 1}]
    assert res.critic["draft"] == DRAFT
    assert res.citations and res.citations[0].verified            # citations of the draft are kept and still checked


def test_invalid_and_error_keep_draft(tmp_path):
    for reply, status in (("not json at all", "invalid"), ('{"ok": "maybe"}', "invalid"), (TransportError("boom"), "error"),
                          ('{"ok": false, "issues": [], "revised": ""}', "issues_only")):
        res, _ = run(tmp_path / status, reply)
        assert res.answer == DRAFT and res.critic["status"] == status and not res.critic["used_revision"]


def test_flag_off_no_call(tmp_path, monkeypatch):
    res, calls = run(tmp_path, '{"ok": true}', critic=False)
    assert calls["critic"] == 0 and res.critic is None and "critic" not in res.prompt_version
    from rulesapp.config import get_settings
    assert get_settings().ANSWER_CRITIC is False and get_settings().HRAG_ALL_LANGS is False
    res, calls = run(tmp_path / "d", '{"ok": true}', critic=None)           # None -> Settings (default off)
    assert calls["critic"] == 0
    monkeypatch.setattr(get_settings(), "ANSWER_CRITIC", True)
    res, calls = run(tmp_path / "e", '{"ok": true}', critic=None)
    assert calls["critic"] == 1


def test_refusal_not_reviewed(tmp_path):
    r, calls = make(tmp_path, '{"ok": true}')
    r.transport = lambda *a: TransportResult(text=json.dumps({"answer": "Not in the rules.", "refusal": True, "citations": []}), prompt_tokens=10, completion_tokens=5)
    res = g.answer(r, "q?", CH, "en", critic=True)
    assert res.refusal and res.critic is None
