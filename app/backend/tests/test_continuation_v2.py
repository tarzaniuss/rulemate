"""continuation_v2: structured 'read more' pointer. Real DB fixture of test_ask_api, no LLM."""
from rulesapp import models as m
from rulesapp.qa import sections

from test_ask_api import P, db  # noqa: F401

DOC = P + "cv"


def mk(db, spec, title="Some Game"):
    """spec: list of (section_path, page, tokens). Returns chunks in order."""
    db.add(m.Document(id=DOC, title=title, kind=m.DocKind.standalone, language="en", status=m.DocStatus.ready))
    db.flush()
    rows = []
    for i, (sec, page, tok) in enumerate(spec):
        c = m.Chunk(id=f"{DOC}:structural:{i}", document_id=DOC, method="structural", pages=[page] if isinstance(page, int) else page,
                    section_path=sec, text="x " * tok, tokens=tok)
        db.add(c)
        rows.append(c)
    db.commit()
    return rows


def pandemic(db):
    spec = [("Introduction", 1, 300), ("Setup", 2, 300), ("Setup", 3, 300), ("Setup", 4, 300),
            ("Setup", 5, 300), ("Roles", 6, 300), ("Actions", 7, 300), ("Actions", 8, 300)]
    return mk(db, spec)


def test_pandemic_setup_gives_notice(db):
    r = pandemic(db)
    c = sections.continuation_v2(db, r[1:3], "Як підготуватись до гри?")
    assert c and c.document_id == DOC and c.kind == "setup" and c.section_title == "Setup"
    assert (c.page, c.last_page) == (4, 5) and c.pages == "4–5"


def test_topic_mismatch_none(db):
    r = pandemic(db)
    assert sections.continuation_v2(db, r[1:3], "What do I do on my turn?") is None      # turn question, setup section


def test_turn_question_turn_section_ok(db):
    r = mk(db, [("Intro", 1, 200), ("Your Turn", 2, 300), ("Your Turn", 3, 300), ("Your Turn", 4, 300), ("End", 5, 300),
                ("A", 6, 100), ("B", 7, 100), ("C", 8, 100)])
    c = sections.continuation_v2(db, r[1:3], "Що робити в свій хід?")
    assert c and c.kind == "turn" and c.section_title == "Your Turn" and c.page == 4


def test_setup_question_turn_section_none(db):
    r = mk(db, [("Intro", 1, 200), ("Your Turn", 2, 300), ("Your Turn", 3, 300), ("Your Turn", 4, 300),
                ("A", 6, 100), ("B", 7, 100), ("C", 8, 100)])
    assert sections.continuation_v2(db, r[1:3], "How to set up the game") is None


def test_dominion_like_noisy_section_none(db):
    # running header "DOMINION" on most chunks: turn question, noisy key -> None
    spec = [("DOMINION", p, 300) for p in range(1, 9)] + [("Setup", 9, 300), ("Credits", 10, 300)]
    r = mk(db, spec, title="Dominion")
    assert sections.continuation_v2(db, r[0:3], "Що робити у свій хід?") is None


def test_game_title_key_is_noisy_even_if_rare(db):
    spec = [("Dominion Rulebook", 1, 300), ("Dominion Rulebook", 2, 300), ("Dominion Rulebook", 3, 300),
            ("A", 4, 100), ("B", 5, 100), ("C", 6, 100), ("D", 7, 100), ("E", 8, 100)]
    r = mk(db, spec, title="Dominion Rulebook")
    assert sections.continuation_v2(db, r[0:1], "how to set up") is None


def test_dominion_like_setup_titled_for_turn_question_none(db):
    spec = [("Setup", 13, 300), ("Setup", 14, 300), ("Setup", 15, 300), ("Setup", 16, 300),
            ("Turn", 17, 300), ("A", 18, 100), ("B", 19, 100), ("C", 20, 100)]
    r = mk(db, spec)
    assert sections.continuation_v2(db, r[0:2], "Що робити у свій хід?") is None


def test_remainder_too_small(db):
    spec = [("Setup", 1, 300), ("Setup", 2, 300), ("Setup", 3, 60), ("A", 4, 300), ("B", 5, 300), ("C", 6, 300),
            ("D", 7, 300)]
    r = mk(db, spec)
    assert sections.continuation_v2(db, r[0:2], "how to set up the game") is None


def test_remainder_not_contiguous(db):
    spec = [("Setup", 1, 300), ("Setup", 2, 300), ("Setup", 6, 300), ("A", 7, 300), ("B", 8, 300), ("C", 9, 300),
            ("D", 10, 300)]
    r = mk(db, spec)
    assert sections.continuation_v2(db, r[0:2], "how to set up the game") is None


def test_far_pages_are_cut(db):
    spec = [("Setup", 1, 300), ("Setup", 2, 300)] + [("Setup", p, 300) for p in range(3, 12)] + \
           [("A", p, 100) for p in range(12, 40)]
    r = mk(db, spec)
    c = sections.continuation_v2(db, r[0:2], "how to set up the game")
    assert c and c.page == 3 and c.last_page <= 2 + sections.MAX_PAGES_AWAY


def test_whole_section_shown_none(db):
    r = pandemic(db)
    assert sections.continuation_v2(db, r[1:5], "how to set up the game") is None


def test_more_label():
    assert sections.more_label("uk", "Підготовка", "4–5") == "Далі в правилах: «Підготовка», с. 4–5"
    assert sections.more_label("en", "Setup", "4") == "More in the rules: “Setup”, p. 4"
    assert "Setup" in sections.more_label("pl", "Setup", "4") and sections.more_label(None, "", "7").endswith("7")
    assert "неповн" not in sections.more_label("uk", "X", "1")


def test_question_kind():
    assert sections.question_kind("Як підготуватись до гри?") == "setup"
    assert sections.question_kind("Що робити у свій хід?") == "turn"
    assert sections.question_kind("What do I do on my turn?") == "turn"
    assert sections.question_kind("Покажи кроки бою") == "other"
