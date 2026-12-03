"""Section completion for sequence / general questions + the 'continues' notice. Fake LLM, no network."""
import pytest
from ragrules.chunking.structural import est_tokens

from ragrules.llm.router import Router, estimate_tokens
from rulesapp import models as m
from rulesapp.deps import LIMITS_SYSTEM, get_router
from rulesapp.fake_llm import fake_transport
from rulesapp.qa import generation as g
from rulesapp.qa import sections

from limits_support import limits_with_caps
from test_ask_api import P, db, world, fake_embed, fake_rerank  # noqa: F401

SEQ_YES = ["Як почати гру?", "Як підготуватись до гри?", "Що робити в свій хід?", "Який порядок ходу?",
           "how to set up the game", "What do I do on my turn?", "turn order", "Jak przygotować grę?",
           "Покажи кроки підготовки"]
SEQ_NO = ["Скільки карт беру на початку ходу?", "What happens when a player rolls a seven", "Що таке жетон влади?",
          "Can I trade with the bank during the setup of someone else's long game story is not here at all today ok and more more more more more more more more more more more more more more more more more more more more more more more more more more more more more more more more more more more more more more more more words"]


@pytest.mark.parametrize("q", SEQ_YES)
def test_sequence_yes(q):
    assert sections.is_sequence_question(q)


@pytest.mark.parametrize("q", SEQ_NO)
def test_sequence_no(q):
    assert not sections.is_sequence_question(q)


def test_section_key():
    assert sections.section_key("SETUP > Step 2") == "setup" and sections.section_key(None) is None
    assert sections.section_key("  Setup  ") == "setup"


FILL = "the pieces go on the board " * 45        # ~ 400 est. tokens per chunk


def txt(i, n):
    lead = "how to set up the game: " if i < 3 else ""      # the first steps score best for the sequence question
    return f"{lead}{'setup' if i < n else 'play'} step {i} place the pieces on the board {FILL}"


T = est_tokens(txt(0, 12))


def add_setup(db, n=12, tokens=0, other=3, app=None):
    """Base document: n chunks of section SETUP (pages 1..), then `other` chunks of PLAY. Text is long enough to be
    real for the token arithmetic; the fake LLM quotes the first fragment."""
    for i in range(n + other):
        sec = "SETUP > Part" if i < n else "PLAY"
        db.add(m.Chunk(id=f"{P}base:structural:{100 + i}", document_id=P + "base", method="structural",
                       pages=[10 + i // 2], section_path=sec, tokens=est_tokens(txt(i, n)),
                       text=txt(i, n)))
    db.commit()
    if app is not None:
        from rulesapp.ingest import indexer as ix
        from rulesapp.qa import api as qa_api
        ix.index_document(db, P + "base", "structural", encode=fake_embed, client=app.dependency_overrides[qa_api.get_qdrant]())


def router(tmp_path, sent):
    def tr(provider, model, messages, *a):
        if "Rule excerpts" in str(messages[-1].get("content", "")):
            sent.append(messages)
        return fake_transport(provider, model, messages, *a)
    # these tests describe the 6000-token context (fallback / local model); the 16000 case is in test_budgets.py
    return Router(limits_with_caps(tmp_path, all_caps=6000), tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr,
                  clock=lambda: 0.0, sleep=lambda s: None, mode="system")


def ids_in(msgs):
    import re
    return set(re.findall(r"setup step (\d+) place", msgs[-1]["content"]))


def test_sequence_expands_and_warns_ordinary_does_not(world, db, tmp_path):
    app, c, gid = world
    add_setup(db, other=10, app=app)
    sent = []
    app.dependency_overrides[get_router] = lambda: router(tmp_path, sent)
    ordinary = c.post(f"/api/games/{gid}/ask", json={"question": "What happens with the pieces on the board"}).json()
    seq = c.post(f"/api/games/{gid}/ask", json={"question": "How to set up the game pieces on the board"}).json()
    base, expanded = ids_in(sent[0]), ids_in(sent[1])
    assert base < expanded                                  # ordinary: 2500 budget; sequence: strictly more of SETUP
    assert ordinary["continues"] is None and "Part" not in ordinary["answer"]
    assert "підготовка" not in ordinary["answer"] and "continues in the rules" not in ordinary["answer"]
    # 12 chunks of ~400 tokens of SETUP > 3800: the section goes on
    cont = seq["continues"]
    assert cont and cont["document_id"] == P + "base" and 10 <= cont["page"] <= 16
    assert "continues in the rules" not in seq["answer"] and "p. " not in seq["answer"][-20:]    # no text appended
    assert cont["section_title"] == "SETUP" and cont["kind"] == "setup" and cont["label"].startswith("More in the rules")
    assert len(expanded) * est_tokens(txt(0, 12)) <= 3800


def test_general_question_also_expanded_uk_warning(world, db, tmp_path):
    app, c, gid = world
    add_setup(db, other=10, app=app)
    sent = []
    app.dependency_overrides[get_router] = lambda: router(tmp_path, sent)
    j = c.post(f"/api/games/{gid}/ask", json={"question": "Як підготуватись до гри?"}).json()
    # the fake answers in English: the language of the notice follows the question
    assert j["continues"] and "підготовка продовжується" not in j["answer"]
    assert j["continues"]["label"].startswith("Далі в правилах: «SETUP», с. ")
    stored = db.get(m.Message, j["message_id"])
    assert stored.answer_json["continues"]["pages"] == j["continues"]["pages"] and stored.text == j["answer"]
    assert stored.answer_json["continues"]["label"] == j["continues"]["label"]
    assert "citation_spans" in stored.answer_json and stored.answer_json["auto_documents"] == []


def test_no_warning_when_whole_section_shown(world, db, tmp_path):
    app, c, gid = world
    add_setup(db, n=4, tokens=0, app=app)
    sent = []
    app.dependency_overrides[get_router] = lambda: router(tmp_path, sent)
    j = c.post(f"/api/games/{gid}/ask", json={"question": "How to set up the game pieces on the board"}).json()
    assert j["continues"] is None and "continues in the rules" not in j["answer"]
    assert ids_in(sent[0]) == {"0", "1", "2", "3"}


def test_expand_priority_budget_and_docs(db, world):
    add_setup(db)
    from rulesapp.qa.retrieval import RetrievedChunk
    sel = [RetrievedChunk(f"{P}base:structural:{100 + 5}", P + "base", [12], "SETUP > Part", "x", 3.0, T)]
    out = sections.expand(db, sel, 3800)
    assert out[0].id == sel[0].id                                  # selected first
    assert sum(c.tokens for c in out) <= 3800 and len(out) == 3800 // T
    near = [c.id.rsplit(":", 1)[1] for c in out[1:5]]
    assert set(near) == {"104", "106", "103", "107"}               # nearest neighbours first
    assert all("PLAY" not in (c.section_path or "") for c in out)  # other sections never added
    assert sections.expand(db, sel, T) == sel                    # no room: unchanged


def test_token_arithmetic_request_within_6000(db, world):
    add_setup(db)
    from rulesapp.qa.retrieval import RetrievedChunk
    sel = [RetrievedChunk(f"{P}base:structural:{100 + 5}", P + "base", [12], "SETUP > Part",
                          f"setup step 5 place {FILL}", 3.0, T)]
    out = sections.expand(db, sel, 3800)
    msgs, used = g.build_messages("Як підготуватись до гри?", out, "uk", None, mode="general")
    assert estimate_tokens(msgs) + g.GUARD_COMPLETION <= g.MAX_REQUEST_TOKENS
    assert used and used[0].id.startswith(P)


def test_continuation_none_when_last_chunk_shown(db, world):
    add_setup(db, n=3)
    ch = list(db.query(m.Chunk).filter(m.Chunk.id.like(f"{P}base:structural:1%"), m.Chunk.section_path.like("SETUP%")))
    assert sections.continuation(db, ch) is None
    assert sections.continuation(db, ch[:1]).page >= 10
    assert sections.warning("uk", "4–6").startswith("Це лише перші кроки")


def test_big_cap_model_gets_the_whole_section(world, db, tmp_path):
    """Primary model with cap 16000 (limits_system.yaml): the 12-chunk SETUP section (~5000 tokens) fits whole, so no
    'continues' notice; with cap 6000 the same question is cut (test above)."""
    app, c, gid = world
    add_setup(db, other=10, app=app)
    sent = []

    def tr(provider, model, messages, *a):
        if "Rule excerpts" in str(messages[-1].get("content", "")):
            sent.append(messages)
        return fake_transport(provider, model, messages, *a)
    big = Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr, clock=lambda: 0.0,
                 sleep=lambda s: None, mode="system")
    app.dependency_overrides[get_router] = lambda: big
    j = c.post(f"/api/games/{gid}/ask", json={"question": "How to set up the game pieces on the board"}).json()
    assert len(ids_in(sent[0])) == 12 and j["continues"] is None
    assert estimate_tokens(sent[0]) + 4000 <= 16000
