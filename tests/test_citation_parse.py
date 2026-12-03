from ragrules.eval.citation_parse import (parse_answer, parse_json_answer, parse_text_answer, verify_citations,
                                          verify_quote)

CTX = [
    {"text": "If the dice in the tray all show the same face you may first throw all 5 dice back."},
    {"text": "Якщо гравець будує поселення на вільному перетині, він отримує одне очко перемоги."},
]


def test_json_plain():
    r = parse_json_answer('{"answer":"Так","refusal":false,"citations":[{"doc":"catan","page":7,"quote":"abc def"}]}')
    assert r.parse_error is None and r.answer == "Так" and not r.refusal
    assert (r.citations[0].doc, r.citations[0].page) == ("catan", 7)


def test_json_fence_and_surrounding_text():
    raw = 'Ось відповідь:\n```json\n{"answer": "a {b} c", "refusal": true, "citations": []}\n```\nГотово.'
    r = parse_json_answer(raw)
    assert r.parse_error is None and r.refusal and r.answer == "a {b} c" and r.citations == []


def test_json_page_as_string_and_missing_citations():
    r = parse_json_answer('{"answer":"x","refusal":false,"citations":[{"doc":"d","page":"3","quote":"q w"}]}')
    assert r.citations[0].page == 3
    assert parse_json_answer('{"answer":"x"}').parse_error is None


def test_json_garbage_and_invalid():
    for raw in ["", "   ", "no json here", "{broken", '{"answer": 5}', '{"answer":"x","refusal":"yes"}',
                '{"answer":"x","refusal":false,"citations":[{"doc":"d","page":1}]}',
                '{"answer":"x","refusal":false,"citations":"no"}']:
        assert parse_json_answer(raw).parse_error, raw
    assert parse_json_answer(None).parse_error


def test_text_format_pilot_styles():
    t = ('Yes. "you may first throw all 5 dice" [1, p. 7]. Also “Steal 1 from supply” [doc: carcassonne, p.3, '
         'section: X] and «поселення на вільному перетині» [catan, p.4] and “the dice”【2, p.9】')
    r = parse_text_answer(t)
    got = [(c.quote, c.doc, c.page) for c in r.citations]
    assert got[0] == ("you may first throw all 5 dice", "1", 7)
    assert got[1][1:] == ("carcassonne", 3)
    assert got[2] == ("поселення на вільному перетині", "catan", 4)
    assert got[3][1:] == ("2", 9)
    assert r.fmt == "text" and r.parse_error is None


def test_text_format_no_bracket_refusal_and_bold():
    r = parse_text_answer('**No.** The term "Longest Road" is used. [NO_ANSWER_IN_CONTEXT]')
    assert r.refusal and r.citations[0].doc is None and r.citations[0].quote == "Longest Road"
    assert parse_text_answer("").citations == []


def test_parse_answer_fallback_keeps_error_flag():
    r = parse_answer('"abc def" [1, p. 2]')
    assert r.fmt == "text" and r.parse_error and len(r.citations) == 1
    assert parse_answer('{"answer":"x","refusal":false,"citations":[]}').parse_error is None


def test_verify_quote_threshold():
    ok = verify_quote("you may first throw all 5 dice back", CTX)
    assert ok.verified and ok.chunk_index == 0 and ok.coverage == 1.0
    # 5 of 6 words present (83%) -> verified; 4 of 6 (67%) -> not
    assert verify_quote("throw all 5 dice back banana", CTX).verified
    assert not verify_quote("throw all dice banana apple pear", CTX).verified
    # words must come from ONE chunk
    assert not verify_quote("dice in the tray очко перемоги гравець будує", CTX).verified


def test_verify_cyrillic_and_min_words():
    q = verify_quote("«Він отримує одне очко перемоги»", CTX)
    assert q.verified and q.chunk_index == 1
    r = parse_text_answer('"nonsense claim here today" [1, p. 1] "dice" [1, p. 1]')
    assert len(verify_citations(r.citations, CTX)) == 2
    chk = verify_citations(r.citations, CTX, min_words=3)
    assert len(chk) == 1 and not chk[0].verified


def test_verify_empty_quote_not_verified():
    assert not verify_quote("...", CTX).verified
