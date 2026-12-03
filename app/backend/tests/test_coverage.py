"""Coverage step of generation.answer (hidden inventory, code check, ONE repair call). Fake transports, no network."""
import json

from limits_support import limits_with_caps
from ragrules.llm.router import Router, TransportResult, estimate_tokens
from rulesapp.deps import LIMITS_SYSTEM
from rulesapp.qa import coverage as cov
from rulesapp.qa import generation as g
from rulesapp.qa.retrieval import RetrievedChunk

SETUP = ("A. Each player receives a player mat and 8 action cubes of one color.\n"
         "B. Keep up to 5 bird cards and discard the others.\n"
         "C. Randomly select the first player and give them the first-player token.")
CH = [RetrievedChunk("s1", "wingspan", [2], "Setup", SETUP, 1.0, 80)]
Q1 = "Each player receives a player mat and 8 action cubes of one color."
Q2 = "Keep up to 5 bird cards and discard the others."
Q3 = "Randomly select the first player and give them the first-player token."


def cite(q):
    return {"doc": "wingspan", "page": 2, "quote": q, "quote_translation": None}


def body(answer, quotes, inventory=None, refusal=False):
    d = {"answer": answer, "refusal": refusal, "citations": [cite(q) for q in quotes], "terms": []}
    if inventory is not None:
        d = {"inventory": inventory, **d}
    return d


FIRST = body("1. Each player takes a player mat and 8 action cubes.\n2. Keep up to 5 bird cards and discard the rest.",
             [Q1, Q2], ["player mat and 8 action cubes [wingspan, 2]", "keep up to 5 bird cards [wingspan, 2]",
                        "select the first player and give them the first-player token [wingspan, 2]"])
FULL = body("1. Each player takes a player mat and 8 action cubes.\n2. Keep up to 5 bird cards and discard the rest.\n"
            "3. Randomly select the first player and give them the first-player token.", [Q1, Q2, Q3],
            ["player mat and 8 action cubes", "keep up to 5 bird cards", "select the first player first-player token"])


def router(tmp_path, outs, seen=None, **kw):
    it = iter(outs)

    def tr(provider, model, messages, mct, *a):
        if seen is not None:
            seen.append((model, messages, mct))
        o = next(it)
        return TransportResult(text=json.dumps(o, ensure_ascii=False), prompt_tokens=100, completion_tokens=50)

    return Router(kw.get("limits", LIMITS_SYSTEM), tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr,
                  clock=lambda: 0.0, sleep=lambda s: None, mode="system")


def run(tmp_path, outs, seen=None, **kw):
    sequence = kw.pop("sequence", True)
    return g.answer(router(tmp_path, outs, seen, **{k: kw.pop(k) for k in ("limits",) if k in kw}), "How do I set up?",
                    CH, "en", sequence=sequence, step_chunk_ids=["s1"], **kw)


def test_missing_item_triggers_exactly_one_repair(tmp_path):
    seen = []
    res = run(tmp_path, [FIRST, FULL], seen, embed=lambda t: [[1.0, 0.0]] * len(t))
    assert len(seen) == 2
    assert res.coverage["repaired"] is True and res.coverage["repair_calls"] == 1 and res.coverage["missing_n"] >= 1
    assert res.coverage["inventory_n"] == 3 and "first-player token" in res.answer and len(res.citations) == 3
    assert [m["role"] for m in seen[1][1][-2:]] == ["assistant", "user"]       # original request + first JSON + instruction
    assert "first-player token" in seen[1][1][-1]["content"] and res.prompt_version.endswith("+cov1")
    assert res.inventory[0].startswith("player mat")                              # kept for diagnostics, not in the answer
    assert "player mat and 8 action cubes [" not in res.answer


def test_no_repair_when_complete(tmp_path):
    seen = []
    res = run(tmp_path, [FULL, FULL], seen)
    assert len(seen) == 1 and res.coverage["missing_n"] == 0 and res.coverage["repaired"] is False
    assert res.coverage["inventory_n"] == 3


def test_repair_rejected_when_it_loses_citations(tmp_path):
    worse = dict(FULL, citations=[cite(Q3)])                       # adds the item but drops two citations
    res = run(tmp_path, [FIRST, worse], embed=lambda t: [[1.0, 0.0]] * len(t))
    assert res.coverage["repaired"] is False and res.coverage["rejected"] == "citations_lost"
    assert res.answer == FIRST["answer"] and len(res.citations) == 2


def test_repair_rejected_when_it_does_not_help_or_breaks(tmp_path):
    res = run(tmp_path, [FIRST, FIRST], embed=lambda t: [[1.0, 0.0]] * len(t))
    assert res.coverage["rejected"] == "no_gain" and res.answer == FIRST["answer"]
    bad = dict(FULL, citations=[cite(Q1), cite(Q2), cite("Players must immediately reveal all of their hidden cards now")])
    (tmp_path / 'b').mkdir()
    res = run(tmp_path / 'b', [FIRST, bad], embed=lambda t: [[1.0, 0.0]] * len(t))
    assert res.coverage["rejected"] == "citations_lost" and res.answer == FIRST["answer"]


def test_no_repair_for_specific_and_term_questions(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "COVERAGE_ALL", False)
    seen = []
    res = run(tmp_path, [FIRST, FULL], seen, sequence=False)       # specific question: one call, no inventory asked
    assert len(seen) == 1 and res.coverage is None and "15. INVENTORY" not in seen[0][1][0]["content"]
    assert res.prompt_version == "app-answer-v14"
    seen.clear()
    (tmp_path / 'b').mkdir()
    res = run(tmp_path / 'b', [FIRST, FULL], seen, mode="term")
    assert len(seen) == 1 and res.coverage is None


def test_flag_off_is_the_old_behaviour(tmp_path):
    seen = []
    res = run(tmp_path, [FIRST, FULL], seen, coverage=False)
    assert len(seen) == 1 and res.coverage is None and "INVENTORY" not in seen[0][1][0]["content"]
    assert res.prompt_version == "app-answer-v14"


def test_general_questions_use_inventory_without_steps(tmp_path):
    inv = body("Short overview.", [Q1], ["goal of the game with twelve rounds", "end of the game when cards run out"])
    seen = []
    res = run(tmp_path, [inv, inv], seen, sequence=False, mode="general")
    assert "15. INVENTORY" in seen[0][1][0]["content"]
    assert res.coverage["inventory_n"] == 2 and res.coverage["steps_n"] == 0
    assert res.coverage["missing_n"] == 2 and len(seen) == 2 and res.coverage["rejected"] == "no_gain"


def test_repair_respects_the_model_cap(tmp_path):
    big = [RetrievedChunk("s1", "wingspan", [2], "Setup", SETUP + "\n" + "filler words " * 1300, 1.0, 80)]
    seen = []
    r = router(tmp_path, [FIRST, FULL], seen)
    res = g.answer(r, "How do I set up?", big, "en", sequence=True, step_chunk_ids=["s1"])
    for model, msgs, mct in seen:
        assert estimate_tokens(msgs) + mct <= 16000
    assert len(seen) in (1, 2) and res.coverage["missing_n"] >= 1
    if len(seen) == 2:
        assert seen[1][2] >= g.REPAIR_MIN_COMPLETION
    else:
        assert res.coverage["skipped"] == "no_room"


def test_small_cap_model_gets_no_inventory(tmp_path):
    lim = limits_with_caps(tmp_path, all_caps=6000)
    seen = []
    res = run(tmp_path, [FIRST, FULL], seen, limits=lim)
    assert "15. INVENTORY" not in seen[0][1][0]["content"] and res.prompt_version == "app-answer-v14"
    assert estimate_tokens(seen[0][1]) + seen[0][2] <= 6000


def test_unit_inventory_parse_and_steps():
    raw = json.dumps({"inventory": ["a b [x, 2]", {"item": "c d"}, 5, ""], "answer": "x"})
    assert cov.parse_inventory(raw) == ["a b [x, 2]", "c d", "5"]
    assert cov.parse_inventory("not json") == [] and cov.parse_inventory('{"answer": "x"}') == []
    assert cov.clean_item("keep 5 cards [wingspan, 2]") == "keep 5 cards"
    steps = cov.steps_of(SETUP)
    assert len(steps) == 3 and steps[2].startswith("C. Randomly select")
    assert cov.in_answer("гравець бере 8 кубиків дій", "Кожен гравець бере 8 кубиків дій.")
    assert not cov.in_answer("перший гравець отримує жетон", "Кожен гравець бере 8 кубиків дій.")
    assert cov.in_citations(steps[1], [Q2]) and not cov.in_citations(steps[2], [Q2])


def test_inventory_labels_are_stripped_from_the_answer():
    assert g.strip_internal_refs("Take the mat [wingspan 2]. Then play [ark-nova, 3] now [doc=a page=2].") == \
        "Take the mat. Then play now."
    assert g.strip_internal_refs("Use [A] and [2] cards.") == "Use [A] and [2] cards."


def test_repair_rejected_when_it_removes_content(tmp_path):
    short = dict(FULL, answer="3. Randomly select the first player and give them the first-player token.")
    res = run(tmp_path, [FIRST, short], embed=lambda t: [[1.0, 0.0]] * len(t))
    assert res.coverage["rejected"] == "content_removed" and res.answer == FIRST["answer"]


# ---------------------------------------------------------------- COVERAGE_ALL: every answer mode, narrow inventory
import zlib

import numpy as np


def bow(texts):
    """Deterministic bag-of-words embedding (hash of the lowercase words): similar wording -> high cosine."""
    out = []
    for t in texts:
        v = np.zeros(256, dtype=np.float32)
        for w in __import__("re").findall(r"[a-z]+", t.lower()):
            v[zlib.crc32(w.encode()) % 256] += 1
        out.append(v.tolist())
    return out


import pytest


@pytest.fixture
def all_modes(monkeypatch):
    monkeypatch.setattr(g, "COVERAGE_ALL", True)


def test_default_is_off_until_the_acceptance_passes():
    assert g.COVERAGE_ALL is False and not g.coverage_active(16000, None, False)


def test_eligibility_matrix(monkeypatch):
    monkeypatch.setattr(g, "COVERAGE_ALL", True)
    big = 16000
    assert g.coverage_active(big, None, False) and g.coverage_active(big, "general", False) and g.coverage_active(big, None, True)
    assert not g.coverage_active(big, "term", False) and not g.coverage_active(big, "terms", True)
    assert not g.coverage_active(6000, None, False)                          # small completion: no room for the inventory
    assert not g.coverage_active(big, None, False, flag=False)
    monkeypatch.setattr(g, "COVERAGE_ALL", False)
    assert not g.coverage_active(big, None, False) and g.coverage_active(big, "general", False) and g.coverage_active(big, None, True)


def test_specific_question_gets_the_narrow_inventory(tmp_path, all_modes):
    seen = []
    complete = body("Each player gets a player mat and 8 action cubes.", [Q1], ["player mat and 8 action cubes [wingspan, 2]"])
    res = run(tmp_path, [complete], seen, sequence=False, embed=bow)
    sysmsg = seen[0][1][0]["content"]
    assert len(seen) == 1 and "15. INVENTORY" in sysmsg and "Do NOT list facts the question does not ask for" in sysmsg
    assert res.prompt_version.endswith("+cov2") and res.answer == complete["answer"]          # narrow question: answer untouched
    assert res.coverage["missing_n"] == 0 and res.coverage["action"] == "none" and len(res.citations) == 1
    assert "[wingspan" not in res.answer


def test_narrow_repair_instruction_says_compact():
    it = cov.Item("first player gets the token", "inventory")
    assert "compact" in cov.repair_instruction([it], "English", narrow=True)
    assert "compact" not in cov.repair_instruction([it], "English")


def test_rejected_repair_appends_the_missing_item_with_a_verified_citation(tmp_path, all_modes):
    worse = dict(FULL, citations=[cite(Q3)])                                   # repair loses two citations -> rejected
    res = run(tmp_path, [FIRST, worse], sequence=False, embed=bow, no_translate_docs={"wingspan"})
    c = res.coverage
    assert c["rejected"] == "citations_lost" and c["repaired"] is False and c["action"] == "appended" and c["appended_n"] == 1
    assert res.answer.startswith(FIRST["answer"]) and res.answer.rstrip().endswith("first-player token.")
    assert len(res.citations) == 3 and all(x.verified for x in res.citations)
    assert any(x.quote.endswith("first-player token.") for x in res.citations)


def test_append_needs_a_verified_quote(tmp_path, all_modes):
    inv = ["player mat and 8 action cubes [wingspan, 2]", "the winner is the player with the most gold coins [wingspan, 9]"]
    first = body("Each player gets a player mat and 8 action cubes.", [Q1], inv)
    res = run(tmp_path, [first, dict(first, citations=[])], sequence=False, embed=bow)
    assert res.coverage["action"] == "kept" and res.answer == first["answer"] and len(res.citations) == 1


def test_append_skips_what_the_answer_already_says(tmp_path, all_modes):
    # the check flags the item (different wording) but the answer sentence is semantically the same (cosine 1.0 here)
    first = body("Randomly choose who starts: that player takes the first-player token.", [Q3],
                 ["select the first player and give them the first-player token [wingspan, 2]"])
    res = run(tmp_path, [first, first], sequence=False, embed=lambda t: [[1.0, 0.0]] * len(t))
    assert res.answer == first["answer"] and res.coverage["action"] in ("none", "kept")


def test_repair_failure_after_removal_keeps_first_answer_and_appends(tmp_path, all_modes):
    short = dict(FULL, answer="3. Randomly select the first player and give them the first-player token.")
    res = run(tmp_path, [FIRST, short], sequence=False, embed=bow, no_translate_docs={"wingspan"})
    assert res.coverage["rejected"] == "content_removed" and res.coverage["action"] == "appended"
    assert res.answer.startswith(FIRST["answer"])


def test_appended_item_in_the_wrong_language_is_not_added(tmp_path, all_modes):
    ukr = "Кожен гравець отримує планшет і 8 кубиків дій."
    inv = ["player mat and 8 action cubes [wingspan, 2]", "Randomly select the first player and give them the first-player token. [wingspan, 2]"]
    first = body(ukr, [Q1], inv)
    r = router(tmp_path, [first, dict(first, citations=[])])
    res = g.answer(r, "Як почати?", CH, "uk", sequence=False, embed=bow)
    assert res.coverage["action"] == "kept" and res.answer == ukr
