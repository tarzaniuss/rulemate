"""Meaning-based routing (qa.routing) with a stub embedder + table-of-contents filter + general anchor parts. No models."""
import hashlib
from types import SimpleNamespace as NS

import numpy as np
import pytest

from rulesapp.qa import general, retrieval, routing, toc

DIM = 16
AX = {c: i for i, c in enumerate(routing.CLASSES)}
# questions the stub "understands": text -> class (everything else is far from every class)
MEANING = {
    "Ні разу не грав в цю гру. поясни зрозумілою мовою основні правила": "general",       # 11 words: old cap is 9
    "Ми щойно відкрили коробку, з чого почати?": "setup",
    "Коли приходить моя черга, що мені робити?": "turn",
    "Скільки карт беру на початку ходу, якщо в мене 3 жетони?": "specific",
    "Як підготувати стіл на 2 гравців?": "setup",             # digit: a detail -> specific
    "Що робити, якщо закінчилися жетони, після підготовки?": "setup",    # condition word
    "Hm?": None,
}


def stub_embed(texts):
    out = np.zeros((len(texts), DIM), dtype=np.float32)
    protos = {t: c for c, v in routing.PROTOTYPES.items() for t in v}
    for i, t in enumerate(texts):
        cls = protos.get(t, MEANING.get(t))
        h = int(hashlib.md5(t.encode()).hexdigest(), 16)
        out[i, 8 + h % 8] = 0.05                          # tiny per-text noise
        if cls:
            out[i, AX[cls]] = 1.0
        else:
            out[i, 15] = 1.0
    return out


def test_prototypes_shape():
    for c in routing.CLASSES:
        assert 15 <= len(routing.PROTOTYPES[c]) <= 30
    allp = [p for v in routing.PROTOTYPES.values() for p in v]
    assert len(allp) == len(set(allp))
    for needle in ("Ні разу", "Скільки карт я беру на початку ходу?"):
        assert any(needle in p for p in allp) or needle.startswith("Ні")


def test_long_chatty_general_beyond_word_cap():
    q = "Ні разу не грав в цю гру. поясни зрозумілою мовою основні правила"
    assert not general.is_general_question(q)                       # old rule: > 9 words
    assert routing.classify(q, stub_embed) == "general"


def test_setup_and_turn_by_meaning():
    assert routing.classify("Ми щойно відкрили коробку, з чого почати?", stub_embed) == "setup"
    assert routing.classify("Коли приходить моя черга, що мені робити?", stub_embed) == "turn"


def test_specific_with_number_or_condition_wins_over_setup_turn():
    d = routing.classify_detail("Як підготувати стіл на 2 гравців?", stub_embed)
    assert d["class"] == "specific" and d["source"] == "embedding+detail"
    assert routing.classify("Що робити, якщо закінчилися жетони, після підготовки?", stub_embed) == "specific"
    assert routing.classify("Скільки карт беру на початку ходу, якщо в мене 3 жетони?", stub_embed) == "specific"


def test_no_embedder_falls_back_to_rules():
    assert routing.classify("Як грати?") == "general"
    assert routing.classify("Скільки карт беру на початку ходу?") == "specific"
    assert routing.classify("Як підготувати гру до партії") == "setup"
    assert routing.classify("") == "specific"


def test_unknown_question_low_similarity_uses_rules_then_specific():
    d = routing.classify_detail("Hm?", stub_embed)       # far from every class -> no confident class
    assert d["embedding"] is None and d["class"] == "specific"


def test_prototype_vectors_are_cached_per_embedder():
    calls = []

    def emb(texts):
        calls.append(len(texts))
        return stub_embed(texts)

    routing.classify("Hm?", emb)
    routing.classify("Hm?", emb)
    protos = sum(len(v) for v in routing.PROTOTYPES.values())
    assert calls.count(protos) == 1 and calls.count(1) == 2


# ---------------------------------------------------------------------------------------------- table of contents
TOC = (". . . . . . . . . . . . . . . . .15|\n|Sponsors action . . . . . . . . . . . . . . . . .17|\n"
       "|X-token action . . . . . . . . . . . . . . . . . . . .18|\n|Appeal and Conservation Points . . . . . . . 18|")
INDEX = "Index\n" + "\n".join(f"actions ............................ {i}" for i in range(3, 12))
PAGES = "\n".join(f"Chapter {i}  {i * 3}" for i in range(1, 10))
RULE = "On your turn you may choose one action. Draw two cards, then play one card from your hand to the table."


@pytest.mark.parametrize("text", [TOC, INDEX, "7 12 15 18 21 24 27 30 33 36 39 42 45 48 51 54 57 60 63 66 69"])
def test_toc_detected(text):
    assert toc.is_toc_chunk(text)


@pytest.mark.parametrize("text", [RULE, "Wait... then continue. Then roll 2 dice. Move 3 spaces, and collect 5 coins. " * 3,
                                  "short", "", "Step 1. Place the board. Step 2. Shuffle the deck. Step 3. Deal 5 cards each."])
def test_toc_not_detected(text):
    assert not toc.is_toc_chunk(text)


def test_retrieve_drops_toc_chunks(monkeypatch):
    rows = {"a": NS(id="a", document_id="d", pages=[2], section_path="INTRO", text=TOC, tokens=100),
            "b": NS(id="b", document_id="d", pages=[3], section_path="INTRO", text=RULE, tokens=100)}

    class Sess:
        def scalars(self, stmt):
            return list(rows.values())

    monkeypatch.setattr(retrieval, "scope_for", lambda *a, **k: ["d"])
    monkeypatch.setattr(retrieval, "_dense_ids", lambda *a, **k: ["a", "b"])
    r = retrieval.retrieve(Sess(), 1, [], "q", embed=lambda t: np.ones((len(t), 4)), rerank=lambda q, t: [1.0] * len(t),
                           qdrant=object())
    assert [c.id for c in r.chunks] == ["b"] and [c.id for c in r.candidates] == ["b"]


# ---------------------------------------------------------------------------------------------- general anchor parts
def _c(i, pages, path, text, tok=100):
    return NS(id=f"d:structural:{i}", document_id="d", method="structural", pages=pages, section_path=path, text=text, tokens=tok)


def _db(chunks):
    return NS(scalars=lambda stmt: list(chunks))


DOC = [
    _c(0, [2], "INTRO", TOC),
    _c(1, [3], "INTRODUCTION & GOAL OF THE GAME", "In this game you build a zoo and the player with most points wins."),
    _c(2, [3], "INTRODUCTION & GOAL OF THE GAME", "1 Place the board. Shuffle the cards. Deal 6 cards to the display."),
    _c(3, [5], "GAMEPLAY", "Players take turns clockwise. On your turn choose one action."),
    _c(4, [7], "GAMEPLAY > CARDS Action", "The Cards action lets you take cards. On your turn it is stronger on the right."),
    _c(5, [8], "GAMEPLAY > Details", "Some unrelated detail about enclosures."),
    _c(6, [18], "END OF GAME & FINAL SCORING", "At the end of the game you get points for final scoring cards. The game ends when..."),
    _c(7, [19], "SOLO GAME > Turn / Cards", "Solo variant turn: every time you end a turn move a token. Phases."),
]


def test_part_scores_deepest_title_and_side_material():
    s = general.part_scores("GAMEPLAY > Details", "Some detail.")
    assert s["turn"][0] == 0                       # the parent title 'GAMEPLAY' does not pull the chunk in
    assert general.part_scores("SOLO GAME > Turn / Cards", "turn phases")["turn"] == (0, 0)
    assert general.part_scores("END OF GAME & FINAL SCORING", "x")["end"][0] == 2
    assert general.part_scores("the Supply > TURN OVERVIEW", "x")["turn"][0] == 2


def test_anchor_plan_covers_parts_without_toc_or_side_material():
    plan = general.anchor_plan(_db(DOC), "d", 3000, cost=lambda c: c.tokens)
    ids = {p: [c.id.rsplit(":", 1)[1] for c in cs] for p, cs in plan.items()}
    assert ids["goal"] == ["1"] and ids["setup"] == ["2"]
    assert "3" in ids["turn"] and "4" in ids["turn"] and "5" not in ids["turn"] and "7" not in ids["turn"]
    assert ids["end"] == ["6"]
    assert all("0" not in v for v in ids.values())  # the contents chunk is never an anchor


def test_anchor_plan_respects_budget():
    plan = general.anchor_plan(_db(DOC), "d", 400, cost=lambda c: c.tokens)
    flat = [c for cs in plan.values() for c in cs]
    assert sum(c.tokens for c in flat) <= 400
    assert general.anchor_plan(_db(DOC), None, 400) == {p: [] for p in general.PARTS}


def test_part_anchors_flat_and_labels():
    flat, parts = general.part_anchors(_db(DOC), "d", 3000, cost=lambda c: c.tokens)
    assert [parts[c.id] for c in flat] == sorted([parts[c.id] for c in flat], key=general.PARTS.index)
    assert set(parts.values()) <= set(general.PARTS)


def test_pure_fact_question_is_specific_but_overview_parts_keep_general():
    assert routing.classify("Скільки часу займає одна партія в Pandemic?") == "specific"
    assert routing.classify("How long does a game of Wingspan take?") == "specific"
    d = routing.classify_detail("How many people can play Carcassonne, and how do you win?")
    assert d["source"] != "fact_rule"          # a win question next to it: not decided by the fact rule
    assert routing.classify("Як грати?") == "general"
