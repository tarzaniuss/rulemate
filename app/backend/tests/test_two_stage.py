"""Two-stage answer (qa/simplify.py): rewrite accepted / rejected by the code check / fallbacks. Fake LLM, no network."""
import pytest

from ragrules.llm.router import Router, TransportResult
from rulesapp.config import get_settings
from rulesapp.deps import LIMITS_SYSTEM, get_router
from rulesapp.fake_llm import fake_transport
from rulesapp.qa import simplify

from test_ask_api import P, db, world, fake_embed, fake_rerank  # noqa: F401

Q = "What happens when a player rolls a seven on the dice"
DRAFT = "(fake)"          # stage-1 fake answer starts with this and quotes the first fragment


def mk(tmp_path, rewrite, calls):
    """rewrite: str (JSON answer text) or Exception instance to raise, or callable(draft)->str."""
    def tr(provider, model, messages, *a):
        if "You edit an answer about board game rules" in str(messages[0]["content"]):
            calls.append(messages)
            if isinstance(rewrite, Exception):
                raise rewrite
            import json, re
            d = re.search(r"DRAFT ANSWER:\n(.*?)\n\nVERIFIED QUOTES", messages[-1]["content"], re.S).group(1)
            body = rewrite(d) if callable(rewrite) else rewrite
            return TransportResult(text=json.dumps({"answer": body}), prompt_tokens=50, completion_tokens=20)
        return fake_transport(provider, model, messages, *a)
    return Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr, clock=lambda: 0.0,
                  sleep=lambda s: None, mode="system")


def ask(world, tmp_path, rewrite, flag=True, q=Q, monkeypatch=None):
    app, c, gid = world
    calls = []
    app.dependency_overrides[get_router] = lambda: mk(tmp_path, rewrite, calls)
    monkeypatch.setattr(get_settings(), "TWO_STAGE_ANSWER", flag)
    j = c.post(f"/api/games/{gid}/ask", json={"question": q}).json()
    return j, calls


def stage1(world, tmp_path, monkeypatch):
    return ask(world, tmp_path, "x", flag=False, monkeypatch=monkeypatch)[0]


def test_flag_off_unchanged(world, tmp_path, monkeypatch):
    j, calls = ask(world, tmp_path, "In short: anything", flag=False, monkeypatch=monkeypatch)
    assert calls == [] and j["simplified"] is False and j["answer"].startswith(DRAFT)


def test_rewrite_accepted(world, tmp_path, monkeypatch):
    base = stage1(world, tmp_path, monkeypatch)
    j, calls = ask(world, tmp_path, lambda d: "In short: " + d.replace("(fake) ", ""), monkeypatch=monkeypatch)
    assert len(calls) == 1 and j["simplified"] is True and j["answer"].startswith("In short:")
    assert j["citations"] == base["citations"] or [c["quote"] for c in j["citations"]] == [c["quote"] for c in base["citations"]]


def test_rejected_new_number(world, tmp_path, monkeypatch):
    j, calls = ask(world, tmp_path, lambda d: d + " That happens on a 7 only.", monkeypatch=monkeypatch)
    assert len(calls) == 1 and j["simplified"] is False and j["answer"].startswith(DRAFT)


def test_rejected_new_name(world, tmp_path, monkeypatch):
    j, calls = ask(world, tmp_path, lambda d: d + " Then the Zorgblatt moves.", monkeypatch=monkeypatch)
    assert j["simplified"] is False and j["answer"].startswith(DRAFT)


def test_rejected_length(world, tmp_path, monkeypatch):
    j, _ = ask(world, tmp_path, "ok", monkeypatch=monkeypatch)
    assert j["simplified"] is False


def test_call_failure_falls_back(world, tmp_path, monkeypatch):
    j, calls = ask(world, tmp_path, RuntimeError("boom"), monkeypatch=monkeypatch)
    assert calls and j["simplified"] is False and j["answer"].startswith(DRAFT) and not j["refusal"]


def test_refusal_skips_stage_2(world, tmp_path, monkeypatch):
    app, c, gid = world
    calls = []

    def tr(provider, model, messages, *a):
        if "You edit an answer" in str(messages[0]["content"]):
            calls.append(1)
        return TransportResult(text='{"answer": "The rules do not say.", "refusal": true, "citations": [], "terms": []}',
                               prompt_tokens=50, completion_tokens=10)
    app.dependency_overrides[get_router] = lambda: Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl",
                                                          transport=tr, clock=lambda: 0.0, sleep=lambda s: None,
                                                          mode="system")
    monkeypatch.setattr(get_settings(), "TWO_STAGE_ANSWER", True)
    j = c.post(f"/api/games/{gid}/ask", json={"question": Q}).json()
    assert j["refusal"] is True and j["simplified"] is False and calls == []


def test_check_steps_and_internal_refs():
    orig = "Do this:\n1. Take 2 cards.\n2. Roll the dice."
    src = ["Take 2 cards. Roll the dice."]
    assert simplify.check("First:\n1. Take 2 cards.\n2. Roll the dice now.", orig, src, None)
    assert not simplify.check("Take 2 cards, then roll the dice and see.", orig, src, None)     # steps lost
    assert not simplify.check("Take 2 cards (document x, page 3). Roll the dice, then go.", orig, src, None)


def test_check_uses_term_memory():
    assert simplify.check("Візьми жетон влади і поклади його.", "Візьми жетон і поклади його вниз.", [],
                          {"power counter": "жетон влади"}) 
