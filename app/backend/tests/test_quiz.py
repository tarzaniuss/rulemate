"""S4.3 quiz: schema, cache, dropping of questions without a verified quote, 202 -> 200, no cerebras (fake LLM)."""
import json

from sqlalchemy import func, select

from ragrules.llm.router import estimate_tokens
from rulesapp import models as m
from rulesapp import schemas_api as S
from rulesapp.content import quiz
from rulesapp.qa import retrieval
from rulesapp.content.common import ContentGenerationError
from test_ask_api import fake_embed, fake_rerank
from test_content import P, _router_with, db, run_jobs, world  # noqa: F401  (fixtures)

import pytest


def _q(i, quote="Objective of the game text about the goal, turn phases", page=2, **kw):
    d = {"question": f"Question number {i} about the goal alpha{i} beta{i} gamma{i}?", "options": [f"a{i}", f"b{i}", f"c{i}", f"d{i}"],
         "correct_index": 1, "explanation": "because", "document_id": P + "base", "page": page, "quote": quote}
    d.update(kw)
    return d


def _gen(db, router, gid):
    return quiz.generate_quiz(db, router, gid, [], "uk", embed=fake_embed, rerank=fake_rerank)


def test_202_then_200_schema_cache(world, db):
    _, c, gid, calls, _ = world
    r = c.get(f"/api/games/{gid}/content/quiz?lang=uk")
    assert r.status_code == 202 and r.json()["kind"] == "quiz" and r.json()["job_id"]
    assert not calls
    assert run_jobs() == 1 and 2 <= len(calls) <= quiz.MAX_CALLS   # several calls over different parts of the rules
    n_calls = len(calls)
    r = c.get(f"/api/games/{gid}/content/quiz?lang=uk")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready" and body["prompt_version"] == quiz.PROMPT_VERSION
    qs = body["content"]["questions"]
    assert body["content"]["kind"] == "quiz" and 5 <= len(qs) <= quiz.MAX_QUESTIONS and body["content"]["level"] == "basic"
    for q in qs:
        assert len(q["options"]) == 4 and 0 <= q["correct_index"] < 4 and q["document_id"] == P + "base"
        assert q["quote"] and q["page"] >= 1
    for _ in range(2):
        assert c.get(f"/api/games/{gid}/content/quiz?lang=uk").status_code == 200
    assert len(calls) == n_calls                                    # cache
    assert c.get(f"/api/games/{gid}/content/quiz?lang=en").status_code == 202
    # separate key from overview
    assert c.get(f"/api/games/{gid}/content/overview?lang=uk").status_code == 202
    assert db.scalar(select(func.count()).select_from(m.Content).where(m.Content.game_id == gid)) == 1


def test_request_cap_and_provider(world):
    _, c, gid, calls, _ = world
    c.get(f"/api/games/{gid}/content/quiz")
    run_jobs()
    provider, model, messages, mct = calls[0]
    assert estimate_tokens(messages) + mct <= 16000
    assert provider != "cerebras" and model == "gemini-3.1-flash-lite"
    assert "ukrainian" in messages[0]["content"].lower()


def test_questions_without_verified_quote_are_dropped(world, db, tmp_path):
    good = [_q(i) for i in range(6)]
    bad = [_q(10, quote="completely invented sentence about dragons and wizards"),
           _q(11, document_id="other-doc"), _q(12, options=["a", "b", "c"]), _q(13, correct_index=7),
           _q(14, options=["x", "x", "y", "z"]), _q(15, quote="too short")]
    router, n = _router_with(tmp_path, [json.dumps({"questions": good + bad})])
    content, _, _ = _gen(db, router, world[2])
    assert len(content.questions) == 6 and 1 <= len(n) <= quiz.MAX_CALLS   # same reply in every call: duplicates removed
    assert all("dragons" not in q.quote for q in content.questions)


def test_page_is_corrected_to_the_fragment(world, db, tmp_path):
    # the quote is on page 2 ("Objective of the game"), the model claims page 5
    router, _ = _router_with(tmp_path, [json.dumps({"questions": [_q(i, page=5) for i in range(5)]})])
    content, _, _ = _gen(db, router, world[2])
    assert {q.page for q in content.questions} == {2}


def test_partial_quote_80_percent_threshold(world, db, tmp_path):
    ok = "Objective of the game text about the goal, nonsense1"      # 9/10 words found
    bad = "Objective of the game, nonsense1 nonsense2 nonsense3"     # 4/7 found
    qs = [_q(i) for i in range(4)] + [_q(20, quote=ok), _q(21, quote=bad)]
    router, _ = _router_with(tmp_path, [json.dumps({"questions": qs})])
    content, _, _ = _gen(db, router, world[2])
    assert len(content.questions) == 5 and not any(q.quote == bad for q in content.questions)


def test_two_calls_merge_and_dedupe_then_topup(world, db, tmp_path):
    first = json.dumps({"questions": [_q(0), _q(1), _q(2, quote="invented invented invented invented")]})
    second = json.dumps({"questions": [_q(3), _q(4), _q(5), _q(0)]})   # _q(0) is a duplicate of the first call
    router, n = _router_with(tmp_path, [first, second])
    content, g, _ = _gen(db, router, world[2])
    assert len(content.questions) == 5                                  # merged and de-duplicated
    assert len(n) == 4          # 2 calls + 1 top-up (5 < TOPUP_BELOW) that adds nothing new + 1 call translating the quotes
    assert g.info["dropped_duplicate"] >= 1 and g.info["dropped_shape"] == 1 and g.info["calls"] == 3


def test_still_fewer_after_retry_returns_fewer(world, db, tmp_path):
    one = json.dumps({"questions": [_q(0)]})
    router, n = _router_with(tmp_path, [one, one])
    content, _, _ = _gen(db, router, world[2])
    assert len(content.questions) == 1 and len(n) == 3     # 2 quiz calls + 1 call translating the quote


def test_no_verified_question_raises(world, db, tmp_path):
    nothing = json.dumps({"questions": [_q(0, quote="invented invented invented invented")]})
    router, n = _router_with(tmp_path, [nothing])
    with pytest.raises(ContentGenerationError):
        _gen(db, router, world[2])
    assert 1 <= len(n) <= quiz.MAX_CALLS                                # identical requests are not repeated


def test_fragments_come_from_several_sections(world, db, monkeypatch):
    """Each query contributes: fragments of different sections end up in the context (retrieval stubbed per query)."""
    def fake_retrieve(session, game_id, docs, q, **kw):
        i = quiz.QUERIES.index(q)
        c = retrieval.RetrievedChunk(f"c{i}", P + "base", [i + 1], f"Section {i}", f"text {i} " * 5, None, 50)
        return retrieval.RetrievalResult([c], "en", [P + "base"], "dense")
    monkeypatch.setattr(quiz.retrieval, "retrieve", fake_retrieve)
    chunks, _ = quiz.select_fragments(db, world[2], [], embed=fake_embed, rerank=fake_rerank)
    assert {c.section_path for c in chunks} >= {f"Section {i}" for i in range(len(quiz.QUERIES))}


def test_levels_have_own_cache_key_and_prompt(world):
    _, c, gid, calls, _ = world
    r = c.get(f"/api/games/{gid}/content/quiz?lang=uk")
    assert r.status_code == 202
    run_jobs()
    n_basic = len(calls)
    assert "LEVEL: beginner" in calls[0][2][0]["content"]
    # the default and an explicit "basic" share the key; another level is a separate bank with its own prompt
    assert c.get(f'/api/games/{gid}/content/quiz?lang=uk&settings={{"level":"basic"}}').status_code == 200
    r = c.get(f'/api/games/{gid}/content/quiz?lang=uk&settings={{"level":"expert"}}')
    assert r.status_code == 202
    run_jobs()
    assert all("LEVEL: expert" in x[2][0]["content"] for x in calls[n_basic:])
    body = c.get(f'/api/games/{gid}/content/quiz?lang=uk&settings={{"level":"expert"}}').json()
    assert body["status"] == "ready" and body["content"]["level"] == "expert"
    # an unknown level falls back to the default bank
    assert c.get(f'/api/games/{gid}/content/quiz?lang=uk&settings={{"level":"nope"}}').status_code == 200


def test_translate_missing_translates_foreign_quotes_and_keeps_failures(monkeypatch):
    """Quotes from documents in another language get a checked translation; a rejected one keeps only the original."""
    qs = [S.QuizQuestion(question="q1", options=["a", "b", "c", "d"], correct_index=0, document_id="en-doc", page=1,
                         quote="Each player draws 7 cards."),
          S.QuizQuestion(question="q2", options=["a", "b", "c", "d"], correct_index=0, document_id="uk-doc", page=1,
                         quote="Кожен гравець бере 7 карт."),
          S.QuizQuestion(question="q3", options=["a", "b", "c", "d"], correct_index=0, document_id="en-doc", page=2,
                         quote="Score 3 points per road tile.")]
    sent = []

    def fake_translate(router, model, quotes, lang_name, known=None):
        sent.append(list(quotes))
        return ["Кожен гравець бере 7 карт.", "Отримайте 5 очок за тайл дороги."]     # the second changes a number

    monkeypatch.setattr(quiz.quote_translation, "translate_quotes", fake_translate)
    out, ok, bad = quiz.translate_missing(None, "m", qs, {"uk-doc"}, "uk", {})
    assert sent == [["Each player draws 7 cards.", "Score 3 points per road tile."]]   # the Ukrainian quote is not sent
    assert out[0].quote_translation == "Кожен гравець бере 7 карт." and out[0].translation_checked is True
    assert out[1].quote_translation is None
    assert out[2].quote_translation is None and (ok, bad) == (1, 1)
