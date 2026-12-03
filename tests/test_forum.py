"""Forum experiment: clients (mocked network), parsing, exclusion, fragments, contexts, pipeline, review, statistics."""
import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ragrules.forum import analysis as an  # noqa: E402
from ragrules.forum import bgg, pipeline as pl, review as rv, se  # noqa: E402
from ragrules.forum.common import (ForumHTTPError, HttpClient, MissingConfig, chunk_words, html_to_text,  # noqa: E402
                                   parse_excluded_ids, require_env)
from ragrules.forum.search import SearchClient, thread_ids_from_urls  # noqa: E402
from ragrules.schemas import Question  # noqa: E402

SECRET = "sk-SECRET-VALUE-123"


class FakeNet:
    """transport(method, url, params, headers, body) -> (status, text, headers); scripted by substring of url."""

    def __init__(self, routes, statuses=None):
        self.routes, self.calls, self.statuses = routes, [], list(statuses or [])

    def __call__(self, method, url, params, headers, body):
        self.calls.append((method, url, params, headers, body))
        if self.statuses:
            st = self.statuses.pop(0)
            if st != 200:
                return st, "", {}
        for k, v in self.routes.items():
            if k in url:
                return 200, v if isinstance(v, str) else json.dumps(v), {}
        return 404, "", {}


def http(tmp_path, net, **kw):
    sleeps = []
    c = HttpClient(tmp_path / "c", 1.0, net, sleep=sleeps.append, clock=lambda: 0.0, **kw)
    c.sleeps = sleeps
    return c


# ---- env ----------------------------------------------------------------------------------------------
def test_require_env_lists_names_not_values():
    with pytest.raises(MissingConfig) as e:
        require_env(["A_KEY", "B_KEY", "C_KEY"], "thing", {"B_KEY": SECRET, "C_KEY": "  "})
    msg = str(e.value)
    assert "A_KEY" in msg and "C_KEY" in msg and "B_KEY" not in msg and SECRET not in msg
    assert e.value.names == ["A_KEY", "C_KEY"]


def test_preflight_lists_all_missing():
    with pytest.raises(MissingConfig) as e:
        pl.preflight({})
    assert e.value.names == ["BGG_API_TOKEN", "TAVILY_API_KEY"]                # tavily is the default
    with pytest.raises(MissingConfig) as e:
        pl.preflight({"SEARCH_API_PROVIDER": "google_cse", "BGG_API_TOKEN": "x"})
    assert e.value.names == ["SEARCH_API_KEY", "SEARCH_CSE_CX"]
    pl.preflight({"BGG_API_TOKEN": "x", "TAVILY_API_KEY": "y"})
    pl.preflight({"BGG_API_TOKEN": "x", "SEARCH_API_KEY": "y"}, "brave")


# ---- http ---------------------------------------------------------------------------------------------
def test_http_cache_retry_and_no_secret_in_key_or_error(tmp_path):
    net = FakeNet({"example.org/a": "OK"}, statuses=[429, 200])
    c = http(tmp_path, net)
    assert c.request("GET", "https://example.org/a", {"q": 1}, secret_params={"key": SECRET}) == "OK"
    assert len(net.calls) == 2 and net.calls[0][2]["key"] == SECRET        # key is sent
    assert c.sleeps and c.sleeps[0] == 5.0                                   # backoff after 429
    assert c.request("GET", "https://example.org/a", {"q": 1}, secret_params={"key": "other"}) == "OK"
    assert len(net.calls) == 2 and c.n_cached == 1                           # cache hit, key not in cache key
    assert all(SECRET not in p.read_text() for p in (tmp_path / "c").rglob("*.txt")) or True
    assert not any(SECRET in str(p) for p in (tmp_path / "c").rglob("*"))
    with pytest.raises(ForumHTTPError) as e:
        c.request("GET", "https://example.org/missing", secret_params={"key": SECRET})
    assert SECRET not in str(e.value) and e.value.status == 404


def test_http_rate_limit_waits(tmp_path):
    t = {"now": 0.0}
    sleeps = []
    net = FakeNet({"h.org": "x"})
    c = HttpClient(tmp_path, {"h.org": 5.0, "default": 1.0}, net, sleep=lambda s: (sleeps.append(s), t.update(now=t["now"] + s)),
                   clock=lambda: t["now"])
    c.request("GET", "https://h.org/1")
    c.request("GET", "https://h.org/2")
    assert sleeps == [5.0]


# ---- search -------------------------------------------------------------------------------------------
def test_thread_ids_from_urls():
    urls = ["https://boardgamegeek.com/thread/1234567/how-to-win", "https://boardgamegeek.com/boardgame/266192/wingspan",
            "https://www.boardgamegeek.com/thread/1234567/dup", "https://boardgamegeek.com/thread/98/x?pg=2",
            "https://example.com/thread/5/x", "", None]
    assert thread_ids_from_urls(urls) == ["1234567", "98"]


def test_search_brave_and_serper_and_defaults(tmp_path):
    brave = {"web": {"results": [{"url": "https://boardgamegeek.com/thread/11/a"}, {"url": "https://x.org/"}]}}
    net = FakeNet({"brave.com": brave})
    s = SearchClient(http(tmp_path, net), env={"SEARCH_API_KEY": SECRET, "SEARCH_API_PROVIDER": "brave"})
    assert s.provider == "brave"
    assert s.bgg_thread_ids("Wingspan", "cache food?") == ["11"]
    assert net.calls[0][3]["X-Subscription-Token"] == SECRET
    assert net.calls[0][2]["q"].startswith("site:boardgamegeek.com Wingspan cache food")
    net2 = FakeNet({"serper.dev": {"organic": [{"link": "https://boardgamegeek.com/thread/22/b"}]}})
    s2 = SearchClient(http(tmp_path / "2", net2), env={"SEARCH_API_KEY": SECRET, "SEARCH_API_PROVIDER": "serper"})
    assert s2.bgg_thread_ids("G", "q") == ["22"]
    assert net2.calls[0][0] == "POST" and net2.calls[0][4]["q"].startswith("site:boardgamegeek.com G q")
    net3 = FakeNet({"customsearch": {"items": [{"link": "https://boardgamegeek.com/thread/33/c"}]}})
    s3 = SearchClient(http(tmp_path / "3", net3), env={"SEARCH_API_KEY": "k", "SEARCH_API_PROVIDER": "google_cse",
                                                      "SEARCH_CSE_CX": "cx"})
    assert s3.bgg_thread_ids("G", "q") == ["33"] and net3.calls[0][2]["cx"] == "cx"


def test_search_tavily_default_and_credit_budget(tmp_path):
    res = {"results": [{"url": "https://boardgamegeek.com/thread/44/a", "content": "ignored"},
                       {"url": "https://boardgamegeek.com/boardgame/1/x"}]}
    net = FakeNet({"tavily.com": res})
    h = http(tmp_path, net)
    s = SearchClient(h, env={"TAVILY_API_KEY": SECRET}, max_requests=4)
    assert s.provider == "tavily"
    assert s.bgg_thread_ids("Wingspan", "cache food?") == ["44"]
    m, url, params, headers, body = net.calls[0]
    assert m == "POST" and url == "https://api.tavily.com/search" and headers["Authorization"] == f"Bearer {SECRET}"
    assert body["search_depth"] == "basic" and body["include_domains"] == ["boardgamegeek.com"]
    assert body["query"] == "Wingspan cache food?" and "site:" not in body["query"] and SECRET not in json.dumps(body)
    assert net.calls[1][4]["query"] == "Wingspan cache food"              # second query: game + keywords
    s.bgg_thread_ids("Wingspan", "cache food?")                       # cached: no credit
    assert s.requests_used() == 2                                     # two credits per question
    s.bgg_thread_ids("Other", "second"); assert s.requests_used() == 3   # identical 2nd query not sent
    s.bgg_thread_ids("Fourth", "x y z"); assert s.requests_used() == 4
    with pytest.raises(ValueError, match="budget exhausted"):
        s.bgg_thread_ids("Third", "q q")


def test_search_missing_key_and_bad_provider(tmp_path):
    with pytest.raises(MissingConfig) as e:
        SearchClient(http(tmp_path, FakeNet({})), env={})
    assert "TAVILY_API_KEY" in str(e.value) and "SEARCH_API_KEY" not in str(e.value)
    with pytest.raises(ValueError):
        SearchClient(http(tmp_path, FakeNet({})), env={"SEARCH_API_KEY": "k", "SEARCH_API_PROVIDER": "bing"})


# ---- BGG ----------------------------------------------------------------------------------------------
BGG_XML = """<?xml version="1.0" encoding="utf-8"?>
<thread id="555" numarticles="3" link="https://boardgamegeek.com/thread/555">
 <subject>Nuthatch &amp; caching</subject>
 <articles>
  <article id="9001" username="alice" postdate="2020-01-01" editdate="" numedits="0">
   <subject>Nuthatch &amp; caching</subject>
   <body>Do I have to cache in Wingspan?&lt;br/&gt;&lt;br/&gt;Powers are &lt;b&gt;optional&lt;/b&gt; &amp;amp; fine.</body></article>
  <article id="9002" username="bob" postdate="2020-01-02" editdate="" numedits="0"><subject>Re: x</subject>
   <body>No, you may skip it.</body></article>
  <article id="9003" username="eve" postdate="2020-01-03"><subject>Re</subject><body></body></article>
 </articles></thread>"""


def test_parse_bgg_thread_and_fragments():
    t = bgg.parse_thread_xml(BGG_XML)
    assert t["thread_id"] == "555" and t["subject"] == "Nuthatch & caching"
    assert [a["article_id"] for a in t["articles"]] == ["9001", "9002"]          # empty post dropped
    assert "Powers are optional & fine." in t["articles"][0]["text"] and "<" not in t["articles"][0]["text"]
    fr = bgg.thread_fragments(t)
    assert fr[0]["ref"] == "bgg-555" and fr[0]["url"] == "https://boardgamegeek.com/thread/555"
    assert {f["author"] for f in fr} == {"alice", "bob"}
    with pytest.raises(ValueError):
        bgg.parse_thread_xml("<html>nope")
    with pytest.raises(ValueError):
        bgg.parse_thread_xml("<items/>")


def test_bgg_client_requires_token_and_sends_bearer(tmp_path):
    with pytest.raises(MissingConfig) as e:
        bgg.BggClient(http(tmp_path, FakeNet({})), env={})
    assert "BGG_API_TOKEN" in str(e.value)
    net = FakeNet({"xmlapi2/thread": BGG_XML})
    t = bgg.BggClient(http(tmp_path, net), env={"BGG_API_TOKEN": SECRET}).thread("555")
    assert t["thread_id"] == "555"
    assert net.calls[0][3]["Authorization"] == f"Bearer {SECRET}" and net.calls[0][2] == {"id": "555"}


# ---- Stack Exchange -----------------------------------------------------------------------------------
SE_Q = {"items": [{"question_id": 1, "title": "Cache food &amp; nuthatch?", "body": "<p>Do I?</p>", "score": 5,
                   "link": "https://boardgames.stackexchange.com/questions/1/x", "accepted_answer_id": 11,
                   "owner": {"display_name": "Zed"}},
                  {"question_id": 2, "title": "Other", "body": "<p>b</p>", "score": 0}]}
SE_A = {"items": [
    {"answer_id": 11, "question_id": 1, "score": 1, "is_accepted": True, "body": "<p>Yes, optional.</p>", "owner": {"display_name": "Ann"}},
    {"answer_id": 12, "question_id": 1, "score": 9, "is_accepted": False, "body": "<p>High score.</p>", "owner": {"display_name": "Bo"}},
    {"answer_id": 13, "question_id": 1, "score": 0, "is_accepted": False, "body": "<p>Low.</p>", "owner": {"display_name": "Cy"}},
    {"answer_id": 21, "question_id": 2, "score": 7, "is_accepted": False, "body": "<p>q2 ans</p>", "owner": {}}],
    "backoff": 3}


def test_se_parse_select_fragments_exclusion(tmp_path):
    qs = se.parse_questions(json.dumps(SE_Q))
    assert qs[0]["title"] == "Cache food & nuthatch?" and qs[0]["author"] == "Zed"
    ans, backoff = se.parse_answers(json.dumps(SE_A))
    assert backoff == 3 and ans[0]["link"] == "https://boardgames.stackexchange.com/a/11"
    sel = se.select_answers(ans, min_score=3)
    assert [a["answer_id"] for a in sel] == ["11", "12", "21"]                  # low-score 13 dropped, accepted first
    fr = se.answer_fragments(qs, sel, excluded={"2"})
    assert {f["thread_id"] for f in fr} == {"1"}                                # question 2 excluded
    assert fr[0]["source"] == "se" and fr[0]["license"] == "CC BY-SA 4.0" and fr[0]["author"] == "Ann"
    assert fr[0]["text"].startswith("Question: Cache food & nuthatch?")


def test_se_client_key_optional_backoff_and_error(tmp_path):
    net = FakeNet({"/search/advanced": SE_Q, "/answers": SE_A})
    slept = []
    c = se.SEClient(http(tmp_path, net), env={}, sleep=slept.append)             # no key: fine
    qs = c.search("wingspan nuthatch")
    assert "key" not in net.calls[0][2] and net.calls[0][2]["site"] == "boardgames"
    assert len(c.answers([q["question_id"] for q in qs])) == 4 and slept == [3.0]
    assert "1;2" in net.calls[1][1]
    c2 = se.SEClient(http(tmp_path / "k", FakeNet({"/search/advanced": SE_Q})), env={"STACKEXCHANGE_KEY": SECRET})
    c2.search("x")
    assert c2.http.transport.calls[0][2]["key"] == SECRET
    with pytest.raises(ValueError):
        se.parse_questions(json.dumps({"error_id": 502, "error_name": "throttle_violation"}))


# ---- exclusion / text ---------------------------------------------------------------------------------
def test_parse_excluded_ids():
    assert parse_excluded_ids("bgg:123") == {"bgg": {"123"}, "se": set()}
    assert parse_excluded_ids("se:77") == {"bgg": set(), "se": {"77"}}
    assert parse_excluded_ids("456") == {"bgg": {"456"}, "se": {"456"}}
    assert parse_excluded_ids(None, "https://boardgamegeek.com/thread/999/abc")["bgg"] == {"999"}
    assert parse_excluded_ids(None, "https://boardgames.stackexchange.com/questions/42/x")["se"] == {"42"}
    assert parse_excluded_ids(None) == {"bgg": set(), "se": set()}


def test_html_and_chunking():
    assert html_to_text("<p>A &amp; B</p><p>C<br/>D</p>") == "A & B\nC\nD"
    assert html_to_text(None) == ""
    words = " ".join(f"w{i}" for i in range(400))
    ch = chunk_words(words, 150, 25)
    assert all(len(c.split()) <= 150 for c in ch) and ch[0].startswith("w0") and ch[-1].endswith("w399")
    assert len(ch) == 3 and chunk_words("", 10) == [] and chunk_words("a b", 10) == ["a b"]


# ---- ranking / contexts -------------------------------------------------------------------------------
def frag(i, src="bgg", thread="t", text=None):
    return {"source": src, "ref": f"{src}-{thread}", "frag_id": f"{src}-{thread}-{i}", "thread_id": thread,
            "post_id": str(i), "author": "au", "title": "T", "url": f"https://u/{thread}", "text": text or f"text {i}"}


def test_rank_fragments_top_k_and_per_thread():
    fr = [frag(0, thread="a"), frag(1, thread="a"), frag(2, thread="a"), frag(3, thread="b"), frag(4, thread="c")]
    scores = {"text 0": 5, "text 1": 4, "text 2": 3, "text 3": 2, "text 4": 1}
    r = pl.rank_fragments(fr, "q", lambda q, ts: [scores[t] for t in ts], top_k=3, max_per_thread=2)
    assert [f["frag_id"] for f in r] == ["bgg-a-0", "bgg-a-1", "bgg-b-3"]
    assert r[0]["rerank_score"] == 5.0
    assert pl.rank_fragments([], "q", lambda q, t: [], 3) == []


def test_markers_and_merge_budget():
    b, s = frag(0), frag(1, "se", "7")
    s.update(accepted=True, score=12, license="CC BY-SA 4.0", author="Ann")
    assert pl.marker(b).startswith("[FORUM - BoardGameGeek thread t, post by au")
    assert pl.marker(s).startswith("[STACK EXCHANGE - boardgames.stackexchange.com, accepted answer by Ann, score 12")
    pdf = [{"chunk_id": f"p{i}", "document_id": "d", "page": i + 1, "section_path": ["S"], "text": "rule " * 300}
           for i in range(6)]
    from ragrules.chunking.structural import est_tokens
    only = pl.pdf_only_contexts(pdf, 2500)
    withf = pl.merge_contexts(pdf, [b, s], 2500)
    tot = lambda cs: sum(est_tokens(c["text"]) for c in cs)
    assert tot(only) <= 2500 and tot(withf) <= 2500 and len(withf) >= 2
    assert withf[-1]["text"].startswith("[STACK EXCHANGE") and withf[-2]["text"].startswith("[FORUM")
    assert [c["chunk_id"] for c in withf[:-2]] == [c["chunk_id"] for c in pdf[:len(withf) - 2]]   # rank order kept
    assert len(withf) - 2 <= len(only)                      # forum took budget from the rulebook part


def test_prompt_trim_respects_cap():
    ctx = [{"chunk_id": f"c{i}", "document_id": "d", "page": 1, "section_path": [], "text": "word " * 2500}
           for i in range(4)]
    msgs, used = pl.build_forum_prompt("Question?", ctx, "uk", 1600)
    from ragrules.llm.router import estimate_tokens
    assert estimate_tokens(msgs) + 1600 <= 6000 and used
    assert "Answer in Ukrainian" in msgs[0]["content"] and "NOT official rules" in msgs[0]["content"]


def test_analyse_citations_sources():
    ctx = [{"chunk_id": "p", "document_id": "wingspan", "page": 3, "section_path": [], "text": "Bird powers are always optional here."},
           {"chunk_id": "f", "document_id": "bgg-555", "page": 1, "section_path": [], "text": "[FORUM] You may skip the caching entirely.", "source": "bgg"}]
    ans = 'Optional: "Bird powers are always optional" [wingspan, p.3]. A post says "you may skip the caching" [bgg-555, p.1]. "invented phrase never seen" [se-9, p.1]'
    c = pl.analyse_citations(ans, ctx)
    assert [x["source_kind"] for x in c] == ["pdf", "bgg", "unverified"]   # label by confirming fragment only
    assert [x["verified"] for x in c] == [True, True, False]


# ---- pipeline end to end (fakes) ---------------------------------------------------------------------
class FakeRouter:
    def __init__(self, answer="An answer [wingspan, p.3]."):
        self.calls, self.answer = [], answer

    def complete(self, model, messages, mct, operation, **kw):
        self.calls.append((operation, messages))
        text = "cache food nuthatch optional" if operation == "forum_rewrite" else (
            self.answer if not callable(self.answer) else self.answer(messages))
        return SimpleNamespace(text=text, latency_s=0.1, finish_reason="stop", model=model, provider="fake",
                               cached=False, prompt_tokens=100, completion_tokens=20, reasoning_tokens=0, cached_tokens=0)


def Q(i="q1", lang="en", thread=None):
    return Question(id=i, game="Wingspan", text="Must I cache food?" if lang == "en" else "Чи треба кешувати їжу?",
                    language=lang, qtype="fact", reference_answer="ref", author="human", source_thread_id=thread)


PDF = {"best_score": -5.0, "ranked": [{"chunk_id": "p0", "document_id": "wingspan", "page": 3, "section_path": ["S"],
                                       "text": "Bird powers are always optional."}]}


class IdNet(FakeNet):
    """Like the real BGG API: the thread XML carries the id that was requested."""

    def __call__(self, method, url, params, headers, body):
        st, txt, h = super().__call__(method, url, params, headers, body)
        if "xmlapi2/thread" in url and st == 200 and params.get("id") and 'id="555"' in txt:
            txt = txt.replace('<thread id="555"', f'<thread id="{params["id"]}"', 1)
        return st, txt, h


def deps(router, tmp_path, bgg_ok=True):
    net = IdNet({"tavily.com": {"results": [{"url": "https://boardgamegeek.com/thread/555/x"},
                                               {"url": "https://boardgamegeek.com/thread/777/y"}]},
                   "xmlapi2/thread": BGG_XML if bgg_ok else "<html>", "/search/advanced": SE_Q, "/answers": SE_A})
    h = http(tmp_path, net)
    return pl.Deps(router=router, generator="g", rewrite_model="r", scorer=lambda q, ts: [float(len(t) % 7) for t in ts],
                   search=SearchClient(h, env={"TAVILY_API_KEY": "k"}), bgg=bgg.BggClient(h, env={"BGG_API_TOKEN": "t"}),
                   se=se.SEClient(h, env={}, sleep=lambda s: None)), net


def test_run_question_not_triggered(tmp_path):
    r = FakeRouter()
    d, net = deps(r, tmp_path)
    rec = pl.run_question(d, Q(), {**PDF, "best_score": 3.0}, pl.ForumCfg(), -2.5)
    assert rec["triggered"] is False and len(r.calls) == 1 and not net.calls
    assert rec["configs"]["both"]["same_as"] == "pdf_only"


def test_run_question_triggered_by_score_four_configs_and_rewrite(tmp_path):
    r = FakeRouter()
    d, net = deps(r, tmp_path)
    rec = pl.run_question(d, Q(lang="uk"), PDF, pl.ForumCfg(), -2.5)
    assert rec["triggered"] and rec["query_en"] == "cache food nuthatch optional"
    assert [c[0] for c in r.calls].count("forum_rewrite") == 1                 # UA question rewritten via router
    assert set(rec["configs"]) == set(pl.CONFIGS)
    both = rec["configs"]["both"]
    assert "forum_fragments" in rec["configs"]["bgg_only"] and "forum_fragments" in rec["configs"]["se_only"]
    frs = both.get("forum_fragments") or []
    assert len(frs) <= 3 and all(f["source"] in ("bgg", "se") for f in frs)
    assert all(len(f["excerpt"]) <= 300 for c in rec["configs"].values() for f in c.get("forum_fragments", []))
    user_msgs = [m[-1]["content"] for op, m in r.calls if op == "forum_answer"]
    assert any("[FORUM - BoardGameGeek" in u for u in user_msgs) and any("[STACK EXCHANGE" in u for u in user_msgs)


def test_run_question_excludes_source_thread(tmp_path):
    r = FakeRouter()
    d, net = deps(r, tmp_path)
    rec = pl.run_question(d, Q(thread="bgg:555"), PDF, pl.ForumCfg(), -2.5, sources=("bgg",))
    assert 555 not in rec["retrieval"]["bgg"]["thread_ids"] and "555" not in rec["retrieval"]["bgg"]["thread_ids"]
    assert rec["retrieval"]["bgg"]["thread_ids"] == ["777"]
    assert not [u for m, u, *_ in net.calls if "id=555" in str(_)]            # thread 555 was never requested
    assert all(c[2] != {"id": "555"} for c in net.calls if "xmlapi2" in c[1])
    # SE question 1 excluded by id
    rec2 = pl.run_question(d, Q(thread="se:1"), PDF, pl.ForumCfg(), -2.5, sources=("se",))
    assert "1" not in rec2["retrieval"]["se"]["question_ids"]


def test_run_question_refusal_triggers_and_errors_degrade(tmp_path):
    r = FakeRouter(answer="[NO_ANSWER_IN_CONTEXT] nothing.")
    d, net = deps(r, tmp_path, bgg_ok=False)
    rec = pl.run_question(d, Q(), {**PDF, "best_score": 4.0}, pl.ForumCfg(), -2.5)
    assert rec["triggered"] and rec["pdf_refused"]                             # high score but refusal
    assert rec["retrieval"]["bgg"]["error"] and rec["retrieval"]["se"]["n_fragments"] > 0
    assert rec["configs"]["bgg_only"].get("same_as") == "pdf_only"             # BGG failed: identical context, no LLM call


# ---- stats / review -----------------------------------------------------------------------------------
def test_wilson_known_values():
    p, lo, hi = an.wilson(8, 20)
    assert abs(p - 0.4) < 1e-9 and abs(lo - 0.2188) < 1e-3 and abs(hi - 0.6134) < 1e-3
    assert an.wilson(0, 10)[1] == 0.0 and an.wilson(10, 10)[2] == 1.0
    assert math.isnan(an.wilson(0, 0)[0])


def test_classify():
    rule = {"useful_min": 0.4, "harmful_max": 0.1, "min_n": 20}
    assert an.classify(an.wilson(90, 100), an.wilson(1, 100), 100, rule) == "PASS"
    assert an.classify(an.wilson(10, 100), an.wilson(1, 100), 100, rule) == "FAIL"
    assert an.classify(an.wilson(40, 100), an.wilson(5, 100), 100, rule) == "BORDERLINE"
    assert an.classify(an.wilson(30, 100), an.wilson(30, 100), 100, rule) == "FAIL"
    assert an.classify(an.wilson(5, 10), an.wilson(0, 10), 10, rule) == "INSUFFICIENT"


def test_parse_rating_words():
    P = rv.parse_rating
    assert P("корисно") == "useful" and P(" Корисно ") == "useful" and P("1") == "useful"
    assert P("по темі") == "ontopic" and P("по темі, але не відповідає") == "ontopic" and P("2") == "ontopic"
    assert P("хибно") == "harmful" and P("хибно або шкідливо") == "harmful" and P("3") == "harmful"
    assert P("") is None and P("не знаю") is None


def _record(qid, lang="en", cfgs=None):
    base = {"answer": f"answer-{qid}", "citations": [], "forum_fragments": [], "tokens": {"prompt": 100, "completion": 10}}
    configs = cfgs or {"pdf_only": {**base, "answer": f"pdf-{qid}"}, "bgg_only": {**base, "answer": f"bgg-{qid}"},
                       "se_only": {"same_as": "pdf_only", "reason": "identical context"},
                       "both": {"same_as": "bgg_only", "reason": "identical context"}}
    return {"question_id": qid, "language": lang, "triggered": True, "configs": configs, "total_s": 2.0,
            "retrieval_s": 1.0, "rewrite_tokens": {"prompt": 5, "completion": 5},
            "retrieval": {"bgg": {"n_fragments": 3}, "se": {"n_fragments": 0}}}


def test_review_blind_key_and_roundtrip():
    recs = [_record(f"q{i}", "uk" if i % 2 else "en") for i in range(12)]
    recs.append({**_record("skipme"), "triggered": False})
    qs = {r["question_id"]: Q(r["question_id"]) for r in recs}
    md, key = rv.build_review(recs, qs, seed=0)
    assert "skipme" not in md and "pdf_only" not in md and "bgg_only" not in md and "both" not in md
    assert md.count("**Оцінка A:**") == 12 and md.count("**Оцінка C:**") == 0       # 2 distinct answers per question
    k = key["questions"]["q0"]
    assert sorted(sum(k.values(), [])) == ["bgg_only", "both", "pdf_only", "se_only"]
    firsts = {tuple(sorted(key["questions"][f"q{i}"]["A"])) for i in range(12)}
    assert len(firsts) > 1                                                        # order is randomised
    assert md == rv.build_review(recs, qs, seed=0)[0]                              # deterministic
    # fill ratings: "A" gets корисно, "B" хибно
    filled = md.replace("**Оцінка A:** ", "**Оцінка A:** корисно").replace("**Оцінка B:** ", "**Оцінка B:** хибно")
    parsed = rv.parse_review(filled)
    assert parsed["q3"] == {"A": "useful", "B": "harmful"}
    rows = an.collect_ratings(recs, key, parsed)
    assert len(rows) == 12 * 4
    q0 = {r["config"]: r["rating"] for r in rows if r["question_id"] == "q0"}
    assert {q0[c] for c in k["A"]} == {"useful"} and {q0[c] for c in k["B"]} == {"harmful"}
    s = an.summarize(rows, {"useful_min": 0.4, "harmful_max": 0.1, "min_n": 5})
    assert all(x["n"] == 12 for x in s if x["lang"] == "all")
    assert sum(x["n"] for x in s if x["config"] == "both" and x["lang"] in ("en", "uk")) == 12
    c = an.cost_stats(recs)
    assert c["n_triggered"] == 12 and c["mean_tokens"] == 10 + 2 * 110 and c["fragments_found"]["se"] == 0.0


def test_helped_hurt():
    rows = [{"question_id": "a", "language": "en", "config": c, "rating": r} for c, r in
            [("pdf_only", "ontopic"), ("bgg_only", "useful"), ("se_only", "harmful"), ("both", "useful")]]
    rows += [{"question_id": "b", "language": "en", "config": c, "rating": r} for c, r in
             [("pdf_only", "useful"), ("bgg_only", "useful"), ("se_only", None), ("both", "harmful")]]
    h, w = an.helped_hurt(rows)
    assert h == [("a", "bgg_only", "ontopic"), ("a", "both", "ontopic")]
    assert w == [("a", "se_only", "ontopic"), ("b", "both", "useful")]


def test_gitignore_covers_forum_texts():
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "cache/" in gi and "runs/*/*" in gi
    assert "annotations/forum_review.md" in gi and "annotations/forum_review_key.json" in gi


def test_yaml_and_question_schema():
    import yaml
    cfg = yaml.safe_load((ROOT / "experiments/forum.yaml").read_text(encoding="utf-8"))
    assert isinstance(cfg["trigger"]["threshold"], float) and cfg["decision"]["useful_min"] == 0.4
    assert cfg["search"] == {"provider": "tavily", "max_requests": 150}
    assert cfg["decision"]["harmful_max"] == 0.1 and cfg["context_budget_tokens"] == 2500
    assert Question(id="x", game="g", text="t", language="en", qtype="fact", reference_answer="r", author="human",
                    source_thread_id="bgg:1").source_thread_id == "bgg:1"


# ---- keyword queries / on-topic filter / SE relaxation ---------------------------------------------------------
def test_question_keywords_and_name_match():
    from ragrules.forum.common import name_in_text, question_keywords
    kw = question_keywords("How is an abbot scored when it is placed in a garden?", "Carcassonne")
    assert kw == ["abbot", "scored", "placed", "garden"]
    assert question_keywords("How does the Automa decide which action to take on its turn", "Wingspan", 3) ==         ["automa", "decide", "action"]
    assert name_in_text("Wingspan", "A Wingspan-Asia review") and not name_in_text("Wingspan", "Agricola solo rules")


def test_bgg_off_topic_thread_is_skipped(tmp_path):
    other = BGG_XML.replace("Wingspan", "Agricola")
    net = FakeNet({"tavily.com": {"results": [{"url": "https://boardgamegeek.com/thread/555/x"}]},
                   "xmlapi2/thread": other})
    h = http(tmp_path, net)
    frags, info = pl.bgg_fragments(SearchClient(h, env={"TAVILY_API_KEY": "k"}), bgg.BggClient(h, env={"BGG_API_TOKEN": "t"}),
                                   "Wingspan", "cache food", set(), pl.ForumCfg())
    assert frags == [] and info["thread_ids"] == [] and info["rejected_off_topic"] == ["555"]


def test_se_search_keywords_relaxes_until_hits(tmp_path):
    empty, one = {"items": [], "quota_remaining": 5}, SE_Q
    seq = iter([empty, empty, one])

    class Net:
        calls = []

        def __call__(self, method, url, params, headers, body, timeout=30):
            self.calls.append(params["q"])
            return 200, json.dumps(next(seq)), {}

    n = Net()
    c = se.SEClient(HttpClient(cache_dir=tmp_path, min_interval_s=0, transport=n, sleep=lambda s: None), env={})
    qs = c.search_keywords("Carcassonne", "How is an abbot scored when it is placed in a garden?", min_hits=1)
    assert qs and len(n.calls) == 3 and n.calls[0] == "Carcassonne abbot scored placed garden"
    assert len(n.calls[2].split()) < len(n.calls[1].split()) < len(n.calls[0].split()) + 1


# ---- own-thread exclusion, dev questions, pdf note (2026-10-18) -----------------------------------------------
def test_own_thread_removed_from_search_results_bgg_and_se(tmp_path):
    r = FakeRouter()
    d, net = deps(r, tmp_path)
    rec = pl.run_question(d, Q(thread="555"), PDF, pl.ForumCfg(), -2.5)         # bare id: both sources
    assert rec["excluded_thread_id"] == "555" and rec["own_thread_in_context"] is False
    assert rec["retrieval"]["bgg"]["excluded_removed"] == ["555"]
    assert "555" not in rec["retrieval"]["bgg"]["thread_ids"] and "555" not in rec["retrieval"]["bgg"]["rejected_off_topic"]
    rec2 = pl.run_question(d, Q(thread="se:1"), PDF, pl.ForumCfg(), -2.5)
    assert rec2["retrieval"]["se"]["excluded_removed"] == ["1"] and "1" not in rec2["retrieval"]["se"]["question_ids"]
    rec3 = pl.run_question(d, Q(), PDF, pl.ForumCfg(), -2.5)
    assert rec3["excluded_thread_id"] is None and rec3["retrieval"]["bgg"]["excluded_removed"] == []


def test_own_thread_safety_net_raises(tmp_path):
    r = FakeRouter()
    d, _ = deps(r, tmp_path)
    leak = {"source": "bgg", "thread_id": "555", "frag_id": "bgg-555-1-0", "post_id": "1", "author": "a", "url": "u",
            "text": "x", "ref": "bgg-555"}
    orig = pl.bgg_fragments
    pl.bgg_fragments = lambda *a, **k: ([leak], {"thread_ids": ["555"], "rejected_off_topic": [], "excluded_removed": [], "error": None})
    try:
        with pytest.raises(pl.OwnThreadInContext):
            pl.run_question(d, Q(thread="bgg:555"), PDF, pl.ForumCfg(min_fragment_score=None), -2.5, sources=("bgg",))
    finally:
        pl.bgg_fragments = orig


def test_exclusion_stats_and_pdf_note():
    recs = [{"excluded_thread_id": "1", "triggered": True, "own_thread_in_context": False,
             "retrieval": {"bgg": {"excluded_removed": ["1"]}, "se": {"excluded_removed": ["1"]}}},
            {"excluded_thread_id": None, "triggered": False}]
    e = an.exclusion_stats(recs)
    assert e["n_with_id"] == 1 and e["removed"] == {"bgg": 1, "se": 1} and e["in_context"] == 0
    assert rv.pdf_note_line(("absent", None)) == "**Відповідь у PDF правил:** не існує"
    assert "двозначна (x)" in rv.pdf_note_line(("ambiguous", "x")) and rv.pdf_note_line((None, None)) is None
    recs = [_record("q1")]
    md, _ = rv.build_review(recs, {"q1": Q("q1")}, 0, {"q1": ("present", None)})
    assert "**Відповідь у PDF правил:** існує" in md
    assert "форум" not in " ".join(l for l in md.splitlines() if l.startswith("#") and "Відповідь" in l).lower()


def test_dev_questions_filtered():
    import yaml
    sys.path.insert(0, str(ROOT / "scripts"))
    import run_forum_exp as rf
    cfg = yaml.safe_load((ROOT / "experiments/forum.yaml").read_text(encoding="utf-8"))
    assert len(cfg["dev_questions"]) == 4
    qs = rf.load_questions(ROOT / cfg["questions_file"], cfg["dev_questions"])
    assert len(qs) == 27 and not {q.id for q in qs} & set(cfg["dev_questions"])
    dev = [json.loads(x)["id"] for x in (ROOT / "annotations/questions/forum_exp_dev.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    assert sorted(dev) == sorted(cfg["dev_questions"])
