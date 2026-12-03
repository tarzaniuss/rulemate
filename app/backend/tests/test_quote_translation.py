"""Quote translation: code check (numbers, proper names, length), answer + quiz wiring, `verified` independence."""
import json

from ragrules.llm.router import TransportResult
from rulesapp.content import quiz
from rulesapp.qa import generation as g
from rulesapp.qa import quote_translation as qt
from test_generation import CH, make_router
from test_quiz import _gen, _q
from test_content import _router_with, db, world  # noqa: F401  (fixtures)

QUOTE = "draws three cards at the start of the turn"
GOOD = "бере три карти на початку ходу"


def ans(tmp_path, tr, quote=QUOTE, no_translate=None, memory=None, doc="base-game"):
    c = {"doc": doc, "page": 3, "quote": quote}
    if tr is not ...:
        c["quote_translation"] = tr
    body = json.dumps({"answer": "Три карти.", "refusal": False, "citations": [c]}, ensure_ascii=False)
    r = make_router(tmp_path, lambda *a: TransportResult(text=body, prompt_tokens=100, completion_tokens=20))
    return g.answer(r, "q?", CH, "uk", None, known_terms=memory, no_translate_docs=no_translate).citations[0]


def test_check_unit():
    assert qt.check_translation(QUOTE, GOOD)
    assert not qt.check_translation(QUOTE, "бере чотири карти на початку ходу")       # number changed
    assert not qt.check_translation(QUOTE, "бере три карти на початку ходу гравця 3 і 4")     # number set differs
    assert qt.check_translation("Take 3 cards from the deck now", "Візьміть 3 карти з колоди зараз")
    assert qt.check_translation("Take 3 cards from the deck now", "Візьміть три карти з колоди зараз")  # word-number
    assert not qt.check_translation(QUOTE, "бере три карти")                          # too short (< 0.5)
    assert not qt.check_translation(QUOTE, GOOD * 4)                                  # too long (> 2.0)


def test_proper_names():
    o = "Each player takes a Settlement card from the Robber"
    assert qt.proper_names(o) == ["Settlement", "Robber"]       # first word of a quote is skipped
    # game terms are normally translated: names absent but the sentence is complete -> accepted
    assert qt.check_translation(o, "Кожен гравець бере карту поселення в розбійника")
    # most names missing AND the translation is clearly shorter -> dropped content -> rejected
    assert not qt.check_translation(o, "Кожен гравець бере карту звідти")
    # the real case from the app: card types listed with capital letters, all translated
    assert qt.check_translation("B Take one set of Action cards each, consisting of the card types Build , Cards , "
                                "Animals , Association , and Sponsors .",
                                "Візьміть по одному набору карт дій, що складається з типів карт Будівництво, Карти, "
                                "Тварини, Асоціація та Спонсори.")
    assert qt.check_translation(o, "Кожен гравець бере карту Settlement у Robber")
    mem = {"Settlement": "поселення", "Robber": "розбійник"}
    assert qt.check_translation(o, "Кожен гравець бере карту поселення у розбійник", mem)   # remembered translations


def test_answer_translation_accepted(tmp_path):
    c = ans(tmp_path, GOOD)
    assert (c.quote, c.quote_translation, c.translation_checked, c.verified) == (QUOTE, GOOD, True, True)


def test_answer_translation_rejected_keeps_verified(tmp_path):
    c = ans(tmp_path, "бере чотири карти на початку ходу")
    assert c.quote_translation is None and c.translation_checked is False
    assert c.quote == QUOTE and c.verified is True        # verification is by the original only


def test_answer_without_translation_or_same_language(tmp_path):
    c = ans(tmp_path, None)
    assert (c.quote_translation, c.translation_checked) == (None, None)
    c = ans(tmp_path, ...)
    assert (c.quote_translation, c.translation_checked) == (None, None)
    c = ans(tmp_path, GOOD, no_translate={"base-game"})                 # answer language = document language
    assert (c.quote_translation, c.translation_checked) == (None, None) and c.verified is True


def test_unverified_quote_gets_no_translation(tmp_path):
    c = ans(tmp_path, "вигадана цитата про драконів і чарівників", quote="players must discard everything immediately now")
    assert c.verified is False and c.quote_translation is None and c.translation_checked is None


def test_prompt_v4_asks_for_translation(tmp_path):
    seen = []
    g.answer(make_router(tmp_path, lambda p, m, msgs, *a: seen.append(msgs) or TransportResult(
        text=json.dumps({"answer": "x", "refusal": True, "citations": []}), prompt_tokens=1, completion_tokens=1)),
        "q?", CH, "uk")
    s = seen[0][0]["content"]
    assert "quote_translation" in s and "EXACT in numbers" in s and g.PROMPT_VERSION == "app-answer-v14"


def test_fake_llm_end_to_end_ask_fields(tmp_path):
    from rulesapp.fake_llm import fake_transport
    c = g.answer(make_router(tmp_path, fake_transport), "How many cards?", CH, "uk").citations[0]
    assert c.verified and c.quote_translation and c.translation_checked is True


def test_quiz_translation(world, db, tmp_path):
    qs = [_q(i, quote_translation=("Мета гри та фази ходу" if i else None)) for i in range(6)]
    qs[1]["quote_translation"] = "Мета гри 7 фаз ходу, довга вигадка про щось інше, яка не пасує"   # number added
    router, _ = _router_with(tmp_path, [json.dumps({"questions": qs})])
    content, _, _ = _gen(db, router, world[2])
    assert quiz.PROMPT_VERSION == "app-quiz-v10"
    by = {q.question: q for q in content.questions}
    q0, q1 = by["Question number 0 about the goal alpha0 beta0 gamma0?"], by["Question number 1 about the goal alpha1 beta1 gamma1?"]
    assert (q0.quote_translation, q0.translation_checked) == (None, None)
    assert q1.quote_translation is None and q1.translation_checked is False
    assert q1.quote.startswith("Objective of the game")


def test_leading_numerator_may_vanish():
    o = "1 Place the game board in the center of the table."
    assert qt.check_translation(o, "Розмістіть ігрове поле в центрі столу.")
    assert qt.check_translation(o, "1. Розмістіть ігрове поле в центрі столу.")
    assert qt.check_translation("C1 Place the counters on the board.", "Покладіть жетони на поле.")
    assert qt.check_translation("2) Draw the cards.\n3) Pass them left.", "Візьміть карти.\nПередайте їх ліворуч.")
    assert qt.check_translation("Step 3: Draw the cards from the pile.", "Візьміть карти зі стосу.")
    assert qt.check_translation("Крок 2. Draw the cards from the pile.", "Візьміть карти зі стосу.")


def test_steps_joined_into_one_line():
    # Ark Nova setup: steps 1 and 3 on separate lines; the translation joins them, "3." lands mid-line
    o = "1 Place the game board in the center of the table.\n3 Shuffle the Zoo cards. Deal 6 cards to the display."
    t = "1. Покладіть ігрове поле в центр столу. 3. Перетасуйте карти зоопарку. Роздайте 6 карт на дисплей."
    assert qt.check_translation(o, t)
    # a number inside a sentence is still content
    assert not qt.check_translation("Deal the cards. Each player gets 6 cards.", "Роздайте карти. Кожен гравець отримує 7 карт.")
    assert not qt.check_translation("Place the board.", "Покладіть поле. 3. Візьміть 3 карти.")


def test_meaningful_numbers_still_checked():
    assert not qt.check_translation("1 Place 3 tokens on the board.", "Розмістіть 4 жетони на полі.")
    assert not qt.check_translation("C1 Place 3 tokens on the board.", "Покладіть жетони на полі, 4 штуки.")
    assert qt.check_translation("1 Place 3 tokens on the board.", "Розмістіть 3 жетони на полі.")
    # a bare number followed by a lowercase word is content, not a numerator
    assert not qt.check_translation("3 cards are drawn each turn.", "Кожного ходу беруть карти.")
