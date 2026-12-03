import json

import yaml

from ragrules.llm.router import Router, TransportError, TransportResult, estimate_tokens
from limits_support import limits_with_caps
from rulesapp.deps import LIMITS_SYSTEM
from rulesapp.fake_llm import fake_transport
from rulesapp.qa import generation as g
from rulesapp.qa.retrieval import RetrievedChunk


def chunk(i, doc, pages, text):
    return RetrievedChunk(f"c{i}", doc, pages, None, text, 1.0, 50)


CH = [chunk(1, "base-game", [3, 4], "Each player draws three cards at the start of the turn and may play one of them."),
      chunk(2, "expansion", [7], "In the expansion the harbor tile gives one extra coin to the active player.")]


def make_router(tmp_path, transport):
    return Router(LIMITS_SYSTEM, tmp_path / "cache", tmp_path / "cache/ledger.jsonl", transport=transport,
                  clock=lambda: 0.0, sleep=lambda s: None, mode="system")


def reply(**kw):
    body = {"answer": "Three cards.", "refusal": False,
            "citations": [{"doc": "base-game", "page": 3, "quote": "draws three cards at the start of the turn"}]}
    body.update(kw)
    return TransportResult(text=json.dumps(body), prompt_tokens=100, completion_tokens=20)


def test_fake_format_and_verification(tmp_path):
    r = make_router(tmp_path, fake_transport)
    res = g.answer(r, "How many cards?", CH, "en", {"players": 3, "mode": "coop", "extra": {}})
    assert res.prompt_version.startswith("app-answer-v14") and not res.refusal and not res.parse_failed
    c = res.citations[0]
    assert (c.document_id, c.page, c.verified, c.page_match) == ("base-game", 3, True, True)
    assert res.model == "gemini-3.5-flash-lite" and res.provider == "gemini" and not res.fallback_used
    assert res.tokens["prompt"] > 0 and res.used_chunk_ids == ["c1", "c2"]


def test_prompt_content_and_language_map(tmp_path):
    seen = []

    def tr(provider, model, messages, *a):
        seen.append(messages)
        return reply()

    g.answer(make_router(tmp_path, tr), "Ile kart?", CH, "pl", {"players": 2, "mode": "solo", "extra": {"x": "y"}})
    sys_, user = seen[0][0]["content"], seen[0][1]["content"]
    assert "Polish" in sys_ and "VERBATIM" in sys_ and "refusal" in sys_
    assert "[doc=base-game page=3] Each player" in user and "[doc=expansion page=7]" in user
    assert "players: 2; mode: solo; x: y" in user and user.rstrip().endswith("Question: Ile kart?")
    assert g.lang_name("uk") == "Ukrainian" and "same language" in g.lang_name("unknown")


def test_refusal(tmp_path):
    res = g.answer(make_router(tmp_path, lambda *a: reply(answer="Not in the rules.", refusal=True, citations=[])),
                   "q?", CH, "en")
    assert res.refusal and res.citations == [] and not res.parse_failed


def test_citation_policy(tmp_path):
    cits = [{"doc": "base-game", "page": 3, "quote": "draws three cards"},                           # 3 words -> null
            {"doc": "base-game", "page": 9, "quote": "draws three cards at the start of the turn"},  # wrong page
            {"doc": "base-game", "page": 7, "quote": "harbor tile gives one extra coin"},            # other doc
            {"doc": "base-game", "page": 3, "quote": "players must discard everything immediately now"}]  # invented
    res = g.answer(make_router(tmp_path, lambda *a: reply(citations=cits)), "q?", CH, "en")
    # returned in document order (base page 3, 3, 9, then the expansion), not the order the model wrote them
    assert [(c.verified, c.page_match) for c in res.citations] == [(None, None), (False, None), (True, False),
                                                                    (True, False)]
    assert res.citations[3].document_id == "expansion"
    assert res.answer == "Three cards."          # never discarded


def test_invalid_json_retry_then_ok(tmp_path):
    outs = [TransportResult(text="sorry, not json", prompt_tokens=10, completion_tokens=5), reply()]
    calls = []

    def tr(*a):
        calls.append(a)
        return outs[len(calls) - 1]

    res = g.answer(make_router(tmp_path, tr), "q?", CH, "en")
    assert len(calls) == 2 and res.retried and not res.parse_failed and res.citations[0].verified
    assert res.prompt_tokens == 110 and res.completion_tokens == 25


def test_invalid_json_twice_gives_plain_text(tmp_path):
    res = g.answer(make_router(tmp_path, lambda *a: TransportResult(text="Plain text answer.", prompt_tokens=10,
                                                                     completion_tokens=5)), "q?", CH, "en")
    assert res.parse_failed and res.retried and res.citations == [] and res.answer == "Plain text answer."


def test_fallback_on_429_uses_own_params(tmp_path):
    calls = []

    def tr(provider, model, messages, mct, temperature, effort, rf):
        calls.append((model, mct, effort, rf))
        if provider == "gemini":
            raise TransportError(429, "rl", {"retry-after": "1"})
        return reply()

    res = g.answer(make_router(tmp_path, tr), "q?", CH, "en")
    assert res.fallback_used and res.model == "openai/gpt-oss-120b" and res.provider == "groq"
    assert calls[0][:3] == ("gemini-3.5-flash-lite", 4000, None)    # caller asks 4000 (cap 16000): allowed up to the max
    assert calls[-1] == ("openai/gpt-oss-120b", 1600, "medium", g.JSON_MODE)


def test_request_within_cap_and_context_trimmed(tmp_path):
    big = [chunk(i, "base-game", [i + 1], ("word%d " % i) * 900) for i in range(14)]
    seen = []

    def tr(provider, model, messages, mct, *a):
        seen.append(estimate_tokens(messages) + mct)
        return reply()

    res = g.answer(make_router(tmp_path, tr), "q?", big, "en")      # primary = gemini, cap 16000, completion 4000
    assert seen and max(seen) <= 16000 and len(res.used_chunk_ids) < 14 and max(seen) > 12000
    seen.clear()
    r6 = Router(limits_with_caps(tmp_path, all_caps=6000), tmp_path / "c6", tmp_path / "c6/l.jsonl", transport=tr,
                clock=lambda: 0.0, sleep=lambda s: None, mode="system")
    res6 = g.answer(r6, "q?", big, "en")                           # every cap 6000: the old behaviour
    assert max(seen) <= 6000 and len(res6.used_chunk_ids) < len(res.used_chunk_ids)


def test_fallback_with_smaller_cap_rebuilds_the_request(tmp_path):
    big = [chunk(i, "base-game", [i + 1], ("word%d " % i) * 900) for i in range(14)]
    sizes = []

    def tr(provider, model, messages, mct, *a):
        sizes.append((model, estimate_tokens(messages) + mct, mct))
        if provider == "gemini":
            raise TransportError(429, "rl", {"retry-after": "1"})
        return reply()

    res = g.answer(make_router(tmp_path, tr), "q?", big, "en")
    assert res.fallback_used and res.model == "openai/gpt-oss-120b"
    gem = [s for s in sizes if s[0].startswith("gemini")]
    groq = [s for s in sizes if s[0].startswith("openai")]
    assert gem and gem[0][1] > 6000 and gem[0][2] == 4000                   # first the big request to the primary
    assert groq and all(s[1] <= 6000 for s in groq) and groq[0][2] == 1600  # the fallback got a rebuilt, smaller one
    assert len(res.used_chunk_ids) < 14                                     # used = the chunks of the request that worked


def test_system_chains_have_no_cerebras():
    cfg = yaml.safe_load(LIMITS_SYSTEM.read_text(encoding="utf-8"))
    assert set(cfg["providers"]) <= {"groq", "gemini", "ollama"}
    assert cfg["max_retries"] == 1 and cfg["max_wait_s"] == 5
    ok_models = {m for p in cfg["providers"].values() for m in p["models"]}
    for role in ("chat", "service", "content"):
        chain = [cfg["roles"][role]] + cfg["fallbacks"][cfg["roles"][role]]
        assert all(m in ok_models and m != "gpt-oss-120b" for m in chain), chain
    assert cfg["providers"]["groq"]["models"]["openai/gpt-oss-120b"]["params"] == {
        "reasoning_effort": "medium", "max_completion_tokens": 1600}
    assert "reasoning_effort" not in cfg["providers"]["gemini"]["models"]["gemini-3.5-flash-lite"]["params"]


def test_answer_prompt_has_terminology_rule():
    from rulesapp.qa.generation import SYSTEM_TEMPLATE, TERM_RULES_DIFFERENT
    assert "{t10}" in SYSTEM_TEMPLATE and "{t11}" in SYSTEM_TEMPLATE
    assert "TERMINOLOGY" in TERM_RULES_DIFFERENT["t10"] and "power counter" in TERM_RULES_DIFFERENT["t10"]


def test_strip_internal_refs():
    from rulesapp.qa.generation import strip_internal_refs as s
    assert s("Щоб перемогти, набрати 500 очок (document rules-uno-colors-rule-mattel-56de774a, page 3).") == "Щоб перемогти, набрати 500 очок."
    assert s("Набрати 500 очок [doc=uno page=3].") == "Набрати 500 очок."
    assert s("Скинути половину карт (це правило бази).") == "Скинути половину карт (це правило бази)."
