"""Two-step writer prototype (qa/writer.py): evidence JSON parsing, token limiting, markers, step functions with a stub router."""
import json

from ragrules.llm.router import LLMResponse, estimate_tokens
from rulesapp.qa import writer as w
from rulesapp.qa.retrieval import RetrievedChunk

TEXT = "Each player takes three cards from the deck and puts them in front of them before the first round starts."
CH = [RetrievedChunk("d:0", "d", [3], "S", TEXT + " " + "Filler sentence about nothing at all. " * 5, 1.0, 50)]


def reply(facts, **kw):
    return json.dumps({"facts": facts, "concepts": [{"term": "deck", "role": "where cards come from"}],
                       "background": [], "missing": "", **kw})


GOOD = {"fact": "Take three cards.", "doc": "d", "page": 3, "quote": TEXT}


class Stub:
    def __init__(self, texts):
        self.texts, self.calls = list(texts), []

    def complete(self, model, messages, mct, operation, **kw):
        self.calls.append((model, messages, mct, operation, kw))
        return LLMResponse(text=self.texts.pop(0), model=model, provider="x", prompt_tokens=10, completion_tokens=5,
                           latency_s=0.1, finish_reason="stop")


def test_parse_evidence_ok_and_caps():
    facts = [{"fact": f"f{i}", "doc": "d", "page": 1, "quote": f"quote number {i} with enough words in it"} for i in range(30)]
    ev = w.parse_evidence(reply(facts))
    assert len(ev.facts) == w.MAX_FACTS and [f.id for f in ev.facts][:3] == [1, 2, 3] and not ev.parse_error


def test_parse_evidence_malformed_and_truncated():
    assert w.parse_evidence("no json").parse_error
    ev = w.parse_evidence(reply([GOOD, {"fact": "", "quote": "x"}, {"fact": "dup", "quote": TEXT}]))
    assert len(ev.facts) == 1 and ev.notes["dropped_malformed"] == 2
    cut = reply([GOOD])[:-30]                       # cut off by the token limit
    assert w.parse_evidence(cut).facts or w.parse_evidence(cut).parse_error


def test_verify_drops_invented_quotes():
    ev = w.parse_evidence(reply([GOOD, {"fact": "x", "doc": "d", "page": 3,
                                        "quote": "Players discard every single card they hold at the end of the game now"}]))
    ev = w.verify_facts(ev, CH)
    assert [f.id for f in ev.facts] == [1] and ev.facts[0].verified is True and ev.notes["dropped_unverified"] == 1


def test_render_evidence_token_limit():
    facts = [{"fact": "Fact " + "word " * 30, "doc": "d", "page": 1, "quote": "quote " * 40 + str(i)} for i in range(14)]
    ev = w.parse_evidence(reply(facts, background=["a " * 40] * 3))
    text, info = w.render_evidence(ev, 600)
    assert estimate_tokens([{"role": "user", "content": text}]) - 6 <= 600 and info["trimmed"] and 1 <= info["facts"] < 14
    full, i2 = w.render_evidence(ev, 100000)
    assert not i2["trimmed"] and "[14]" in full


def test_writer_messages_fit_cap_6000():
    facts = [{"fact": "Fact " + "word " * 30, "doc": "d", "page": 1, "quote": "quote " * 45 + str(i)} for i in range(14)]
    ev = w.parse_evidence(reply(facts))
    msgs, info = w.writer_messages("Як почати гру?", ev, "uk", 6000)
    assert info["request_tokens"] + w.WRITER_COMPLETION <= 6000 and info["tokens"] <= w.EVIDENCE_COMPLETION


def test_apply_markers():
    ev = w.parse_evidence(reply([GOOD, {"fact": "b", "doc": "d", "page": 3, "quote": "second quote with many words in it ok"}]))
    t, order, bad = w.apply_markers("Візьміть карти [2]. Потім грайте [1][2] ще [1, 7] і [1-2].", ev)
    assert t == "Візьміть карти. Потім грайте ще і." and order == [2, 1] and bad == 1


def test_steps_with_stub_router():
    r = Stub([reply([GOOD]), json.dumps({"answer": "Кожен гравець бере три карти з колоди [1]. Потім починається перший раунд."})])
    ev, resp = w.evidence_step(r, "gem", "Rule excerpts:\n\n[doc=d page=3] " + TEXT + "\n\nQuestion: q", CH)
    assert r.calls[0][2] == w.EVIDENCE_COMPLETION and ev.facts and ev.facts[0].verified
    out, resp2, info = w.writer_step(r, "oss", "Як почати?", ev, "uk", CH, cap=6000, reasoning_effort="low")
    assert r.calls[1][4]["reasoning_effort"] == "low" and r.calls[1][2] == w.WRITER_COMPLETION
    assert "[" not in out["answer"] and out["markers_used"] == [1] and out["citations"][0].verified is True
    assert not out["parse_failed"] and out["truncation_signals"] == []


def test_writer_parse_failure_is_flagged():
    ev = w.verify_facts(w.parse_evidence(reply([GOOD])), CH)
    out = w.finalize("not json at all", "stop", ev, CH, "q", "uk")
    assert out["parse_failed"] and out["citations"] == []


def test_empty_facts_with_missing_is_valid_evidence():
    ev = w.parse_evidence(json.dumps({"facts": [], "concepts": [], "background": [], "missing": "The rules do not say."}))
    assert not ev.parse_error and ev.facts == []
    text, info = w.render_evidence(w.verify_facts(ev, CH), 500)
    assert "do not state" in text and w.parse_evidence(json.dumps({"facts": []})).parse_error
