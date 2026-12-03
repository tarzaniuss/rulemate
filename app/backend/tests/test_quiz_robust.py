"""Quiz robustness: JSON failure classes, partial validity, several small calls with merge/dedupe, per-question
support check, text checks on stored JSON (no AttributeError), keep-previous. RULESAPP_LLM=fake, stub transports."""
import json
import re
import zlib

import numpy as np
import pytest

import rulesapp.jobs  # noqa: F401  (import order)
from ragrules.llm.router import Router, TransportResult
from rulesapp import models as m
from rulesapp import schemas_api as S
from rulesapp.content import common, quality, quiz, service, support
from rulesapp.content.common import ContentGenerationError
from rulesapp.deps import LIMITS_SYSTEM
from rulesapp.qa import ordering
from test_ask_api import fake_embed, fake_rerank
from test_content import P, _router_with, db, world  # noqa: F401  (fixtures)
from test_quiz import _q


def _gen(db, router, gid):
    """Like test_quiz._gen but with the world's Qdrant: all six fragments are found, so the context is split into 2 calls."""
    return quiz.generate_quiz(db, router, gid, [], "uk", embed=fake_embed, rerank=fake_rerank,
                              qdrant=service.PROVIDERS["qdrant"])


# ------------------------------------------------------------------ JSON failure classes (lenient parse + salvage)
def _valid(n=3):
    return json.dumps({"questions": [_q(i) for i in range(n)]}, ensure_ascii=False)


@pytest.mark.parametrize("name,text,expected", [
    ("code fence", "```json\n" + _valid(3) + "\n```", 3),
    ("reasoning text before and after", "Here is the quiz:\n" + _valid(3) + "\nHope it helps!", 3),
    ("trailing comma", _valid(3)[:-2] + ",]}", 3),
    ("unicode escapes", json.dumps({"questions": [_q(i, question=f"Питання {i} про мету гри?") for i in range(3)]}), 3),
])
def test_lenient_parse_recovers_known_failure_classes(name, text, expected):
    obj = quiz.LLMQuiz.model_validate(common._extract_json(text))
    assert len(obj.questions) == expected


def test_salvage_truncated_reply_keeps_complete_questions():
    t = _valid(4)
    cut = t[: t.rindex('{"question"') + 40]                 # the 4th question is cut in the middle
    assert len(common.salvage_list(cut, quiz.LLMQuiz).questions) == 3


def test_salvage_repairs_an_object_that_lost_its_opening_brace():
    items = [json.dumps(_q(i)) for i in range(3)]
    broken = '{"questions": [' + items[0] + ", " + items[1][1:] + ", " + items[2][1:] + "]}"
    with pytest.raises(ValueError):
        json.loads(broken)
    assert len(common.salvage_list(broken, quiz.LLMQuiz).questions) == 3


def test_reply_cut_by_reasoning_budget_is_a_retry_with_a_shorter_request(world, db, tmp_path):
    """finish_reason=length with nothing usable: the retry message asks for a SHORTER reply (not just 'valid JSON')."""
    seen = []

    def tr(provider, model, messages, mct, temp, effort, rf):
        seen.append(messages[-1]["content"])
        if len(seen) == 1:
            return TransportResult(text='{"questions": [{"question": "cut', prompt_tokens=10, completion_tokens=2000,
                                   finish_reason="length")
        return TransportResult(text=_valid(2), prompt_tokens=10, completion_tokens=10)

    r = Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr, clock=lambda: 0.0, sleep=lambda s: None,
               mode="system")
    g = common.generate_json(r, "content", [{"role": "user", "content": "x"}], quiz.LLMQuiz, "app_quiz", 1000)
    assert g.retried and len(g.obj.questions) == 2 and "cut off" in seen[1] and "shorter" in seen[1]


def test_completion_budget_has_room_for_hidden_thinking(world):
    """The big-cap model (Gemini, thinks 1600-1900 tokens before answering) gets BIG_COMPLETION, not the former 2000."""
    _, c, gid, calls, _ = world
    c.get(f"/api/games/{gid}/content/quiz")
    from test_content import run_jobs
    run_jobs()
    assert calls and all(x[3] == quiz.BIG_COMPLETION for x in calls if x[1].startswith("gemini"))
    assert quiz.BIG_COMPLETION >= 2500 + 1900


# ------------------------------------------------------------------ several calls, partial validity
def test_one_failed_call_does_not_lose_the_other_calls_questions(world, db, tmp_path):
    late = json.dumps({"questions": [_q(i, quote="Game end text about the goal, turn phases", page=5) for i in range(5)]})
    seq = ["not json at all", "still not json", late]          # the quote is in the LAST part of the rules (its own call)
    router, n = _router_with(tmp_path, seq)
    content, g, _ = _gen(db, router, world[2])
    assert len(content.questions) == 5 and g.info["failures"]       # call 1 failed twice (invalid JSON), a later call delivered


def test_all_calls_invalid_raises_content_generation_error(world, db, tmp_path):
    router, _ = _router_with(tmp_path, ["not json"])
    with pytest.raises(ContentGenerationError):
        _gen(db, router, world[2])


def test_only_invalid_questions_are_dropped(world, db, tmp_path):
    qs = [_q(i) for i in range(6)] + [
        _q(10, explanation=""), _q(11, explanation=None), _q(12, options=["a", "b", "c"]), _q(13, correct_index=4),
        _q(14, options=["x", "x", "y", "z"]), _q(15, quote="invented invented invented invented")]
    router, _ = _router_with(tmp_path, [json.dumps({"questions": qs})])
    content, g, _ = _gen(db, router, world[2])
    assert len(content.questions) == 6 and g.info["dropped_shape"] >= 6


def test_split_groups_cover_all_chunks_in_document_order(world, db):
    chunks, _ = quiz.select_fragments(db, world[2], [], embed=fake_embed, rerank=fake_rerank)
    ranks = ordering.document_ranks(db, world[2])
    chunks = [c for c in chunks]
    groups = quiz.split_groups(chunks, ranks, 2)
    if len(chunks) >= 4:
        assert len(groups) == 2 and {c.id for g in groups for c in g} == {c.id for c in chunks}
        first = max(ordering.chunk_key(c, ranks) for c in groups[0])
        assert all(ordering.chunk_key(c, ranks) > first for c in groups[1])
    assert len(quiz.split_groups(chunks[:3], ranks, 2)) == 1       # too little text: one call


def test_duplicate_detection():
    def q(text, quote="some quote text here"):
        return S.QuizQuestion(question=text, options=["a", "b", "c", "d"], correct_index=0, document_id="d", page=1, quote=quote)
    kept = [q("How many cards does each player draw at the start of the game?")]
    assert quiz._is_duplicate(q("how many cards does each player draw at the start of the game"), kept)
    assert quiz._is_duplicate(q("How many cards does a player draw at the start of the game?"), kept)             # >= 0.8 shared words
    assert not quiz._is_duplicate(q("When does the game end and who wins the game?"), kept)
    assert quiz._is_duplicate(q("How many cards does each player get at start?", "some quote text here"), kept)      # same quote, >= 0.5
    assert not quiz._is_duplicate(q("What is the maximum hand size in this game?", "other quote text"), kept)


# ------------------------------------------------------------------ support check (deterministic bag-of-words embedder)
def bow_embed(texts):
    """Hashing bag-of-words vectors: cosine = shared-vocabulary overlap; enough to test the logic of the check."""
    out = np.zeros((len(texts), 256), dtype=np.float32)
    for i, t in enumerate(texts):
        for w in re.findall(r"\w+", t.lower()):
            out[i, zlib.crc32(w.encode()) % 256] += 1.0
    return out


def sq(question, options, correct, explanation, quote):
    return S.QuizQuestion(question=question, options=options, correct_index=correct, explanation=explanation,
                          document_id="d", page=1, quote=quote)


QUOTE = "Each player draws seven cards at the start of the game and the youngest player goes first."


def test_check_quiz_keeps_supported_drops_unsupported_and_ambiguous():
    good = sq("How many cards does each player draw at the start of the game?",
              ["seven cards", "two coins", "a dragon token", "the whole deck"], 0,
              "Each player draws seven cards at the start of the game.", QUOTE)
    wrong_answer = sq("What animal lives in the river?", ["elephants", "seven cards", "giraffe", "lion"], 0,
                      "Elephants live there.", QUOTE)
    ambiguous = sq("Who goes first at the start of the game?",
                   ["a random stranger on the river", "the youngest player goes first", "nobody", "whoever"], 0,
                   "A stranger.", QUOTE)
    kept, summary, rep = support.check_quiz([good, wrong_answer, ambiguous], bow_embed, threshold=0.45, margin=0.05)
    assert [q.question for q in kept] == [good.question]
    assert {r["verdict"] for r in rep} == {"ok", "answer_unsupported", "ambiguous"}
    assert summary.dropped >= 2 and summary.sentences >= 3 and summary.unsupported_before >= 2


def test_check_quiz_drops_only_the_unsupported_explanation_sentence():
    q = sq("How many cards does each player draw at the start of the game?",
           ["seven cards", "two coins", "a dragon token", "the whole deck"], 0,
           "Each player draws seven cards at the start of the game. Then every zebra gets 12 giraffe coins.", QUOTE)
    kept, summary, rep = support.check_quiz([q], bow_embed, threshold=0.45)
    assert len(kept) == 1 and "seven cards" in kept[0].explanation and "zebra" not in kept[0].explanation
    assert rep[0]["explanation"] == "dropped" and summary.dropped == 1


def test_generate_quiz_applies_the_support_check(world, db, tmp_path, monkeypatch):
    monkeypatch.setattr(support, "ENABLED", True)
    # six questions rest on the page text; the answers do not follow from the quote -> bag-of-words support drops them
    bad_q = [_q(i, options=[f"qq{i}x qq{i}y", f"qq{i}z", f"qq{i}u", f"qq{i}v"], explanation=f"zz{i}a zz{i}b zz{i}c") for i in range(6)]
    monkeypatch.setattr(quiz, "support_encoder", lambda: bow_embed)
    router, _ = _router_with(tmp_path, [json.dumps({"questions": bad_q})])
    with pytest.raises(ContentGenerationError):
        _gen(db, router, world[2])


# ------------------------------------------------------------------ text checks on stored quiz JSON
def stored(**over):
    q = {"question": "Скільки карт отримує кожен гравець на початку гри?", "options": ["Сім карт", "Дві карти", "Три карти", "Десять карт"],
         "correct_index": 0, "explanation": "Кожен гравець бере сім карт на початку гри.", "document_id": "d", "page": 1,
         "quote": "Each player draws seven cards at the start of the game."}
    q.update(over)
    return q


def test_text_problems_accept_stored_json_dicts():
    """AttributeError ('dict' object has no attribute 'questions') on stored quiz rows."""
    js = {"kind": "quiz", "questions": [stored() for _ in range(6)]}
    assert quality.text_problems("quiz", js, "uk") == {}
    assert quality.assess("quiz", js, "uk")[0] is True
    assert support.language_truncation("quiz", js, "uk")[1] == []
    assert support.card_mixed_script("quiz", js) == []
    assert quality.visible_text("quiz", js)


@pytest.mark.parametrize("over,key", [
    ({"explanation": "Кожен гравець бере сім карт на початку і"}, "truncation"),
    ({"options": ["Сім карт", "Дві карти", "Три карти,", "Десять карт"]}, "truncation"),
    ({"question": "Скільки карт отримує кожен гравець на початку (гри?"}, "truncation"),
    ({"options": ["Сiм карт", "Дві карти", "Три карти", "Десять карт"]}, "homoglyphs"),         # Latin i inside a Cyrillic word
])
def test_quiz_gate_detects_truncation_and_mixed_script(over, key):
    js = {"kind": "quiz", "questions": [stored(**over)] + [stored() for _ in range(5)]}
    assert key in quality.text_problems("quiz", js, "uk")
    assert quality.assess("quiz", js, "uk")[0] is False


def test_quiz_gate_detects_foreign_words():
    js = {"kind": "quiz", "questions": [stored(question="Скільки Quarterly Report Tokens отримує гравець?")] + [stored() for _ in range(5)]}
    p = quality.text_problems("quiz", js, "uk", "Each player draws seven cards.", "Dominion")
    assert "foreign" in p


def test_unsupported_share_is_not_a_quiz_gate_failure():
    js = {"kind": "quiz", "questions": [stored() for _ in range(6)],
          "support": {"threshold": 0.6, "sentences": 10, "dropped": 5, "dropped_share": 0.5}}
    assert quality.text_problems("quiz", js, "uk") == {}


def test_per_question_text_problem_drops_that_question_only(world, db, tmp_path, monkeypatch):
    monkeypatch.setattr(quality, "TEXT_CHECKS", True)
    ua = ["Сім карт", "Дві карти", "Три карти", "Десять карт"]
    bad = _q(0, question="Скільки карт отримує кожен гравець на початку гри (чи", explanation="Це сказано в правилах гри.", options=ua)
    uniq = ["синій червоний зелений жовтий чорний", "дерев'яний кам'яний залізний золотий срібний",
            "швидкий повільний гучний тихий обережний", "північний південний східний західний центральний",
            "великий малий середній довгий короткий", "старий новий молодий давній сучасний"]
    good = [_q(i, question=f"Скільки карт отримує {u} гравець на початку гри?", explanation="Це сказано в правилах гри.", options=ua)
            for i, u in enumerate(uniq, 1)]
    router, _ = _router_with(tmp_path, [json.dumps({"questions": [bad] + good}, ensure_ascii=False)])
    content, g, _ = _gen(db, router, world[2])
    assert all("(чи" not in q.question for q in content.questions) and g.info["dropped_text"] >= 1


# ------------------------------------------------------------------ keep-previous
def test_failed_quiz_generation_keeps_previous_complete_row(world, db, tmp_path):
    gid = world[2]
    k_old = service.cache_key(gid, "quiz", sorted(service.resolve(db, gid, "quiz", [], {}, "uk")[1]), {}, "uk", "app-quiz-v5")
    old = m.Content(game_id=gid, kind=m.ContentKind.quiz, cache_key=k_old, lang="uk", model="x", provider="y",
                    prompt_version="app-quiz-v5",
                    json={"kind": "quiz", "questions": [stored() for _ in range(8)], "quality": {"complete": True, "sections": 8}})
    db.add(old)
    db.commit()
    router, _ = _router_with(tmp_path, ["not json"])
    key, _s = service.resolve(db, gid, "quiz", [], {}, "uk")
    row = service.run_generation(db, router, gid, "quiz", [], "uk", key)
    assert row.json["quality"]["kept_previous"] and len(row.json["questions"]) == 8 and row.prompt_version == "app-quiz-v5"
