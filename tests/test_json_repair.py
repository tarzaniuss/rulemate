"""repair_json / lenient parsing of model answers (invalid escapes, control chars, trailing commas, fences)."""
import json

import pytest

from ragrules.eval.citation_parse import loads_lenient, parse_answer, repair_json


def body(quote, page=1, tail=""):
    return '{"answer": "a", "refusal": false, "citations": [{"doc": "d", "page": %d, "quote": "%s"}%s]}' % (page, quote, tail)


CASES = [
    (body(r"roll \s two dice"), r"roll \s two dice"),                       # 1 \s
    (body(r"take 2 \d tokens"), r"take 2 \d tokens"),                       # 2 \d
    (body(r"Setup \- step one"), r"Setup \- step one"),                     # 3 \-
    (body("line one\nline two"), "line one\nline two"),                     # 4 raw newline in a string
    (body("tab\there now"), "tab\there now"),                               # 5 raw tab in a string
    (body("five words in a quote", tail=","), "five words in a quote"),     # 6 trailing comma in the list
    ("```json\n" + body(r"path C:\dir\ok fine", 2) + "\n```", r"path C:\dir\ok fine"),   # 7 fence + \d \o
    ("Here you go: " + body(r"a \w b \u00e9 c") + " thanks", "a \\w b \u00e9 c"),         # 8 prose around, valid \u kept
]


@pytest.mark.parametrize("raw,quote", CASES)
def test_repaired_answers_parse(raw, quote):
    p = parse_answer(raw)
    assert p.parse_error is None and p.fmt == "json"
    assert p.answer == "a" and p.citations[0].quote == quote


def test_valid_json_unchanged_and_repair_idempotent():
    ok = r'{"a": "x\ny \"q\" \\ \u00e9 \/", "b": [1, 2]}'
    assert repair_json(ok) == ok
    bad = r'{"a": "x \s y",}'
    assert json.loads(repair_json(repair_json(bad))) == {"a": r"x \s y"}


def test_unrepairable_still_error_and_lenient():
    assert parse_answer('{"answer": "a", "refusal": false, "citations": [').parse_error
    assert loads_lenient("no json here") is None
    assert loads_lenient('{"terms": [], }') == {"terms": []}


def test_salvage_truncated_json():
    from ragrules.eval.citation_parse import salvage_answer
    raw = '{"answer": "1. Place \\"board\\"\n2. Next \s", "refusal": false, "citations": [{"doc": "d", "quo'
    assert salvage_answer(raw) == '1. Place "board"\n2. Next \s'
    assert salvage_answer("plain text") is None
