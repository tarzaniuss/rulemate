"""'Explain the game terms' (no specific term): routing, planner type, glossary-first seeds, prompt branch. No models."""
import json
from types import SimpleNamespace as NS

import pytest

from rulesapp.qa import generation as g, general, planner, retrieval, routing, service, terms

from test_routing import _c, _db, stub_embed
from test_select_context import GAME, _patch

PHRASES = ["поясни мені ігрові терміни", "що означають терміни", "Поясни терміни цієї гри", "glossary",
           "explain the terminology", "explain the game terms", "What are the key terms in this game?",
           "Wyjaśnij terminy z tej gry"]
NOT_TERMS = ["що таке жетон влади", "what is a power counter", "Що означає термін «стримування» на картці?",
             "How many cards do I draw?", "How to play?", "What do I do on my turn?", "Як підготувати гру?",
             "explain the game", "Explain the rules in terms of points 3"]


@pytest.mark.parametrize("q", PHRASES)
def test_terms_overview_rules_and_routing(q):
    assert general.is_terms_overview(q)
    assert routing.rules_class(q) == "terms"
    assert routing.classify(q, None) == "terms"
    d = routing.classify_detail(q, stub_embed)
    assert d["class"] == "terms" and d["source"] == "rules"
    assert not general.needs_rewrite(q)


@pytest.mark.parametrize("q", NOT_TERMS)
def test_other_questions_are_not_terms(q):
    assert not general.is_terms_overview(q)
    assert routing.classify(q, None) != "terms"


def test_specific_term_question_still_a_term_question():
    assert terms.detect_term_question("що таке жетон влади") == "жетон влади"
    assert routing.classify("що таке жетон влади", None) == "specific"


def test_planner_accepts_terms_overview_type():
    body = json.dumps({"standalone_question": "поясни терміни", "type": "terms_overview", "term": None,
                       "queries": ["glossary", "key terms"], "documents": []})
    p = planner.parse(body, set())
    assert p is not None and p.type == "terms_overview"
    assert "terms_overview" in planner.SYSTEM
    assert planner.build_messages("q", [], "Game", ["en"], [("d", "Rules", "base")]) is not None


# ------------------------------------------------------------------------------------------------ seeds
def _doc(with_glossary=True):
    rows = [
        _c(0, [1], "RULES", "Contents ........ 1\nSetup ........ 3\nGameplay ........ 5\nGlossary ........ 12", 40),
        _c(1, [3], "SETUP", "1 Place the board. Each player takes a Supply Pile and a Home Base.", 50),
        _c(2, [5], "GAMEPLAY", "On your turn choose one action. Players take turns clockwise.", 50),
        _c(3, [6], "GAMEPLAY > Details", "Some unrelated detail about enclosures.", 50),
        _c(4, [9], "SCORING", 'The "Reputation" track is also called "Fame". Your Home Base is known as "Camp".', 50),
    ]
    rows += [_c(20 + i, [30 + i], "CREDITS", "Thanks to everyone who played.", 50) for i in range(6)]
    if with_glossary:
        rows += [_c(5, [12], "GLOSSARY", "Supply Pile: the face-down deck you draw from.", 50),
                 _c(6, [13], "GLOSSARY > Terms", "Home Base: the board in front of you.", 50),
                 _c(7, [14], "INDEX", "Supply 3, 5, 9, 12, 14, 15, 16, 18, 22, 23, 24, 25, 30 40 41 42", 50)]
    return rows


def test_seeds_prefer_glossary_and_defining_passages():
    plan = general.terms_seed_plan(_db(_doc()), ["d"], 400)
    labels = {c.id.rsplit(":", 1)[1]: lab for c, lab in plan}
    assert labels["5"] == "glossary" and labels["6"] == "glossary"
    assert labels["1"] == "setup" and labels["2"] == "turn"
    assert "0" not in labels                                   # table of contents never
    assert "7" not in labels                                   # an index page of bare numbers
    assert sum(c.tokens for c, _ in plan) <= 400
    assert [c.pages[0] for c, _ in plan] == sorted(c.pages[0] for c, _ in plan)       # page order


def test_glossary_gets_priority_when_budget_is_tight():
    got = general.terms_seeds(_db(_doc()), ["d"], 200)
    ids = {c.id.rsplit(":", 1)[1] for c in got}
    assert {"5", "6"} <= ids and sum(c.tokens for c in got) <= 200


def test_without_glossary_defining_passages_are_used():
    plan = general.terms_seed_plan(_db(_doc(False)), ["d"], 1000)
    labels = {c.id.rsplit(":", 1)[1]: lab for c, lab in plan}
    assert "glossary" not in labels.values()
    assert labels["4"] == "definitions" and labels["1"] == "setup"
    assert general.definition_score(_doc(False)[4].text) >= 2 and general.definition_score("Take two cards.") == 0


def test_seeds_never_the_whole_document():
    rows = [_c(i, [i + 1], "GAMEPLAY > Details", 'Terms "Alpha" and "Beta" are called "Gamma" here.', 100) for i in range(10)]
    got = general.terms_seeds(_db(rows), ["d"], 100000)
    assert sum(c.tokens for c in got) <= 0.6 * 1000


# ------------------------------------------------------------------------------------------------ prompt
def test_terms_prompt_branch_and_version():
    chunks = [retrieval.RetrievedChunk("d:structural:5", "d", [12], "GLOSSARY", "Supply Pile: the deck.", None, 20)]
    msgs, _ = g.build_messages("поясни терміни", chunks, "uk", mode="terms")
    s = msgs[0]["content"]
    assert "16. TERMS OVERVIEW" in s and "Back EVERY term with a citation" in s and "Ukrainian" in s
    assert "15. INVENTORY" not in s                         # no coverage step for this mode
    assert "16. TERMS OVERVIEW" not in g.build_messages("q", chunks, "uk", mode="general")[0][0]["content"]
    assert "16. TERMS OVERVIEW" not in g.build_messages("q", chunks, "uk", mode=None)[0][0]["content"]
    assert g.PROMPT_VERSION == "app-answer-v14" and g.TERMS_PROMPT_VERSION == "app-answer-v15-terms"
    big = g.build_messages("q", chunks, "uk", mode="terms", cap=16000, coverage=True)[0][0]["content"]
    assert "15. INVENTORY" not in big
    assert not g.coverage_active(16000, "terms", False, True)


# ------------------------------------------------------------------------------------------------ select_context
def test_select_context_terms_branch_without_search(monkeypatch):
    calls = []
    _patch(monkeypatch, calls)
    seen = {}

    def seeds(db, docs, budget, cost=None):
        seen["budget"] = budget
        return [retrieval.RetrievedChunk("gl", "d", [12], "GLOSSARY", "Supply Pile: x", None, 50)]
    monkeypatch.setattr(general, "terms_seeds", seeds)
    s = service.select_context(None, None, GAME, "поясни мені ігрові терміни", "поясни мені ігрові терміни", [], "uk")
    assert s.is_terms and not (s.is_general or s.is_term or s.is_seq or s.is_seq_q)
    assert [c.id for c in s.res.chunks] == ["gl"] and s.route == "terms" and calls == []
    assert 0 < seen["budget"] < 6000 - 1600


def test_select_context_terms_with_planner_and_fallback(monkeypatch):
    calls = []
    _patch(monkeypatch, calls)
    monkeypatch.setattr(general, "terms_seeds", lambda *a, **k: [retrieval.RetrievedChunk("gl", "d", [1], "G", "t", None, 5)])
    plan = planner.Plan("explain the game terms", "terms_overview", None, ["glossary"], [])
    assert service.select_context(None, None, GAME, "explain the game terms", "explain the game terms", [], "en",
                                  plan=plan).is_terms
    plan = planner.Plan("explain the terminology", "term", "terminology", ["x"], [])        # wrong planner type: rules win
    assert service.select_context(None, None, GAME, "explain the terminology", "explain the terminology", [], "en",
                                  plan=plan).is_terms
    monkeypatch.setattr(general, "terms_seeds", lambda *a, **k: [])                         # nothing to build from
    s = service.select_context(None, None, GAME, "glossary", "glossary", [], "en")
    assert not s.is_terms and [c.id for c in s.res.chunks] == ["r1"]


def test_other_classes_unchanged(monkeypatch):
    calls = []
    _patch(monkeypatch, calls)
    monkeypatch.setattr(general, "terms_seeds", lambda *a, **k: pytest.fail("terms seeds used"))
    assert service.select_context(None, None, GAME, "How to play?", "How to play?", [], "en").is_general
    t = service.select_context(None, None, GAME, "what is a power counter", "what is a power counter", [], "en")
    assert t.is_term and not t.is_terms


def test_documents_share_one_budget():
    a = [_c(i, [i + 1], "GLOSSARY", "Alpha: a thing.", 100) for i in range(4)]
    b = [NS(**{**c.__dict__, "id": f"e:structural:{i}", "document_id": "e"}) for i, c in enumerate(a)]
    it = iter([a, a, b, b])                       # per document: the chunk query, then the one of anchor_plan
    got = general.terms_seeds(NS(scalars=lambda stmt: next(it)), ["d", "e"], 450)
    assert sum(c.tokens for c in got) <= 450
    assert sum(c.tokens for c in got) <= 450


# ------------------------------------------------------------------------------------------------ key concepts of the game model
def _model_db(chunks, concepts, complete=True):
    row = NS(json={"game_model": {"key_concepts": concepts}}) if complete else None
    by = {c.id: c for c in chunks}
    return NS(scalars=lambda stmt: list(chunks)), row, by


def _kc(name, ids, role="Що це для гри."):
    return {"name_as_in_rules": name, "plain_ukrainian_name": name + " (укр)", "role_in_play": role, "source_chunk_ids": ids}


@pytest.fixture
def model(monkeypatch):
    from rulesapp.understanding import store
    state = {}
    monkeypatch.setattr(store, "best_game_model", lambda db, g, d, lang="uk": state.get("row"))
    return state


def _rows():
    return [_c(i, [i + 1], "RULES", f"Term{i} is something you use in play. Text of chunk {i}.", 100) for i in range(8)]


def test_concepts_used_and_each_gets_its_excerpt(model):
    rows = _rows()
    cs = [_kc(f"Term{i}", [f"d:structural:{i}", f"d:structural:{(i + 1) % 8}"]) for i in range(6)]
    model["row"] = NS(json={"game_model": {"key_concepts": cs}})
    chunks, concepts = general.terms_concept_plan(_db(rows), 1, "d", 5000, cost=lambda c: c.tokens)
    assert [c["name"] for c in concepts] == [f"Term{i}" for i in range(6)]          # all, in the model's order
    got = {c.id for c in chunks}
    assert all(set(c["chunk_ids"]) <= got and c["chunk_ids"] for c in concepts)     # every concept has its excerpt
    assert all(c["chunk_ids"][0].endswith(f":{i}") for i, c in enumerate(concepts))  # the chunk with the term comes first
    assert [c.pages[0] for c in chunks] == sorted(c.pages[0] for c in chunks)
    block = general.terms_concept_block(concepts)
    assert block.count("\n- ") == 6 and "Term3 (Term3 (укр)): Що це для гри. [excerpts: page 4" in block


def test_concepts_budget_respected_and_unfit_concepts_dropped(model):
    rows = _rows()
    cs = [_kc(f"Term{i}", [f"d:structural:{i}"]) for i in range(8)]
    model["row"] = NS(json={"game_model": {"key_concepts": cs}})
    seen = {}
    chunks, concepts = general.terms_concept_plan(_db(rows), 1, "d", 450, cost=lambda c: c.tokens,
                                                  guide_cost=lambda t: seen.setdefault("t", t) and 100)
    assert sum(c.tokens for c in chunks) <= 350 and len(chunks) == 3 and len(concepts) == 3
    assert "Term7" in seen["t"]                                  # the guide is reserved for ALL concepts
    assert all(c["chunk_ids"] for c in concepts)
    assert general.terms_concept_plan(_db(rows), 1, "d", 150, cost=lambda c: c.tokens) is None     # < TERMS_CONCEPT_MIN fit


def test_concepts_fallback_cases(model):
    rows = _rows()
    assert general.terms_concept_plan(_db(rows), 1, "d", 5000) is None                   # no complete model
    model["row"] = NS(json={"game_model": {"key_concepts": [_kc("Term0", ["d:structural:0"])]}})
    assert general.terms_concept_plan(_db(rows), 1, "d", 5000) is None                   # too few concepts
    model["row"] = NS(json={"game_model": {"key_concepts": [_kc(f"Term{i}", [f"d:structural:{i}"]) for i in range(5)]}})
    assert general.terms_concept_plan(_db(rows), 1, "d", 5000, lang="en") is None        # model is for another language
    assert general.terms_concept_plan(None, 1, "d", 5000) is None and general.terms_concept_plan(_db(rows), 1, None, 5000) is None


def test_select_context_uses_concepts_then_falls_back(monkeypatch):
    calls = []
    _patch(monkeypatch, calls)
    ch = [retrieval.RetrievedChunk("c1", "d", [3], "S", "Term1 text", None, 50)]
    monkeypatch.setattr(general, "terms_seeds", lambda *a, **k: pytest.fail("seeds used"))
    monkeypatch.setattr(general, "terms_concept_plan", lambda *a, **k: (ch, [
        {"name": "Term1", "plain": "т1", "role": "роль", "chunk_ids": ["c1"], "pages": [3]}]))
    s = service.select_context(None, None, GAME, "поясни мені ігрові терміни", "поясни мені ігрові терміни", [], "uk")
    assert s.is_terms and [c.id for c in s.res.chunks] == ["c1"] and "Term1 (т1): роль" in s.terms_guide
    monkeypatch.setattr(general, "terms_concept_plan", lambda *a, **k: None)
    monkeypatch.setattr(general, "terms_seeds", lambda *a, **k: ch)
    s = service.select_context(None, None, GAME, "поясни мені ігрові терміни", "поясни мені ігрові терміни", [], "uk")
    assert s.is_terms and s.terms_guide == ""


def test_terms_prompt_lists_concept_rule():
    s = g.build_messages("q", [], "uk", mode="terms")[0][0]["content"]
    assert "exactly one item for EACH listed concept" in s and "do not add terms of your own" in s
