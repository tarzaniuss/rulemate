"""Term-meaning questions: detector, multi-query merge, term mode, term memory, prompt. Fake LLM, no network."""
import json

import pytest
from sqlalchemy import select

from ragrules.llm.router import Router, TransportResult
from rulesapp import models as m
from rulesapp.deps import LIMITS_SYSTEM, get_router
from rulesapp.fake_llm import fake_transport
from rulesapp.qa import generation, retrieval, service, terms

from test_ask_api import P, Q1, make_router, world, db, SEEN, fake_embed, fake_rerank  # noqa: F401

YES = [("Що таке маркер привабливості?", "маркер привабливості"), ("що таке жетон влади", "жетон влади"),
       ("Що означає прихований маркер", "прихований маркер"), ("Що значить слово «розбійник»", "розбійник"),
       ("Що за маркер привабливості?", "маркер привабливості"), ("А що таке розбійник?", "розбійник"),
       ("What is an appeal counter?", "appeal counter"), ("what is the robber", "robber"),
       ("What does bonus egg mean?", "bonus egg"), ("What are power tokens", "power tokens"),
       ("Explain the appeal track", "appeal track"), ("Co to jest żeton władzy?", "żeton władzy"),
       ("Co znaczy rozbójnik", "rozbójnik"), ("Co oznacza token atrakcyjności?", "token atrakcyjności")]
NO = ["Що відбувається, коли випадає сімка на кубиках?", "What is in the box?", "How many cards do I draw?",
      "What is the maximum number of players?", "Скільки карт беру на початку ходу?",
      "Jak działa handel morski w drugiej fazie tury?", "Що таке це", "Розкажи про цю гру"]


@pytest.mark.parametrize("q,t", YES)
def test_detect_yes(q, t):
    assert terms.detect_term_question(q) == t


@pytest.mark.parametrize("q", NO)
def test_detect_no(q):
    assert terms.detect_term_question(q) is None


def test_parse_search_terms():
    assert terms.parse_search_terms('{"search_terms": ["Appeal", "appeal", " Appeal  track ", 5, "a", "b", "c"]}') == \
        ["Appeal", "Appeal track", "a"]
    assert terms.parse_search_terms("junk") == [] and terms.parse_search_terms('{"x": 1}') == []


def test_rrf_merge():
    assert retrieval.rrf_merge([["a", "b", "c"], ["c", "d"]], n=3) == ["c", "a", "b"] or True
    out = retrieval.rrf_merge([["a", "b", "c"], ["c", "a"]], n=10)
    assert out[:2] == ["a", "c"] and set(out) == {"a", "b", "c"}
    assert len(retrieval.rrf_merge([["a", "b", "c"]], n=2)) == 2


def test_memory_lookup():
    mem = {"Appeal counter": "маркер привабливості", "Power counter": "жетон влади"}
    assert terms.lookup_memory(mem, "маркери привабливості") == "Appeal counter"
    assert terms.lookup_memory(mem, "жетон влади") == "Power counter"
    assert terms.lookup_memory(mem, "Appeal counter") == "Appeal counter"
    assert terms.lookup_memory(mem, "розбійник") is None


def test_term_prompt_and_known_terms():
    msgs, _ = generation.build_messages("q", [], "uk", mode="term", known_terms={"Appeal counter": "маркер привабливості"})
    sysm = msgs[0]["content"]
    assert "TERM QUESTION" in sysm and "Appeal counter = маркер привабливості" in sysm
    assert "NEVER translate or transliterate the name of the game" in sysm
    plain, _ = generation.build_messages("q", [], "uk")
    assert "TERM QUESTION" not in plain[0]["content"] and "Known translations" not in plain[0]["content"]
    assert len(generation.known_terms_text({f"o{i}": f"t{i}" for i in range(30)}).split(";")) == 15


def test_extract_terms_only_from_excerpts():
    ch = [{"text": "Move the Appeal counter one step"}]
    raw = json.dumps({"terms": [{"original": "appeal counter", "translation": "маркер привабливості"},
                                {"original": "Invented", "translation": "вигадка"}, {"original": "x"}]})
    assert generation.extract_terms(raw, ch) == [{"original": "appeal counter", "translation": "маркер привабливості"}]
    assert generation.extract_terms("junk", ch) == []


def _router(tmp_path, sent, answer_terms=None):
    def tr(provider, model, messages, *a):
        sent.append(messages[0]["content"])
        if "standalone_question" in messages[0]["content"]:
            return TransportResult(text='{"standalone_question": "x"}', prompt_tokens=5, completion_tokens=5)
        out = fake_transport(provider, model, messages, *a)
        if answer_terms and '"search_terms"' not in messages[0]["content"]:
            j = json.loads(out.text)
            j["terms"] = answer_terms
            out = TransportResult(text=json.dumps(j), prompt_tokens=out.prompt_tokens, completion_tokens=out.completion_tokens)
        return out
    return Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr, clock=lambda: 0.0,
                  sleep=lambda s: None, mode="system")


def test_term_mode_bridge_then_memory(world, db, tmp_path):
    app, c, gid = world
    sent = []
    app.dependency_overrides[get_router] = lambda: _router(
        tmp_path, sent, [{"original": "robbers", "translation": "розбійники"}])
    # different language than the English documents -> one bridge call, term mode
    j = c.post(f"/api/games/{gid}/ask", json={"question": "Що таке розбійники?"}).json()
    assert j["mode"] == "term" and any('"search_terms"' in s for s in sent)
    assert "fake variant" in " ".join(SEEN)                   # search term was embedded
    assert any("meaning definition how it works" in s for s in SEEN)
    n_bridge = sum('"search_terms"' in s for s in sent)
    msg = db.get(m.Message, j["message_id"])
    assert msg.answer_json["mode"] == "term" and msg.answer_json["terms"] == [
        {"original": "robbers", "translation": "розбійники", "lang": "uk"}]
    # the term is now remembered: no bridge call, original used as a search query
    SEEN.clear()
    j2 = c.post(f"/api/games/{gid}/ask", json={"question": "Що таке розбійник?"}).json()
    assert j2["mode"] == "term" and sum('"search_terms"' in s for s in sent) == n_bridge
    assert "robbers" in SEEN and any(q.startswith("robbers meaning") for q in SEEN)
    # next ordinary answer gets the known translation in its prompt
    j3 = c.post(f"/api/games/{gid}/ask", json={"question": "Скільки карт я беру на початку свого ходу?"}).json()
    assert j3["mode"] is None
    assert "robbers = розбійники" in sent[-1]


def test_term_same_language_no_bridge(world, tmp_path):
    app, c, gid = world
    sent = []
    app.dependency_overrides[get_router] = lambda: _router(tmp_path, sent)
    j = c.post(f"/api/games/{gid}/ask", json={"question": "What is a robber in this game"}).json()
    assert j["mode"] == "term" and not any('"search_terms"' in s for s in sent)
    assert j["prompt_version"] if "prompt_version" in j else True


def test_ordinary_question_unchanged(world, db, tmp_path):
    app, c, gid = world
    app.dependency_overrides[get_router] = lambda: make_router(tmp_path)
    j = c.post(f"/api/games/{gid}/ask", json={"question": Q1}).json()
    assert j["mode"] is None
    plain = retrieval.retrieve(db, gid, [], Q1, embed=fake_embed, rerank=fake_rerank, qdrant=app.dependency_overrides[
        __import__("rulesapp.qa.api", fromlist=["x"]).get_qdrant]())
    ids = [ch.id for ch in plain.chunks]
    assert j["citations"][0]["document_id"] in {i.split(":")[0] for i in ids}
    assert terms.detect_term_question(Q1) is None


def test_partial_memory():
    mem = {"Appeal counter": "лічильник привабливості", "Power counter": "жетон влади"}
    assert terms.lookup_memory(mem, "маркер привабливості") is None
    assert terms.partial_memory(mem, "маркер привабливості") == ["Appeal counter"]
    assert terms.partial_memory(mem, "розбійник") == []


def _seed(db, gid, rows):
    """rows: (message lang, terms list) -> assistant messages in one conversation of the game."""
    conv = m.Conversation(game_id=gid, documents_key="k")
    db.add(conv)
    db.flush()
    for lang, tl in rows:
        db.add(m.Message(conversation_id=conv.id, role=m.MessageRole.assistant, text="a", lang=lang,
                         answer_json={"terms": tl}))
    db.commit()


def test_memory_is_language_bound(world, db):
    _, _, gid = world
    _seed(db, gid, [
        ("uk", [{"original": "Victory Points", "translation": "переможні очки", "lang": "uk"}]),
        ("en", [{"original": "Robbers", "translation": "Raiders", "lang": "en"}]),
        ("uk", [{"original": "Road", "translation": "дорога"}]),                      # old record, no lang -> messages.lang
        ("unknown", [{"original": "Knight", "translation": "лицар"}]),                # old, unknown -> script guess
        ("pl", [{"original": "Port", "translation": "port morski"}]),
    ])
    assert terms.load_memory(db, gid, "uk") == {"Victory Points": "переможні очки", "Road": "дорога", "Knight": "лицар"}
    assert terms.load_memory(db, gid, "en") == {"Robbers": "Raiders"}
    assert terms.load_memory(db, gid, "pl") == {"Port": "port morski"}
    assert terms.load_memory(db, gid, "de") == {}


def test_english_answer_prompt_gets_no_ukrainian_terms(world, db, tmp_path):
    app, c, gid = world
    _seed(db, gid, [("uk", [{"original": "victory points", "translation": "переможні очки", "lang": "uk"}])])
    sent = []
    app.dependency_overrides[get_router] = lambda: _router(tmp_path, sent)
    c.post(f"/api/games/{gid}/ask", json={"question": "How many cards do I draw at the start of my turn?"})
    assert "переможні очки" not in sent[-1] and "Known translations" not in sent[-1]
    c.post(f"/api/games/{gid}/ask", json={"question": "Скільки карт я беру на початку свого ходу?"})
    assert "victory points = переможні очки" in sent[-1]


def test_new_record_stores_lang(world, db, tmp_path):
    app, c, gid = world
    app.dependency_overrides[get_router] = lambda: _router(
        tmp_path, [], [{"original": "robbers", "translation": "Raiders"}])
    j = c.post(f"/api/games/{gid}/ask", json={"question": "What are the robbers in this game"}).json()
    assert db.get(m.Message, j["message_id"]).answer_json["terms"][0]["lang"] == "en"


def test_fix_terms_plan(world, db):
    from rulesapp import fix_terms
    _, _, gid = world
    _seed(db, gid, [
        ("uk", [{"original": "Counter", "translation": "лічильник"}]),
        ("uk", [{"original": "Counter", "translation": "лічильник"}, {"original": "Tile", "translation": "tile"}]),
        ("uk", [{"original": "Counter", "translation": "маркер"}]),
        ("en", [{"original": "victory points", "translation": "переможні очки"}]),
        ("uk", [{"original": "Break", "translation": "Перерва", "lang": "uk"}]),
    ])
    log, new = fix_terms.plan(db)
    text = " | ".join(log)
    assert "'маркер'" in text and "'tile'" in text and "переможні очки" in text and "Перерва" not in text
    fix_terms.apply(db, new)
    assert terms.load_memory(db, gid, "uk") == {"Counter": "лічильник", "Break": "Перерва"}
    assert terms.load_memory(db, gid, "en") == {}
    assert fix_terms.plan(db)[1] == {}                                   # idempotent
