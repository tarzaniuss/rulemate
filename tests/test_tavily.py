"""Tavily fallback experiment: mocked network, scorer and router."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragrules.forum import review as rv, tavily as tv  # noqa: E402
from ragrules.forum.common import ForumHTTPError, HttpClient  # noqa: E402
from ragrules.forum.pipeline import Deps, ForumCfg, analyse_citations  # noqa: E402
from ragrules.schemas import Question  # noqa: E402

PDF = [{"chunk_id": "c1", "document_id": "catan", "page": 3, "section_path": [], "text": "base game supports three or four players"}]
WEB_TEXT = "with the extension up to six players can play and you need extra frame pieces and more resource cards " * 3


def mk_http(tmp_path, calls, status=200):
    def transport(method, url, params, headers, body):
        calls.append((url, body, headers))
        if status != 200:
            return status, "", {}
        if url.endswith("/search"):
            return 200, json.dumps({"results": [
                {"url": "https://www.example.com/a", "title": "A", "content": WEB_TEXT, "score": 0.9},
                {"url": "https://boardgamegeek.com/thread/42/x", "title": "own", "content": "own thread " * 30}]}), {}
        return 200, json.dumps({"results": [{"url": body["urls"][0], "raw_content": WEB_TEXT}]}), {}
    return HttpClient(tmp_path, min_interval_s=0, transport=transport, sleep=lambda s: None, max_attempts=1)


def test_search_body_and_credit_counter(tmp_path):
    calls = []
    t = tv.TavilyClient(mk_http(tmp_path, calls), "KEY", 5)
    r = t.search("catan six players", 6)
    body = calls[0][1]
    assert body["search_depth"] == "basic" and body["include_answer"] is False and "include_domains" not in body
    assert calls[0][2]["Authorization"] == "Bearer KEY"
    assert len(r) == 2
    t.search("catan six players", 6)                       # cached: no network, no credit
    assert t.used() == {"search": 1, "extract": 0}
    t.extract("https://www.example.com/a")
    assert t.credits_used() == 2


def test_budget_and_429_stop(tmp_path):
    t = tv.TavilyClient(mk_http(tmp_path, [], 429), "K", 1)
    with pytest.raises(ForumHTTPError) as e:
        t.search("q", 3)
    assert e.value.status == 429                         # no retry (max_attempts=1)
    t2 = tv.TavilyClient(mk_http(tmp_path / "b", []), "K", 1)
    t2.search("q", 3)
    with pytest.raises(ValueError):
        t2.search("other", 3)


def test_fragments_marker_and_citation_source():
    res = [{"url": "https://www.example.com/a", "title": "A", "content": WEB_TEXT, "date": "2020-01-01"}]
    fr = tv.web_fragments(res, {}, 20)
    assert len(fr) > 1 and fr[0]["domain"] == "example.com" and fr[0]["thread_id"] == res[0]["url"]
    ctx = tv.merge_contexts(PDF, [{**fr[0], "rerank_score": 1.0}], 2500)
    assert ctx[0]["chunk_id"] == "c1" and ctx[1]["text"].startswith("[WEB: example.com")
    quote = "up to six players can play and you need extra frame pieces"
    cits = analyse_citations(f"Answer “{quote}” [1, p. 1] and “base game supports three or four players” [2, p. 1]", ctx)
    assert cits[0]["source_kind"] == "web" and cits[0]["source_ref"].startswith("Веб: example.com")
    assert cits[1]["source_kind"] == "pdf"


def test_merge_budget_total():
    big = [{"chunk_id": f"c{i}", "document_id": "d", "page": 1, "section_path": [], "text": "word " * 200} for i in range(10)]
    fr = tv.web_fragments([{"url": "https://x.org/p", "title": "", "content": "w " * 150}], {}, 150)
    ctx = tv.merge_contexts(big, [{**fr[0], "rerank_score": 1}], 2500)
    from ragrules.chunking.structural import est_tokens
    assert sum(est_tokens(c["text"]) for c in ctx) <= 2500 + est_tokens(big[0]["text"])
    assert ctx[-1]["source"] == "web"


class FakeRouter:
    def __init__(self):
        self.calls = []

    def complete(self, model, msgs, max_tokens, op, **kw):
        self.calls.append((op, msgs))
        if op == "forum_rewrite":
            return SimpleNamespace(text="six players catan extension", prompt_tokens=5, completion_tokens=5)
        txt = "Web: “up to six players can play and you need extra frame pieces” [1, p. 1]"
        return SimpleNamespace(text=txt, prompt_tokens=100, completion_tokens=20, reasoning_tokens=0, cached_tokens=0,
                               latency_s=0.1, finish_reason="stop", model="m", provider="p", cached=False)


def mkq(**kw):
    d = dict(id="q1", game="Catan", text="Can we play with six?", language="en", qtype="unanswerable",
             reference_answer="-", author="human", scope=["catan"])
    return Question(**{**d, **kw})


def test_run_question_own_thread_removed_and_web_in_answer(tmp_path):
    calls = []
    tav = tv.TavilyClient(mk_http(tmp_path, calls), "K", 10)
    router = FakeRouter()
    deps = Deps(router=router, generator="g", rewrite_model="r", scorer=lambda q, ts: [0.0] * len(ts), max_completion=300)
    pdf = {"best_score": -5.0, "ranked": PDF}
    pdf_only = {"answer": "[NO_ANSWER_IN_CONTEXT] no", "refusal": True, "tokens": {"prompt": 1, "completion": 1}}
    rec = tv.run_question(deps, tav, mkq(source_thread_id="bgg:42"), pdf, ForumCfg(fragment_words=20), pdf_only, 6)
    assert rec["web"]["own_removed"] == ["https://boardgamegeek.com/thread/42/x"]
    assert rec["web"]["n_above_threshold"] == 2 and rec["web"]["extracted"] is None
    c = rec["configs"]["pdf_web"]
    assert c["citations"][0]["source_kind"] == "web" and c["forum_fragments"][0]["domain"] == "example.com"
    sysmsg = [m for op, ms in router.calls if op == "tavily_answer" for m in ms if m["role"] == "system"][0]["content"]
    assert "IGNORE" in sysmsg and "WEB" in sysmsg


def test_weak_snippets_trigger_extract_then_identical_context(tmp_path):
    calls = []
    tav = tv.TavilyClient(mk_http(tmp_path, calls), "K", 10)
    deps = Deps(router=FakeRouter(), generator="g", rewrite_model="r", scorer=lambda q, ts: [-9.0] * len(ts), max_completion=300)
    pdf = {"best_score": -5.0, "ranked": PDF}
    rec = tv.run_question(deps, tav, mkq(), pdf, ForumCfg(fragment_words=20), {"answer": "x", "refusal": True}, 6)
    assert rec["web"]["extracted"]["url"] == "https://www.example.com/a" and tav.used()["extract"] == 1
    assert rec["web"]["n_above_threshold"] == 0
    assert rec["configs"]["pdf_web"]["same_as"] == "pdf_only"


def test_review_sheet_has_two_blind_answers_and_unchecked_note():
    base = {"answer": "A one", "refusal": True, "citations": []}
    web = {"answer": "B two", "refusal": False, "citations": [], "forum_fragments": []}
    rec = {"question_id": "q1", "triggered": True, "configs": {"pdf_only": base, "pdf_web": web}}
    md, key = rv.build_review([rec], {"q1": mkq()}, 0, {"q1": ("unchecked", None)})
    assert "не перевірялась анотатором" in md and "**Оцінка A:**" in md and "**Оцінка B:**" in md
    assert sorted(sum(key["questions"]["q1"].values(), [])) == ["pdf_only", "pdf_web"]
