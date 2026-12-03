"""DECISIONS 48: stored content of any age is served without original-language words in parentheses; overview
paragraphs and checklist items carry (i) term notes built by code (no LLM) - one sentence translation call per row."""
import rulesapp.main  # noqa: F401,I001  (first: content.service <-> jobs import cycle when imported alone)
from test_content import P, world, db  # noqa: F401  (fixtures)
from rulesapp import models as m
from rulesapp.content import service, term_marks
from rulesapp.content.common import cache_key


def _store(db, gid, kind, data, version="app-checklist-v8"):
    key = cache_key(gid, kind, [P + "base"], {}, "uk", service.PROMPT_VERSIONS[kind])
    row = m.Content(game_id=gid, kind=m.ContentKind(kind), cache_key=key, lang="uk", json=data,
                    model="x", provider="y", prompt_version=version)
    db.add(row)
    db.commit()
    return row


def test_clean_old_rows_all_kinds():
    ck = term_marks.clean("checklist", {"items": [{"text": "Вийміть п'ять наборів карт (sets of cards) з обгорток."}]})
    assert ck["items"][0]["text"] == "Вийміть п'ять наборів карт з обгорток."
    ov = term_marks.clean("overview", {"paragraphs": [{"heading": "Скарби (Treasure)", "text": "Мідяки (Coppers) - гроші (2-4)."}]})
    assert ov["paragraphs"][0] == {"heading": "Скарби", "text": "Мідяки - гроші (2-4)."}
    qz = term_marks.clean("quiz", {"questions": [{"question": "Що таке смітник (Trash)?", "options": ["Купа (pile)", "Б"],
                                                  "explanation": None}]})
    assert qz["questions"][0]["question"] == "Що таке смітник?" and qz["questions"][0]["options"][0] == "Купа"


def test_old_checklist_served_clean_with_term_notes(world, db, monkeypatch):  # noqa: F811
    app, client, gid, calls, router = world
    from rulesapp.config import get_settings
    monkeypatch.setattr(get_settings(), "TERM_NOTES", True)
    monkeypatch.setattr(term_marks, "TRANSLATE_ASYNC", False)
    # a dictionary-style entry of the rules (glossary) gives the term "Supply" a definition sentence
    did = P + "base"
    db.add(m.Chunk(id=f"{did}:structural:90", document_id=did, method="structural", pages=[2], section_path="Setup",
                   text="Supply. The piles of cards on the table that players buy from during the game. "
                        "Put the Supply in the middle. Players buy from the Supply on each turn. "
                        "The Supply runs out at the end. Trash. Cards removed from the game go to this pile. "
                        "Put cards you trash into the Trash. The Trash is shared. Curse. A card worth minus one point "
                        "at the end. A Curse goes to your discard pile. Each Curse counts at the end.", tokens=80))
    db.commit()
    items = [{"text": "Покладіть картки Supply (Supply cards) у центр.", "document_id": did, "page": 2, "has_source": True},
             {"text": "Покладіть ще Supply поруч.", "document_id": did, "page": 2, "has_source": True}] + \
            [{"text": f"Крок {i}.", "document_id": did, "page": 1, "has_source": True} for i in range(5)]
    row = _store(db, gid, "checklist", {"kind": "checklist", "items": items,
                                        "quality": {"complete": True, "sections": 7, "attempts": 1, "kept_previous": True}})
    n0 = len(calls)
    r = client.get(f"/api/games/{gid}/content/checklist")
    assert r.status_code == 200
    its = r.json()["content"]["items"]
    assert its[0]["text"] == "Покладіть картки Supply у центр."
    notes = its[0]["term_notes"]
    assert notes and notes[0]["original"] == "Supply" and notes[0]["page"] == 2
    assert its[0]["text"][notes[0]["start"]:notes[0]["end"]] == "Supply"
    assert its[1]["term_notes"] == []                   # one mark per term in the whole card
    # the English sentence got one translation call (fake LLM), tried once per row
    assert len(calls) - n0 <= 1
    db.expire_all()
    stored = db.get(m.Content, row.id).json
    assert stored["term_notes_v"] == term_marks.NOTES_VERSION and stored["term_notes_translated"] is True
    n1 = len(calls)
    assert client.get(f"/api/games/{gid}/content/checklist").json()["content"]["items"][0]["term_notes"][0]["original"] == "Supply"
    assert len(calls) == n1                              # served from the row: no more LLM calls


def test_notes_skip_when_switched_off(world, db, monkeypatch):  # noqa: F811
    from rulesapp.config import get_settings
    app, client, gid, calls, router = world
    monkeypatch.setattr(get_settings(), "TERM_NOTES", False)
    _store(db, gid, "overview", {"kind": "overview", "paragraphs": [
        {"heading": "Мета (Goal)", "text": "Зберіть найбільше очок (victory points).", "sources": [{"document_id": P + "base", "page": 1}]}]},
        version="app-overview-v8")
    r = client.get(f"/api/games/{gid}/content/overview").json()["content"]["paragraphs"][0]
    assert r["heading"] == "Мета" and r["text"] == "Зберіть найбільше очок." and r["term_notes"] == []
