"""Truncation quality gate: no-LLM signals (qa/truncation.py) + retry / fallback in generation.answer."""
import json

from ragrules.llm.router import Router, TransportResult
from rulesapp.deps import LIMITS_SYSTEM
from rulesapp.qa import generation as g
from rulesapp.qa import truncation as tr
from rulesapp.qa.retrieval import RetrievedChunk

OK_LIST = "Підготовка:\n1. Виберіть колір і візьміть 5 поселень.\n2. Розмістіть дороги.\n3. Киньте кубики."
CUT_MID = "Підготовка:\n1. Виберіть колір і візьміть свої 5 поселень, 4 міста та\n2. Розмістіть дороги.\n3. Киньте кубики."


def test_complete_answers_have_no_signals():
    assert tr.signals(OK_LIST) == []
    assert tr.signals("Гравець бере карту.") == []
    assert tr.signals("1. Візьміть карту\n2. Киньте кубики\n3. Передайте хід") == []        # v12 style: no stops at all
    assert tr.signals("Відповідь: **так**, ліміт 7 карт (у руці).") == []


def test_cut_answers_are_detected():
    assert "open_item" in tr.signals(CUT_MID)                            # the qd_catan_02 shape
    assert "ends_open" in tr.signals("1. Візьміть 5 поселень, 4 міста та")
    assert "ends_open" in tr.signals("Гравець бере карту і")
    assert "unbalanced_bold" in tr.signals("Це **важливе правило.")
    assert "unbalanced_brackets" in tr.signals("Гравець бере карту (settlement.")
    assert "last_item_unfinished" in tr.signals("1. Візьміть карту.\n2. Киньте кубики.\n3. Передайте хід гравцю ліворуч")
    assert "no_final_stop" in tr.signals("Гравець бере карту з колоди і кладе її перед собою на стіл")
    assert tr.signals("Гравець бере карту.", "length") == ["finish_length"]


CH = [RetrievedChunk("s1", "catan", [2], "Setup", "First, assemble the frame as shown. Second, place the 19 terrain hexes.", 1.0, 20)]
Q = "assemble the frame as shown"


def _router(tmp_path, replies, seen):
    it = iter(replies)

    def tr_(provider, model, messages, mct, *a):
        seen.append((model, messages))
        text, fin = next(it)
        return TransportResult(text=json.dumps({"answer": text, "refusal": False, "terms": [],
                                                "citations": [{"doc": "catan", "page": 2, "quote": Q, "quote_translation": None}]},
                                               ensure_ascii=False), prompt_tokens=10, completion_tokens=10, finish_reason=fin)

    return Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr_, clock=lambda: 0.0,
                  sleep=lambda s: None, mode="system")


def _ask(tmp_path, replies):
    seen = []
    return g.answer(_router(tmp_path, replies, seen), "Як почати гру?", CH, "uk", coverage=False), seen


def test_complete_answer_one_call(tmp_path):
    res, seen = _ask(tmp_path, [(OK_LIST, "stop")])
    assert res.truncation == "ok" and res.truncation_signals == [] and len(seen) == 1


def test_cut_answer_retried_once_with_finish_note(tmp_path):
    res, seen = _ask(tmp_path, [(CUT_MID, "stop"), (OK_LIST, "stop")])
    assert res.truncation == "retried" and res.answer == OK_LIST and len(seen) == 2
    assert "cut off" in seen[1][1][-1]["content"] and seen[1][0] == seen[0][0]
    assert res.truncation_signals == ["open_item"]


def test_finish_reason_length_is_enough(tmp_path):
    res, seen = _ask(tmp_path, [(OK_LIST, "length"), (OK_LIST, "stop")])
    assert res.truncation == "retried" and len(seen) == 2


def test_second_cut_goes_to_another_model(tmp_path):
    res, seen = _ask(tmp_path, [(CUT_MID, "stop"), (CUT_MID, "length"), (OK_LIST, "stop")])
    assert res.truncation == "fallback" and res.answer == OK_LIST and len(seen) == 3
    assert seen[2][0] != seen[0][0]


def test_never_complete_keeps_first_and_says_failed(tmp_path):
    res, seen = _ask(tmp_path, [(CUT_MID, "stop")] * 6)
    assert res.truncation == "failed" and res.answer == CUT_MID
