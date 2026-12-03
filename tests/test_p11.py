import json

import pytest

from ragrules.eval.p11 import (clean_translation, compare, criterion, find_pairs, load_p10_verdicts,
                               translate_messages, variant_metrics)
from ragrules.schemas import Question


def Q(i, lang="en", paired=None):
    return Question(id=i, game="g", text="t", language=lang, qtype="ukrainian" if lang == "uk" else "fact",
                    evidence=[], reference_answer="a", author="human", paired_with=paired)


def test_find_pairs():
    qs = [Q("a"), Q("b"), Q("a_uk", "uk", "a"), Q("b_uk", "uk", "zzz"), Q("c_uk", "uk")]
    assert [(u.id, e.id) for u, e in find_pairs(qs)] == [("a_uk", "a")]


def test_variant_metrics():
    m = variant_metrics([7, 2], [None, 1])
    assert m == {"recall5": 1.0, "mrr": 0.5, "allrec_ctx": 0.0}
    assert variant_metrics([None], [None])["mrr"] == 0.0
    assert variant_metrics([3], [3])["allrec_ctx"] == 1.0


def test_clean_translation():
    assert clean_translation('  "Who wins?"\n') == "Who wins?"
    assert clean_translation("«Who wins?»") == "Who wins?"
    assert clean_translation("Who wins?") == "Who wins?"


def test_translate_messages_ascii_prompt():
    m = translate_messages("Привіт")
    assert m[1]["content"] == "Привіт" and "only the translation" in m[0]["content"]


def _per(vals):
    return {v: {f"q{i}": {"recall5": r, "allrec_ctx": r, "mrr": r} for i, r in enumerate(rs)} for v, rs in vals.items()}


def test_compare_and_criterion():
    per = _per({"EN": [1, 1, 1, 1], "UA-direct": [1, 0, 1, 0], "UA-translated": [1, 1, 1, 0]})
    ids = [f"q{i}" for i in range(4)]
    rows = compare(per, ids)
    assert [r["comparison"] for r in rows] == ["UA-direct - EN", "UA-translated - EN", "UA-translated - UA-direct"]
    assert rows[0]["recall5_diff"] == pytest.approx(-0.5)
    assert rows[1]["recall5_diff"] == pytest.approx(-0.25)
    assert rows[2]["recall5_diff"] == pytest.approx(0.25)
    c = criterion(per, ids)
    assert c["best_ua_variant"] == "UA-translated" and c["gap_pp"] == pytest.approx(25.0) and not c["met"]
    per2 = _per({"EN": [1, 1, 1, 1, 1, 1, 1, 1, 1, 1], "UA-direct": [1] * 9 + [0], "UA-translated": [1] * 8 + [0, 0]})
    c2 = criterion(per2, [f"q{i}" for i in range(10)])
    assert c2["best_ua_variant"] == "UA-direct" and c2["gap_pp"] == pytest.approx(10.0) and c2["met"]


def test_load_p10(tmp_path):
    p = tmp_path / "r.jsonl"
    p.write_text(json.dumps({"question_id": "a", "judge": {"verdict": "correct"}}) + "\n"
                 + json.dumps({"question_id": "b", "judge": None}) + "\n", encoding="utf-8")
    assert load_p10_verdicts(p) == {"a": "correct", "b": None}
    assert load_p10_verdicts(tmp_path / "none.jsonl") == {}
