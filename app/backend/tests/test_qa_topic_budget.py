"""Topic-aware main section, real-budget expansion, relaxed sequence detection, auto-included named documents,
citation_spans / continues fields. Fake LLM, no network."""
import pytest
from sqlalchemy import text

from rulesapp import models as m
from rulesapp.deps import get_router
from rulesapp.qa import autodocs, cite_align, cite_refine, generation, sections

from test_ask_api import P, Q1, db, fake_embed, fake_rerank, make_router, world  # noqa: F401
from test_continuation_v2 import mk

DEMO_SEQ = ["Що робити у свій хід у Dominion і в якому порядку?",
            "Як почати гру в Ark Nova: які карти і скільки грошей я беру на початку?"]


@pytest.mark.parametrize("q", DEMO_SEQ)
def test_demo_questions_are_sequence(q):
    assert sections.is_sequence_question(q)


def test_cap_applies_without_strong_pattern():
    long_q = "what are the steps " + " ".join(["word"] * 30)
    assert not sections.is_sequence_question(long_q)
    assert sections.is_sequence_question("how to set up the game " + " ".join(["word"] * 25))   # strong pattern: 40 words


def test_pick_main_by_topic():
    counts = {("d", "setup"): 3, ("d", "turn overview"): 1, ("d", "action phase"): 1}
    assert sections.pick_main(counts) == ("d", "setup")                                       # old behaviour
    assert sections.pick_main(counts, "Що робити у свій хід?")[1] == "turn overview"           # turn question
    assert sections.pick_main(counts, "How to set up the game")[1] == "setup"
    assert sections.pick_main({("d", "scoring"): 2}, "Що робити у свій хід?") == ("d", "scoring")   # fallback


def chunk(c):
    from rulesapp.qa import retrieval
    return retrieval.RetrievedChunk(c.id, c.document_id, list(c.pages), c.section_path, c.text, 1.0, c.tokens)


def test_expand_fills_budget_in_priority_order_turn_question(db):
    rows = mk(db, [("Setup", 1, 300), ("Setup", 2, 300), ("Turn Overview", 3, 300), ("Action Phase", 4, 300),
                   ("Action Phase", 5, 300), ("Buy Phase", 6, 300), ("Scoring", 7, 300)])
    sel = [chunk(rows[0]), chunk(rows[1]), chunk(rows[2]), chunk(rows[3])]          # setup chunks selected FIRST
    out = sections.expand(db, sel, 1000, question="Що робити у свій хід у Dominion і в якому порядку?")
    ids = [c.id for c in out]
    assert sum(c.tokens for c in out) <= 1000
    assert rows[2].id in ids and rows[3].id in ids                                # turn chunks kept ahead of setup
    assert rows[0].id not in ids and rows[1].id not in ids
    old = sections.expand(db, sel, 1000)                                          # no question: setup main section
    assert rows[0].id in [c.id for c in old]


def test_expand_never_exceeds_cost_budget_and_keeps_one(db):
    rows = mk(db, [("Setup", 1, 300), ("Setup", 2, 300), ("Setup", 3, 300)])
    out = sections.expand(db, [chunk(rows[1])], 650, cost=lambda c: c.tokens + 20)
    assert len(out) == 2 and sum(c.tokens + 20 for c in out) <= 650
    assert len(sections.expand(db, [chunk(rows[1])], 10)) == 1                   # a selected chunk is never dropped alone


def test_expand_setup_question_reads_from_section_start(db):
    rows = mk(db, [("Setup", p, 300) for p in range(1, 9)])
    out = sections.expand(db, [chunk(rows[6])], 1000, question="How to set up the game")
    assert [c.id for c in out][:3] == [rows[6].id, rows[0].id, rows[1].id]


def test_context_budget_matches_build_messages():
    chunks = [generation.format_fragment] and []
    b = generation.context_budget("How to set up?", "en", sequence=True)
    assert 1500 < b < 4400
    msgs, _ = generation.build_messages("How to set up?", [], "en", sequence=True)
    from ragrules.llm.router import estimate_tokens
    assert estimate_tokens(msgs) + generation.GUARD_COMPLETION + generation.REQUEST_SAFETY + b == generation.MAX_REQUEST_TOKENS


def test_named_documents(db):
    db.execute(text("DELETE FROM games WHERE slug='t-auto-game'"))
    g = m.Game(slug="t-auto-game", title="Pandemic", status=m.GameStatus.ready)
    db.add(g)
    db.flush()
    titles = {"base": "Pandemic Rulebook", "ob": "Pandemic: On the Brink - Rulebook", "ig": "Pandemic Intrigue Expansion",
              "pd": "Pandemic: The Princess & The Dragon", "gen": "Pandemic Expansion Rulebook"}
    for suf, t in titles.items():
        db.add(m.Document(id=P + "au_" + suf, title=t, kind=m.DocKind.expansion if suf != "base" else m.DocKind.standalone,
                          language="en", status=m.DocStatus.ready))
        db.flush()
        db.add(m.GameDocument(game_id=g.id, document_id=P + "au_" + suf,
                              role=m.DocRole.base if suf == "base" else m.DocRole.expansion))
    g.base_document_id = P + "au_base"
    db.commit()

    def found(q, sel=()):
        return sorted(d.id[len(P + "au_"):] for d in autodocs.find_named(db, g.id, q, sel))
    assert found("Що додає Pandemic: On the Brink?") == ["ob"]
    assert found("what does on the brink change") == ["ob"]
    assert found("Is Intrigue worth it?") == ["ig"]
    assert found("how does the princess and dragon work") == ["pd"]
    assert found("Princess & Dragon rules?") == ["pd"]
    assert found("Pandemic expansion rules?") == []                  # generic words only: nothing named
    assert found("what is a brinkmanship") == []                     # whole words only
    assert found("On the Brink?", [P + "au_ob"]) == []               # already selected
    db.execute(m.Document.__table__.update().where(m.Document.id == P + "au_ob").values(status=m.DocStatus.failed))
    assert found("On the Brink?") == []
    db.execute(text("DELETE FROM games WHERE slug='t-auto-game'"))
    db.commit()


def test_ask_auto_documents_and_fields(world, db, tmp_path):
    app, c, gid = world
    app.dependency_overrides[get_router] = lambda: make_router(tmp_path)
    j = c.post(f"/api/games/{gid}/ask", json={"question": "What does Title exp say about robbers and dice"}).json()
    assert j["auto_documents"] == [{"document_id": P + "exp", "title": "Title exp"}]
    assert isinstance(j["citation_spans"], list)
    for sp in j["citation_spans"]:
        assert 0 <= sp["start"] < sp["end"] <= len(j["answer"]) and sp["citation_indexes"]
        assert all(0 <= i < len(j["citations"]) for i in sp["citation_indexes"])
    stored = db.get(m.Message, j["message_id"]).answer_json
    assert stored["auto_documents"] == j["auto_documents"] and stored["citation_spans"] == j["citation_spans"]
    j2 = c.post(f"/api/games/{gid}/ask", json={"question": Q1}).json()
    assert j2["auto_documents"] == []


def test_citation_spans_offsets_and_error_fallback(world, tmp_path, monkeypatch):
    app, c, gid = world
    app.dependency_overrides[get_router] = lambda: make_router(tmp_path)
    seen = {}

    def fake_refine(text, cits, lang, embed=None, chunks=(), make_citation=None, **kw):
        seen["text"], seen["embed"] = text, embed
        al = cite_align.Alignment([(0, len(text))], [cite_align.Span(0, len(text), [0])], [[0]])
        return cite_refine.Refined(al, list(cits))
    monkeypatch.setattr(cite_refine, "refine", fake_refine)
    j = c.post(f"/api/games/{gid}/ask", json={"question": Q1}).json()
    assert seen["text"] == j["answer"] and seen["embed"] is fake_embed               # the app's embedder
    assert j["citation_spans"] == [{"start": 0, "end": len(j["answer"]), "citation_indexes": [0]}]

    def boom(*a, **k):
        raise RuntimeError("encoder down")
    monkeypatch.setattr(cite_refine, "refine", boom)
    j = c.post(f"/api/games/{gid}/ask", json={"question": Q1}).json()
    assert j["citation_spans"] == [] and j["answer"]


def test_request_keeps_a_safety_margin_below_the_cap():
    """The router's estimate may differ by a few tokens: a full context must stay clearly below 6000 (live bug: 4401+1600)."""
    from ragrules.llm.router import estimate_tokens
    from rulesapp.qa.retrieval import RetrievedChunk
    big = [RetrievedChunk(f"d:{i}", "d", [i + 1], None, "word " * 400, 1.0 - i / 100, 520) for i in range(30)]
    msgs, used = generation.build_messages("How do I start?", big, "en", sequence=True)
    assert used
    assert estimate_tokens(msgs) + generation.GUARD_COMPLETION <= generation.MAX_REQUEST_TOKENS - generation.REQUEST_SAFETY
