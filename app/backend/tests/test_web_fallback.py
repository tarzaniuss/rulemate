"""Web fallback (OFF by default): switch, limits, cache, credit reservation, schema. Network and models are fakes
(RULESAPP_LLM=fake from conftest); no real Tavily / BGG / Gemini calls."""
import json
import threading

import pytest
from sqlalchemy import text

from ragrules.llm.router import Router, TransportResult
from ragrules.webfb.pipeline import Deps
from rulesapp import models as m
from rulesapp.config import get_settings
from rulesapp.deps import LIMITS_SYSTEM, get_router
from rulesapp.fake_llm import fake_transport
from rulesapp.qa import api as qa_api
from rulesapp.webfallback import limits
from rulesapp.webfallback import service as wsvc
from rulesapp.webfallback.deps import get_deps_factory
from rulesapp.webfallback.runtime import FINAL_CFG, AppTavily

from test_ask_api import P, Q1, db, world  # noqa: F401  (fixtures: game with indexed fake documents)

WQ = "Can I move a robber onto the desert hex in Catan"
PAGE = ("Catan FAQ. When a seven is rolled the robber must be moved. The robber may be moved onto the desert hex "
        "and to any other land hex. The player who moved it steals one resource card from a neighbouring player. "
        "Players holding more than seven resource cards discard half of them rounded down before the robber moves. "
        "This rule is the same in the base game and in every official expansion of the game.")


class Net:
    """Fake Tavily transport: counts calls, returns one page per query (status / body configurable)."""

    def __init__(self, status=200, usage=None):
        self.calls, self.status, self.usage = [], status, usage

    def __call__(self, method, url, headers, body):
        self.calls.append(body["query"])
        if self.status != 200:
            return self.status, "{}"
        data = {"results": [{"url": "https://www.catan.com/faq", "title": "Catan FAQ", "content": "Catan FAQ",
                             "raw_content": PAGE, "score": 0.9}]}
        if self.usage is not None:
            data["usage"] = {"credits": self.usage}
        return 200, json.dumps(data)


def make_factory(net, tmp_path):
    def factory(router, rc, rerank=None):
        tav = AppTavily("k", tmp_path / "tav", rc, transport=net, sleep=lambda s: None)
        return Deps(router=router, generator="gemini-3.5-flash-lite", rewrite_model="gemini-3.5-flash-lite",
                    scorer=lambda q, texts: [5.0] * len(texts), tav=tav, max_completion=1200, allow_fallback=True)
    return factory


def llm(tmp_path, web_answer=None, refuse_app=True):
    """System router with a fake transport. web_answer: text for the web-answer call (None = fake_llm default)."""
    def tr(provider, model, messages, mct, temp, effort, rf):
        sysm = str(messages[0].get("content", ""))
        if "numbered web excerpts" in sysm and web_answer is not None:
            return TransportResult(text=web_answer, prompt_tokens=100, completion_tokens=20)
        if refuse_app and "You answer questions about board game rules" in sysm:
            return TransportResult(text=json.dumps({"answer": "The rules do not say.", "refusal": True, "citations": []}),
                                   prompt_tokens=100, completion_tokens=20)
        return fake_transport(provider, model, messages, mct, temp, effort, rf)
    return Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/ledger.jsonl", transport=tr, clock=lambda: 0.0,
                  sleep=lambda s: None, mode="system")


@pytest.fixture()
def web(world, db, tmp_path, monkeypatch):  # noqa: F811
    app, client, gid = world
    g = db.get(m.Game, gid)
    g.title = "Catan"
    db.commit()
    for t in ("web_answer_cache", "web_client_usage", "web_credits"):
        db.execute(text(f"DELETE FROM {t}"))
    db.commit()
    s = get_settings()
    monkeypatch.setattr(s, "WEB_FALLBACK_ENABLED", True)
    monkeypatch.setattr(s, "WEB_FALLBACK_MODE", "button")
    monkeypatch.setattr(s, "WEB_FALLBACK_MONTHLY_CREDITS", 200)
    monkeypatch.setattr(s, "WEB_FALLBACK_DAILY_PER_CLIENT", 15)
    monkeypatch.setattr(s, "WEB_FALLBACK_MAX_CREDITS_PER_REQUEST", 5)
    net = Net()
    app.dependency_overrides[get_router] = lambda: llm(tmp_path)
    app.dependency_overrides[get_deps_factory] = lambda: make_factory(net, tmp_path)
    app.dependency_overrides[qa_api.get_rerank] = lambda: (lambda q, texts: [5.0] * len(texts))
    yield app, client, gid, net, s, db
    for t in ("web_answer_cache", "web_client_usage", "web_credits"):
        db.execute(text(f"DELETE FROM {t}"))
    db.commit()


def ask_web(client, gid, q=WQ, ua="ua1", **kw):
    return client.post(f"/api/games/{gid}/ask-web", json={"question": q, **kw}, headers={"user-agent": ua})


# ------------------------------------------------------------------ switch OFF = nothing changes
def test_disabled_status_404_and_ask_unchanged(web, monkeypatch):
    app, c, gid, net, s, db = web
    monkeypatch.setattr(s, "WEB_FALLBACK_ENABLED", False)
    monkeypatch.setattr(s, "WEB_FALLBACK_MODE", "auto")           # even auto does nothing when the switch is off
    st = c.get("/api/web-fallback/status").json()
    assert st == {"enabled": False, "mode": "auto", "credits_left_month": None, "per_client_left": None}
    r = ask_web(c, gid)
    assert r.status_code == 404 and r.json()["detail"]["code"] == "web_fallback_disabled"
    r = c.post(f"/api/games/{gid}/ask", json={"question": Q1, "document_ids": [P + "exp"]})
    assert r.status_code == 200
    j = r.json()
    assert j["refusal"] is True                                     # the fake app answer refuses
    assert "web" not in j and "web_fallback_available" not in j
    assert set(j) == {"answer", "lang", "refusal", "citations", "understood_as", "hint", "continues", "citation_spans", "term_notes", "auto_documents", "sources_external", "simplified", "mode", "dispute", "model", "provider",
                      "fallback_used", "latency_s", "timings", "tokens", "message_id", "conversation_id"}
    assert net.calls == [] and limits.credits_used() == 0


# ------------------------------------------------------------------ switch ON
def test_status_and_answer_schema(web):
    app, c, gid, net, s, db = web
    st = c.get("/api/web-fallback/status").json()
    assert st == {"enabled": True, "mode": "button", "credits_left_month": 200, "per_client_left": 15}
    r = ask_web(c, gid)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["label"] == "unofficial" and j["lang"] == "en" and j["refusal"] is False and j["cached"] is False
    assert j["credits_used"] == 2 and len(net.calls) == 2           # question + one FAQ-style query
    assert "unofficial" in j["notice"].lower()
    src = j["sources"][0]
    assert set(src) == {"title", "url", "domain", "kind", "verified", "quote_found", "quote", "source_type"}
    assert src["domain"] == "catan.com" and src["kind"] == "web" and src["verified"] is True
    assert src["quote_found"] is True and src["source_type"] == "publisher" and 0 < len(src["quote"]) <= 300
    assert j["reason"] is None
    assert j["provider"] == "gemini" and j["fallback_used"] is False and j["tokens"]["prompt"] > 0
    assert j["timings"]["total_s"] >= 0 and j["message_id"] and j["conversation_id"]
    assert limits.credits_used() == 2
    st = c.get("/api/web-fallback/status", headers={"user-agent": "ua1"}).json()
    assert st["credits_left_month"] == 198 and st["per_client_left"] == 14
    msgs = db.query(m.Message).filter(m.Message.conversation_id == j["conversation_id"]).order_by(m.Message.id).all()
    assert [x.role.value for x in msgs] == ["user", "assistant"] and msgs[0].text == WQ
    aj = msgs[1].answer_json
    assert aj["web"] is True and aj["sources"][0]["domain"] == "catan.com" and aj["label"] == "unofficial"


def test_cache_second_identical_question_is_free(web):
    app, c, gid, net, s, db = web
    first = ask_web(c, gid).json()
    n = len(net.calls)
    second = ask_web(c, gid, q="  can i move a ROBBER onto the desert hex in catan?? ", ua="ua2").json()
    assert second["cached"] is True and second["credits_used"] == 0 and len(net.calls) == n
    assert second["answer"] == first["answer"] and second["sources"] == first["sources"]
    assert limits.credits_used() == 2 and limits.client_used(limits.client_hash("testclient", "ua2")) == 0
    assert second["message_id"] != first["message_id"]


def test_monthly_limit_refuses_without_network(web):
    app, c, gid, net, s, db = web
    s.WEB_FALLBACK_MONTHLY_CREDITS = 3
    assert ask_web(c, gid).status_code == 200                       # 2 of 3 used, 1 left < 2 needed
    n = len(net.calls)
    r = ask_web(c, gid, q="What happens when the robber card is played in Catan")
    assert r.status_code == 429 and r.json()["detail"]["code"] == "web_credits_exhausted"
    assert len(net.calls) == n and limits.credits_used() == 2
    assert c.get("/api/web-fallback/status").json()["credits_left_month"] == 1


def test_daily_limit_per_client(web):
    app, c, gid, net, s, db = web
    s.WEB_FALLBACK_DAILY_PER_CLIENT = 1
    assert ask_web(c, gid, ua="a").status_code == 200
    r = ask_web(c, gid, q="What happens when the robber card is played in Catan", ua="a")
    assert r.status_code == 429 and r.json()["detail"]["code"] == "web_client_limit"
    assert limits.credits_used() == 2                                # the refusal spent nothing
    assert ask_web(c, gid, q="What happens when the robber card is played in Catan", ua="b").status_code == 200


def test_reservation_is_atomic_under_race(web):
    app, c, gid, net, s, db = web
    ok, bad = [], []

    def one():
        try:
            limits.reserve_credits(1, 5)
            ok.append(1)
        except limits.CreditsExhausted:
            bad.append(1)
    ts = [threading.Thread(target=one) for _ in range(12)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(ok) == 5 and len(bad) == 7 and limits.credits_used() == 5
    with pytest.raises(limits.CreditsExhausted):
        limits.reserve_credits(6, 5)                                 # an empty month cannot be overdrawn either
    limits.release_credits(2)
    assert limits.credits_used() == 3


def test_weak_answer_retries_and_counts_all_credits(web, tmp_path):
    app, c, gid, net, s, db = web
    app.dependency_overrides[get_router] = lambda: llm(tmp_path, web_answer="STATUS: no_answer\nANSWER: nothing\nSOURCES:")
    j = ask_web(c, gid).json()
    assert j["refusal"] is True and j["sources"] == [] and "could not find" in j["answer"]
    assert j["credits_used"] == 3 == limits.credits_used()           # 2 + the retry (fake expansion repeats one query: cached)
    # refusals are not cached: the same question searches again
    j2 = ask_web(c, gid, ua="other").json()
    assert j2["cached"] is False and j2["refusal"] is True and limits.credits_used() == 3   # Tavily results cached on disk: free


def test_retry_stops_at_monthly_limit_and_never_exceeds_it(web, tmp_path):
    app, c, gid, net, s, db = web
    s.WEB_FALLBACK_MONTHLY_CREDITS = 2
    app.dependency_overrides[get_router] = lambda: llm(tmp_path, web_answer="STATUS: no_answer\nANSWER: nothing\nSOURCES:")
    r = ask_web(c, gid)
    assert r.status_code == 200 and r.json()["refusal"] is True
    assert limits.credits_used() == 2          # the retry was not paid


def test_per_request_cap(web, tmp_path):
    app, c, gid, net, s, db = web
    s.WEB_FALLBACK_MAX_CREDITS_PER_REQUEST = 2
    app.dependency_overrides[get_router] = lambda: llm(tmp_path, web_answer="STATUS: no_answer\nANSWER: nothing\nSOURCES:")
    assert ask_web(c, gid).json()["credits_used"] == 2


@pytest.mark.parametrize("status_code", [500, 432, 429])
def test_provider_error_is_503_and_refunds(web, status_code):
    app, c, gid, net, s, db = web
    net.status = status_code
    r = ask_web(c, gid)
    assert r.status_code == 503 and r.json()["detail"]["code"] == "web_fallback_unavailable"
    assert len(net.calls) == 1                                       # no retry
    assert limits.credits_used() == 0 and c.get("/api/web-fallback/status").json()["per_client_left"] == 15


def test_provider_charging_more_is_counted(web):
    app, c, gid, net, s, db = web
    net.usage = 2                                                    # every search charged 2 instead of 1
    assert ask_web(c, gid).json()["credits_used"] == 4 and limits.credits_used() == 4


def test_unknown_game_message_and_documents(web):
    app, c, gid, net, s, db = web
    assert ask_web(c, 999999).status_code == 404
    assert ask_web(c, gid, message_id=999999).status_code == 404
    assert ask_web(c, gid, document_ids=["nope"]).status_code == 422


# ------------------------------------------------------------------ /ask integration
def _ask_refusal(c, gid):
    r = c.post(f"/api/games/{gid}/ask", json={"question": Q1, "document_ids": [P + "exp"]})
    assert r.status_code == 200 and r.json()["refusal"] is True
    return r.json()


def test_button_mode_ask_only_offers(web):
    app, c, gid, net, s, db = web
    j = _ask_refusal(c, gid)
    assert j["web_fallback_available"] is True and "web" not in j and net.calls == []
    w = ask_web(c, gid, q=Q1, document_ids=[P + "exp"], conversation_id=j["conversation_id"], message_id=j["message_id"])
    assert w.status_code == 200
    msgs = db.query(m.Message).filter(m.Message.conversation_id == j["conversation_id"]).order_by(m.Message.id).all()
    assert [x.role.value for x in msgs] == ["user", "assistant", "assistant"]          # no duplicate user message
    assert msgs[2].answer_json["web"] is True and msgs[2].answer_json["web_for"] == j["message_id"]
    assert ask_web(c, gid, conversation_id=j["conversation_id"] + 1000, message_id=j["message_id"]).status_code == 404


def test_button_mode_answered_question_has_no_new_keys(web, tmp_path):
    app, c, gid, net, s, db = web
    app.dependency_overrides[get_router] = lambda: llm(tmp_path, refuse_app=False)
    j = c.post(f"/api/games/{gid}/ask", json={"question": Q1, "document_ids": [P + "exp"]}).json()
    assert j["refusal"] is False and "web" not in j and "web_fallback_available" not in j


def test_auto_mode_runs_web_after_refusal(web):
    app, c, gid, net, s, db = web
    s.WEB_FALLBACK_MODE = "auto"
    j = _ask_refusal(c, gid)
    w = j["web"]
    assert w["label"] == "unofficial" and w["sources"][0]["domain"] == "catan.com" and w["credits_used"] == 2
    assert w["conversation_id"] == j["conversation_id"] and w["message_id"] != j["message_id"]
    assert j["web_fallback_available"] is True


def test_auto_mode_limit_keeps_refusal_and_button(web):
    app, c, gid, net, s, db = web
    s.WEB_FALLBACK_MODE = "auto"
    s.WEB_FALLBACK_MONTHLY_CREDITS = 1
    j = _ask_refusal(c, gid)
    assert "web" not in j and j["web_fallback_available"] is True and net.calls == []


def test_final_cfg_matches_experiment_yaml():
    import yaml
    from rulesapp.config import REPO_ROOT
    cfg = yaml.safe_load((REPO_ROOT / "experiments/web_fallback.yaml").read_text(encoding="utf-8"))["versions"]["final"]
    for k, v in cfg.items():
        assert FINAL_CFG[k] == v, k


def test_normalize_and_cache_key():
    assert wsvc.normalize_question(" Can I?  YES!! ") == "can i yes"
    assert wsvc.cache_key("Can I?", 1, "en") == wsvc.cache_key("can i", 1, "en") != wsvc.cache_key("can i", 2, "en")
    assert wsvc.web_lang("Чи можна?") == "uk" and wsvc.web_lang("ok?") == "en"


# ------------------------------------------------------------------ relevance guards
def test_off_topic_spends_no_credits(web):
    app, c, gid, net, s, db = web
    r = ask_web(c, gid, q="Who won the World Series in 2020?")
    j = r.json()
    assert r.status_code == 200 and j["refusal"] is True and j["reason"] == "off_topic" and j["sources"] == []
    assert j["credits_used"] == 0 and limits.credits_used() == 0 and net.calls == []
    assert limits.client_used(limits.client_hash("testclient", "ua1")) == 0
    assert db.query(m.WebAnswerCache).count() == 0
    ju = ask_web(c, gid, q="Хто виграв Світову серію 2020? (World Series)").json()
    assert ju["reason"] == "off_topic" and "не стосується" in ju["answer"]


def test_guard_fails_open_and_parses():
    from rulesapp.webfallback import guard
    assert guard.parse_guard('{"about_this_game": false, "topic": "x"}') is False
    assert guard.parse_guard('{"about_this_game": true}') is True
    assert guard.parse_guard("garbage") is True and guard.parse_guard('{"x": 1}') is True

    class Boom:
        def model_for(self, r):
            return "m"

        def complete(self, *a, **k):
            raise RuntimeError("down")
    assert guard.about_this_game(Boom(), "Catan", "q") is True


def test_answers_question_false_is_not_found_and_not_cached(web, tmp_path):
    app, c, gid, net, s, db = web
    ans = ("STATUS: answered\nANSWERS_QUESTION: no\nANSWER: The robber may be moved onto the desert hex.\nSOURCES:\n"
           "1 | The robber may be moved onto the desert hex and to any other land hex")
    app.dependency_overrides[get_router] = lambda: llm(tmp_path, web_answer=ans)
    j = ask_web(c, gid).json()
    assert j["refusal"] is True and j["reason"] == "not_found" and j["sources"] == [] and "could not find" in j["answer"]
    assert j["credits_used"] == 2 == limits.credits_used()          # credits were spent and recorded
    assert db.query(m.WebAnswerCache).count() == 0
    msg = db.get(m.Message, j["message_id"])
    assert msg.answer_json["reason"] == "not_found" and msg.answer_json["credits_used"] == 2
    # "yes" is shown and cached
    app.dependency_overrides[get_router] = lambda: llm(tmp_path / "b", web_answer=ans.replace("ANSWERS_QUESTION: no", "ANSWERS_QUESTION: yes"))
    j2 = ask_web(c, gid, ua="u2").json()
    assert j2["refusal"] is False and j2["reason"] is None and db.query(m.WebAnswerCache).count() == 1


def test_parse_answers_question():
    from ragrules.webfb import answer as A
    assert A.parse_tagged("STATUS: answered\nANSWERS_QUESTION: no\nANSWER: x\nSOURCES:")["answers_question"] is False
    assert A.parse_tagged("STATUS: answered\nANSWER: x\nSOURCES:")["answers_question"] is None
    assert A.interpret('{"status":"answered","answers_question":false,"answer":"x","sources":[]}', [], None, "en")["answers_question"] is False


@pytest.mark.parametrize("dom,typ", [
    ("boardgamegeek.com", "forum_bgg"), ("www.boardgamegeek.com", "forum_bgg"), ("boardgames.stackexchange.com", "qa_se"),
    ("catan.com", "publisher"), ("www.zmangames.com", "publisher"), ("asmodee.co.uk", "publisher"),
    ("fantasyflightgames.com", "publisher"), ("old.reddit.com", "reddit"), ("youtube.com", "video"),
    ("notcatan.com", "other"), ("example.org", "other")])
def test_source_type_by_domain(dom, typ):
    from rulesapp.webfallback.guard import source_type
    assert source_type(dom) == typ


def test_switch_off_still_404_and_no_guard_call(web, monkeypatch):
    app, c, gid, net, s, db = web
    monkeypatch.setattr(s, "WEB_FALLBACK_ENABLED", False)
    calls = []
    app.dependency_overrides[get_router] = lambda: calls.append(1) or None
    r = ask_web(c, gid, q="Who won the World Series?")
    assert r.status_code == 404 and net.calls == []
