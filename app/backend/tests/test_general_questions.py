"""General questions classifier, anchor fragments, rewrite gate. Fake LLM, no network."""
import pytest

from rulesapp.deps import get_router
from rulesapp.qa import general

from test_ask_api import P, Q1, make_router, world, db, SEEN, fake_embed, fake_rerank  # noqa: F401

YES = ["Розкажи про цю гру", "Яка мета гри?", "Як виграти?", "Для скількох гравців?", "Tell me about this game",
       "How many players can play?", "Як грати?", "Як грати в цю гру?", "Як почати грати?", "How to play?",
       "How do I play?", "Jak grać?"]
NO = ["Скільки карт беру на початку ходу?", "What happens when a player rolls a seven on the dice",
      "Що робить розбійник, коли випадає сімка?", "Can I trade with the bank during the build phase?",
      "Чи можна торгувати до кидка кубиків?", "Jak działa handel morski w drugiej fazie tury?",
      "Як грати за розбійника, коли випадає сімка на кубиках?", "How to play a development card after rolling the dice",
      "Чи можна грати карту розвитку в той самий хід?", "Can I play two cards at once?"]


@pytest.mark.parametrize("q", YES)
def test_general_yes(q):
    assert general.is_general_question(q)


@pytest.mark.parametrize("q", NO)
def test_general_no(q):
    assert not general.is_general_question(q)


@pytest.mark.parametrize("q,expect", [
    ("Розкажи про цю гру", False), ("Скільки карт я беру на початку свого ходу?", False),
    ("What happens when a player rolls a seven on the dice", False),
    ("а якщо їх 12?", True), ("What if I have twelve cards then?", True), ("А що буде далі у грі зараз", True),
    ("And with two players?", True), ("Чому?", True), ("Що вона робить у цій фазі?", True)])
def test_needs_rewrite(q, expect):
    assert general.needs_rewrite(q) is expect


def test_general_adds_anchors_and_mode(world, db, tmp_path):
    app, c, gid = world
    sent = []

    def tr(provider, model, messages, *a):
        from rulesapp.fake_llm import fake_transport
        sent.append(messages[-1]["content"])
        return fake_transport(provider, model, messages, *a)

    from ragrules.llm.router import Router
    from rulesapp.deps import LIMITS_SYSTEM
    app.dependency_overrides[get_router] = lambda: Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl",
                                                          transport=tr, clock=lambda: 0.0, sleep=lambda s: None,
                                                          mode="system")
    j = c.post(f"/api/games/{gid}/ask", json={"question": "Розкажи про цю гру"}).json()
    assert j["mode"] == "general"
    ctx = sent[0]
    assert all(f"[doc={P}base page={n}]" in ctx for n in (1, 2, 3))      # anchors: first pages of the base document
    j2 = c.post(f"/api/games/{gid}/ask", json={"question": Q1}).json()
    assert j2["mode"] is None


def test_anchor_budget(world, db):
    app, c, gid = world
    from rulesapp import models as m
    a = general.anchor_fragments(db, P + "base", budget=100)
    assert sum(x.tokens for x in a) <= 100 and len(a) == 2
    assert general.anchor_fragments(db, None) == []


def test_general_after_other_question_not_rewritten(world, db, tmp_path):
    app, c, gid = world
    calls = []
    app.dependency_overrides[get_router] = lambda: make_router(
        tmp_path, lambda msgs: calls.append(1) or '{"standalone_question": "Розкажи про гру, для скількох людей?"}')
    first = c.post(f"/api/games/{gid}/ask", json={"question": Q1}).json()
    second = c.post(f"/api/games/{gid}/ask", json={"question": "Розкажи про цю гру",
                                                   "conversation_id": first["conversation_id"]}).json()
    assert calls == [] and second["understood_as"] is None and second["mode"] == "general"
    # a standalone non-general question is also not rewritten
    third = c.post(f"/api/games/{gid}/ask", json={"question": "Скільки карт я беру на початку свого ходу?",
                                                  "conversation_id": first["conversation_id"]}).json()
    assert calls == [] and third["understood_as"] is None
