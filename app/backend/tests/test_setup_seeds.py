"""Setup / turn questions are seeded with the answer text (title AND content), not only with what the search finds."""
from types import SimpleNamespace as NS

import pytest

from rulesapp import models as m
from rulesapp.qa import general, planner, retrieval, sections, service

from test_ask_api import P, db  # noqa: F401

STEPS = ("1 Place the game board in the center of the table. Take the Break token and place it on the start space.\n"
         "B Take one set of Action cards each. Place one card with side II up under each map.\n"
         "C1 Place the counters for appeal and reputation on the first spaces of their tracks. Draw 8 Zoo cards.")


def test_setup_steps_counts_imperative_sentences():
    assert general.setup_steps(STEPS) >= 5
    assert general.setup_steps("Розмістіть жетони на полі. Візьміть 5 карт. Кожен гравець бере фішку.") == 3
    assert general.setup_steps("Umieść planszę na stole. Weź 5 kart.") == 2
    assert general.setup_steps("Players take turns in clockwise order. The game ends when the deck is empty.") == 0
    assert general.setup_steps("") == 0


def test_is_setup_like_by_title_and_by_content():
    assert general.is_setup_like("SETUP > Step 2", "anything")
    assert general.is_setup_like("INTRODUCTION & GOAL OF THE GAME", STEPS)          # not setup-titled, setup text
    assert not general.is_setup_like("GAMEPLAY > Your Zoo Map", "The left edge of your zoo map has bonus spaces.")
    assert not general.is_setup_like("SOLO GAME > Setup", STEPS)                    # side material is never a seed


def _doc(db, suffix="seed"):
    did = P + suffix
    db.add(m.Document(id=did, title="Seed doc", kind=m.DocKind.standalone, language="en", status=m.DocStatus.ready))
    db.flush()
    rows = [("INTRODUCTION & GOAL OF THE GAME", [2], "In this game you build a zoo. The goal is to have the most points. " * 3),
            ("INTRODUCTION & GOAL OF THE GAME", [3], STEPS),
            ("INTRODUCTION & GOAL OF THE GAME", [3], "Map A is recommended for your first game. It allows an easy entry. " * 3),
            ("INTRODUCTION & GOAL OF THE GAME", [4], "B Take one set of Action cards each.\nC1 Place the counters on the tracks."),
            ("GAMEPLAY", [5], "Players take turns in clockwise order until the end of the game is triggered. " * 3),
            ("GAMEPLAY > Break", [6], "Take 1 X-token. Place the token on the break track."),
            ("END OF GAME", [7], "The game ends when the break track is full. The winner has the most points. " * 3)]
    for n, (sec, pages, text) in enumerate(rows):
        db.add(m.Chunk(id=f"{did}:structural:{n}", document_id=did, method="structural", pages=pages, section_path=sec,
                       text=text, tokens=120))
    db.commit()
    return did


def test_sequence_seeds_find_setup_under_an_intro_title(db):
    did = _doc(db)
    got = general.sequence_seeds(db, [did], "setup", 3000)
    assert [c.id.rsplit(":", 1)[1] for c in got] == ["1", "3"]
    assert all(c.section_path.startswith("INTRODUCTION") for c in got)       # the 'Take 1 X-token' gameplay chunk is not a seed
    assert general.sequence_seeds(db, [did], "other", 3000) == []


def test_sequence_seeds_prefer_setup_titled_sections(db):
    did = _doc(db)
    db.add(m.Chunk(id=f"{did}:structural:20", document_id=did, method="structural", pages=[9], section_path="SETUP",
                   text="Put out the tiles.", tokens=50))
    db.commit()
    assert [c.id.rsplit(":", 1)[1] for c in general.sequence_seeds(db, [did], "setup", 3000)] == ["20"]


def test_sequence_seeds_turn_uses_turn_part(db):
    did = _doc(db)
    got = general.sequence_seeds(db, [did], "turn", 3000)
    assert got and all(c.section_path.startswith("GAMEPLAY") for c in got)


def test_expand_main_section_is_the_seeds_section(db):
    did = _doc(db)
    rr = lambda n, pages, sec: retrieval.RetrievedChunk(f"{did}:structural:{n}", did, pages, sec, "x", 1.0, 120)
    seed = [rr(1, [3], "INTRODUCTION & GOAL OF THE GAME")]
    found = [rr(5, [6], "GAMEPLAY > Break"), rr(4, [5], "GAMEPLAY"), rr(5, [6], "GAMEPLAY > Break")][:2]
    out = sections.expand(db, seed + found, 600, cost=lambda c: c.tokens, kind="setup", prefer=seed)
    ids = [c.id.rsplit(":", 1)[1] for c in out]
    assert ids[:4] == ["1", "0", "2", "3"] or set(ids[:4]) == {"0", "1", "2", "3"}    # the whole intro section comes first
    assert "5" not in ids[:4]


def test_select_context_plan_setup_seeds_and_expands(db, monkeypatch):
    did = _doc(db)
    g = m.Game(slug="t-seed-game", title="Seed", status=m.GameStatus.ready, base_document_id=did)
    db.add(g)
    db.flush()
    db.add(m.GameDocument(game_id=g.id, document_id=did, role=m.DocRole.base))
    db.commit()
    gameplay = [retrieval.RetrievedChunk(f"{did}:structural:{n}", did, [5], "GAMEPLAY", "t", 1.0, 120) for n in (4, 5)]
    monkeypatch.setattr(retrieval, "retrieve_multi", lambda *a, **k: retrieval.RetrievalResult(gameplay, "en", [did], "dense"))
    q = "розпиши перші кроки для початку гри"
    plan = planner.Plan(standalone_question=q, type="setup", term=None, queries=["Seed setup guide"], documents=[did])
    try:
        sel = service.select_context(db, None, g, q, q, [], "uk", bridge=False, plan=plan)
        ids = [c.id.rsplit(":", 1)[1] for c in sel.res.chunks]
        assert ids[:2] == ["1", "3"] or {"1", "3"} <= set(ids[:4])                  # setup text first
        assert sel.route == "setup" and sel.route_detail["seeds"] and "setup_missing" not in sel.route_detail
        assert {"0", "2"} <= set(ids)                                               # the section around the seeds
    finally:
        db.rollback()
        db.execute(m.Game.__table__.delete().where(m.Game.slug == "t-seed-game"))
        db.commit()


def test_setup_missing_flag(db, monkeypatch):
    did = P + "nosetup"
    db.add(m.Document(id=did, title="No setup", kind=m.DocKind.standalone, language="en", status=m.DocStatus.ready))
    db.flush()
    db.add(m.Chunk(id=f"{did}:structural:0", document_id=did, method="structural", pages=[1], section_path="GAMEPLAY",
                   text="Players take turns in clockwise order.", tokens=40))
    g = m.Game(slug="t-seed-game2", title="NoSetup", status=m.GameStatus.ready, base_document_id=did)
    db.add(g)
    db.flush()
    db.add(m.GameDocument(game_id=g.id, document_id=did, role=m.DocRole.base))
    db.commit()
    ch = [retrieval.RetrievedChunk(f"{did}:structural:0", did, [1], "GAMEPLAY", "Players take turns.", 1.0, 40)]
    monkeypatch.setattr(retrieval, "retrieve_multi", lambda *a, **k: retrieval.RetrievalResult(ch, "en", [did], "dense"))
    plan = planner.Plan(standalone_question="how do I set up", type="setup", term=None, queries=["setup"], documents=[did])
    try:
        sel = service.select_context(db, None, g, "how do I set up", "how do I set up", [], "en", bridge=False, plan=plan)
        assert sel.route_detail["setup_missing"] is True and sel.route_detail["seeds"] == []
    finally:
        db.rollback()
        db.execute(m.Game.__table__.delete().where(m.Game.slug == "t-seed-game2"))
        db.commit()


def test_sequence_seeds_chunks_without_section_path_do_not_crash(db):
    """Regression (qd_dominion_06): chunks with an empty section_path made the grouping key an (unhashable) list."""
    did = P + "nopath"
    db.add(m.Document(id=did, title="No path", kind=m.DocKind.standalone, language="en", status=m.DocStatus.ready))
    db.flush()
    for n, sec in enumerate(["", None, ""]):
        db.add(m.Chunk(id=f"{did}:structural:{n}", document_id=did, method="structural", pages=[n + 1], section_path=sec,
                       text=STEPS, tokens=100))
    db.commit()
    got = general.sequence_seeds(db, [did], "setup", 3000)
    assert got and all(not c.section_path for c in got)
