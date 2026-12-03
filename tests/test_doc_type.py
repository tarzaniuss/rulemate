import json
import pathlib
import sys

import pytest

from ragrules.corpus import doc_type as dt
from ragrules.llm import Router
from ragrules.llm.router import TransportResult

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGES = ["Dominion: Intrigue. The two games can be played with the basic game or on their own. Setup the cards.",
         "Second page text about gardens and trading."]
DOC = {"id": "dominion-intrigue", "title": "Dominion Intrigue Rulebook"}


class Fake:
    """Transport answering by operation keyword in the system prompt."""

    def __init__(self, s1, s2, s3=None):
        self.s1, self.s2, self.s3, self.calls = s1, s2, s3, []

    def __call__(self, provider, model, messages, mct, temperature, effort, rf):
        self.calls.append((messages, mct))
        sysm = messages[0]["content"]
        if "Check a classification" in sysm:
            txt = self.s2
        elif "Pick which candidate" in sysm:
            txt = self.s3
        else:
            txt = self.s1
        return TransportResult(text=txt, prompt_tokens=100, completion_tokens=20)


_N = [0]


def mk(tmp_path, fake):
    _N[0] += 1
    return Router(cache_dir=str(tmp_path / f"c{_N[0]}"), ledger_path=str(tmp_path / "l.jsonl"), transport=fake)


def js(**k):
    return json.dumps(k)


def search_none(q):
    return []


def search_catan(q):
    from ragrules.corpus.api import GameEntry
    return [GameEntry("catan-seafarers", "Catan: Seafarers", None, "en"),
            GameEntry("catan", "Catan Rulebook", None, "en")]


def test_json_parsing_fenced():
    assert dt._json_obj('```json\n{"kind": "expansion"}\n```') == {"kind": "expansion"}
    assert dt._json_obj('Sure: {"a": 1} done') == {"a": 1}
    assert dt._json_obj("nope") is None
    assert dt.norm_kind("Standalone-Compatible") == "standalone_compatible"
    assert dt.norm_kind("game") is None


def test_second_check_changes_kind(tmp_path):
    s1 = "```json\n" + js(kind="expansion", base_game="Dominion",
                          evidence={"page": 1, "quote": "can be played with the basic game or on their own"}) + "\n```"
    s2 = js(supports=False, reason="also playable alone", corrected_kind="standalone_compatible")
    fake = Fake(s1, s2)
    r = dt.classify_document(DOC, PAGES, mk(tmp_path, fake), "openai/gpt-oss-120b", search_fn=search_none,
                             known_ids=["dominion"], cache_dir=tmp_path / "api")
    assert r["kind"] == "expansion" and r["final_kind"] == "standalone_compatible"
    assert r["evidence_not_found"] is False and r["evidence"]["page"] == 1
    assert r["base_document_id"] == "dominion"
    assert r["usage"]["calls"] == 2


def test_check_supports_keeps_kind(tmp_path):
    s1 = js(kind="standalone", base_game=None, evidence={"page": 1, "quote": "Setup the cards"})
    s2 = js(supports=True, reason="ok", corrected_kind="expansion")  # ignored when supports
    r = dt.classify_document(DOC, PAGES, mk(tmp_path, Fake(s1, s2)), "m" if False else "openai/gpt-oss-120b",
                             search_fn=search_none, cache_dir=tmp_path / "api")
    assert r["final_kind"] == "standalone" and r["base_match"] is None


def test_quote_not_in_text(tmp_path):
    s1 = js(kind="expansion", base_game="Dominion", evidence={"page": 1, "quote": "completely invented sentence about dragons flying"})
    s2 = js(supports=True, reason="", corrected_kind=None)
    r = dt.classify_document(DOC, PAGES, mk(tmp_path, Fake(s1, s2)), "openai/gpt-oss-120b",
                             search_fn=search_none, known_ids=["dominion"], cache_dir=tmp_path / "api")
    assert r["evidence_not_found"] is True


def test_invalid_step1(tmp_path):
    r = dt.classify_document(DOC, PAGES, mk(tmp_path, Fake("garbage", "{}")), "openai/gpt-oss-120b",
                             search_fn=search_none, cache_dir=tmp_path / "api")
    assert r["error"] and r["final_kind"] is None


def test_aliases_and_match(tmp_path):
    u = dt.Usage()
    r = mk(tmp_path, Fake("{}", "{}"))
    m, _ = dt.match_base("The Settlers of Catan", "catan-seafarers", r, "openai/gpt-oss-120b", u,
                         search_fn=search_catan, cache_dir=tmp_path / "a1")
    assert m["api_id"] == "catan" and u.calls == 0
    # Babel alias resolved through known ids, no network
    m, _ = dt.match_base("Babel", "7-wonders-babel-mimrod-goodie", r, "openai/gpt-oss-120b", u,
                         search_fn=search_none, known_ids=["7-wonders-babel"], cache_dir=tmp_path / "a2")
    assert m["api_id"] == "7-wonders-babel"
    # title match ignores "Rulebook"
    m, _ = dt.match_base("Catan", "x", r, "openai/gpt-oss-120b", u, search_fn=search_catan, cache_dir=tmp_path / "a3")
    assert m["api_id"] == "catan"


def test_llm_candidate_choice_and_unsure(tmp_path):
    from ragrules.corpus.api import GameEntry

    def search(q):
        return [GameEntry("alpha-game", "Alpha Game 2", None, "en"), GameEntry("beta", "Beta", None, "en")]

    u = dt.Usage()
    m, _ = dt.match_base("Alpha", "doc", mk(tmp_path, Fake("{}", "{}", js(choice=0, confident=True))),
                         "openai/gpt-oss-120b", u, search_fn=search, cache_dir=tmp_path / "b1")
    assert m["api_id"] == "alpha-game" and m["how"] == "llm" and u.calls == 1
    m, why = dt.match_base("Alpha", "doc", mk(tmp_path, Fake("{}", "{}", js(choice=0, confident=False))),
                           "openai/gpt-oss-120b", dt.Usage(), search_fn=search, cache_dir=tmp_path / "b1")
    assert m is None and "not confident" in why
    m, why = dt.match_base("Alpha", "doc", mk(tmp_path, Fake("{}", "{}", js(choice=None))),
                           "openai/gpt-oss-120b", dt.Usage(), search_fn=search, cache_dir=tmp_path / "b1")
    assert m is None


def test_api_failure_is_not_fatal(tmp_path):
    def boom(q):
        raise RuntimeError("offline")

    m, why = dt.match_base("Zork", "doc", mk(tmp_path, Fake("{}", "{}")), "openai/gpt-oss-120b", dt.Usage(),
                           search_fn=boom, cache_dir=tmp_path / "c1")
    assert m is None and "offline" in why


def test_request_size_within_limit(tmp_path):
    big = ["word " * 20000]
    fake = Fake(js(kind="standalone", base_game=None, evidence={"page": 1, "quote": "word word word"}),
                js(supports=True, reason="", corrected_kind=None))
    r = dt.classify_document(DOC, big, mk(tmp_path, fake), "openai/gpt-oss-120b", cache_dir=tmp_path / "api")
    assert r["final_kind"] == "standalone"
    for msgs, mct in fake.calls:
        from ragrules.llm.router import estimate_tokens
        assert estimate_tokens(msgs) + mct <= 6000


@pytest.mark.skipif(not (ROOT / "data/registry.jsonl").exists(), reason="needs the local corpus (data/, not in git)")
def test_resume_skips_done(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import run_doctype as rd

    truth = rd.load_truth(ROOT / "experiments/doctype_truth.yaml")
    assert len(truth) == 20
    assert sum(t["kind"] == "standalone_compatible" for t in truth) == 1
    calls = []

    def fake_classify(doc, pages, router, model, **kw):
        calls.append(doc["id"])
        return {"document_id": doc["id"], "kind": "standalone", "final_kind": "standalone", "evidence_not_found": False,
                "usage": {"prompt": 1, "completion": 1, "reasoning": 0, "calls": 2, "latency_s": 0.1, "models": ["m"]}}

    monkeypatch.setattr(rd.dt, "classify_document", fake_classify)
    monkeypatch.setattr(rd, "first_pages", lambda p, n=3: ["x"])
    out = tmp_path / "run"
    monkeypatch.chdir(tmp_path)
    assert rd.main(["--out", str(out), "--tables-dir", str(tmp_path / "t"), "--model", "openai/gpt-oss-20b"]) == 0
    assert len(calls) == 20
    calls.clear()
    assert rd.main(["--out", str(out), "--tables-dir", str(tmp_path / "t"), "--model", "openai/gpt-oss-20b"]) == 0
    assert calls == []
    assert (out / "summary.md").exists() and len((out / "results.jsonl").read_text().splitlines()) == 20
