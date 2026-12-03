"""Term notes (qa/term_notes.py): anchors with inflection, the rules sentence, the concept role; no LLM."""
from __future__ import annotations

from types import SimpleNamespace as NS

from rulesapp.qa import term_notes as tn

CH = [NS(id="c1", document_id="d", pages=[5], text="Setup takes a while. The thief blocks one player each night. Others sleep."),
      NS(id="c2", document_id="d", pages=[9, 10], text="Thief: a role of the mafia team. The kiosk must be next to a path."),
      NS(id="c3", document_id="d", pages=[2], text="Build a kiosk (size 1) next to a path or another kiosk.")]


def test_same_root_and_anchor():
    assert tn.same_root("злодій", "злодія") and tn.same_root("kiosk", "kiosks") and not tn.same_root("дон", "дім")
    text = "Вночі злодія будить ведучий, потім злодій блокує гравця."
    a = tn.find_anchor(text, "злодій")
    assert text[a[0]:a[1]] == "злодія"
    assert tn.find_anchor(text, "злодій", [a]) == (text.index("злодій блокує"), text.index("злодій блокує") + 6)
    assert tn.find_anchor("Дія будівництва дозволяє", "дія будівництва") == (0, 15)
    assert tn.find_anchor("нічого", "кіоск") is None


def test_pick_sentence_prefers_cited_and_term_first():
    s = tn.pick_sentence("thief", CH, cited={"c1"})
    assert s["sentence"] == "The thief blocks one player each night." and s["page"] == 5 and s["chunk_id"] == "c1"
    s = tn.pick_sentence("thief", CH, cited=set())
    assert s["sentence"] == "Thief: a role of the mafia team." and s["page"] == 9      # the term starts the sentence
    assert tn.pick_sentence("dragon", CH, set()) is None


def test_build_notes_in_text_order_with_role():
    concepts = [{"name_as_in_rules": "Kiosk", "plain_ukrainian_name": "Кіоск", "role_in_play": "Будівля, що дає гроші."}]
    text = "Кіоск ставлять біля доріжки. Злодій блокує гравця."
    notes = tn.build(text, [{"original": "thief", "translation": "злодій"}, {"original": "kiosk", "translation": "кіоск"},
                            {"original": "dragon", "translation": "дракон"}], CH, {"c3"}, concepts)
    assert [n["original"] for n in notes] == ["kiosk", "thief"]                # dragon: not in the text -> no note
    assert notes[0]["start"] == 0 and notes[0]["end"] == 5 and notes[0]["role"] == "Будівля, що дає гроші."
    assert notes[0]["sentence"].startswith("Build a kiosk") and notes[1]["role"] is None


def test_short_words_do_not_match_other_words():
    # hand check of runs/2026-11-30_term_notes: "Thief" was anchored on "this"
    assert not tn.same_root("this", "thief") and tn.same_root("thieves", "thief")
    assert tn.same_root("mafia's", "mafia") and tn.same_root("вольєри", "вольєр") and tn.same_root("міпла", "міпл")
    assert tn.find_anchor("All of this happens. The thief wakes.", "Thief") == (25, 30)


def test_heading_is_not_the_rules_sentence():
    ch = [NS(id="h", document_id="d", pages=[8], text="Шериф. Мафія вбиває вночі."),
          NS(id="b", document_id="d", pages=[6], text="Шериф перевіряє одного гравця щоночі на мафію.")]
    assert tn.pick_sentence("шериф", ch, cited={"h"})["sentence"] == "Шериф перевіряє одного гравця щоночі на мафію."
    assert tn.pick_sentence("шериф", ch[:1], cited={"h"}) is None             # a heading alone: no sentence at all


def test_definition_outside_the_context_and_picture_text():
    # Mafia rules (Vadym's screenshot): p. 2 is a grid of role cards whose text layer is labels; p. 8 defines the role as
    # "Лікар." + description in the next sentence, outside the answer's context passages
    grid = NS(id="p2", document_id="d", pages=[2],
              text="КАРТИ РОЛЕЙ:\n1 шт. З шт. 1 шт.\nee Ways\nШЕРИФ лікар ЖУРНАЛІСТ\n1 шт. 1 шт. 1 шт.")
    order = NS(id="p6", document_id="d", pages=[6],
               text="4. Шериф (здійснює перевірку на мафію)\n5, Лікар (лікує персонажів)\n6. Журналіст.")
    roles = NS(id="p8", document_id="d", pages=[8], text="Лікар. Намагається врятувати когось із персонажів (себе також) "
               "від убивства мафією або маніяком, вказуючи на гравця. Не може двічі поспіль вибирати одного й того самого гравця.")
    assert not tn.is_prose("1 шт. ee Ways ШЕРИФ лікар ЖУРНАЛІСТ 1 шт.", "Лікар")
    assert tn.pick_sentence("Лікар", [grid], cited={"p2"}) is None
    s = tn.pick_sentence("Лікар", [grid, order], cited={"p2"}, more=[grid, roles])
    assert s["sentence"].startswith("Лікар. Намагається врятувати") and s["page"] == 8 and s["chunk_id"] == "p8"
    notes = tn.build("At night the Doctor heals.", [{"original": "Лікар", "translation": "Doctor"}], [grid], {"p2"},
                     more=lambda o: [roles])
    assert notes[0]["sentence"].startswith("Лікар. Намагається") and notes[0]["page"] == 8


def test_setup_step_is_not_a_definition_and_caps_title_is_a_label():
    setup = NS(id="s", document_id="d", pages=[2], text="Bonus cards. Shuffle the bonus cards into a deck and place it on the table.")
    s = tn.pick_sentence("bonus cards", [setup], {"s"})
    assert s["sentence"] == "Shuffle the bonus cards into a deck and place it on the table."
    roles = NS(id="r", document_id="d", pages=[8], text="ОПИС РОЛЕЙ Дон мафії. Прокидається двічі за ніч і вирішує, кого вбити.")
    assert tn.pick_sentence("Дон мафії", [roles], {"r"})["sentence"] == "Дон мафії. Прокидається двічі за ніч і вирішує, кого вбити."


def test_inflected_original_finds_its_own_definition_not_a_passing_mention():
    # Vadym's screenshot: original "маніяком" (copied in the excerpt's case) showed the Doctor's sentence that only
    # mentions the maniac; the Maniac's own description must win, shown under its dictionary form
    roles = NS(id="r", document_id="d", pages=[8], text=(
        "Лікар. Намагається врятувати когось із персонажів (себе також) від убивства мафією або маніяком, вказуючи на "
        "гравця. Маніяк. Грає сам за себе і щоночі може вбити будь-якого гравця."))
    s = tn.pick_sentence("маніяком", [roles], {"r"})
    assert s["sentence"] == "Маніяк. Грає сам за себе і щоночі може вбити будь-якого гравця." and s["form"] == "Маніяк"
    only_doctor = NS(id="d1", document_id="d", pages=[8], text=roles.text.split(" Маніяк.")[0])
    assert tn.pick_sentence("маніяком", [only_doctor], {"d1"}) is None              # passing mention: nothing shown
    notes = tn.build("The maniac kills at night.", [{"original": "маніяком", "translation": "maniac"}], [roles], {"r"})
    assert notes[0]["original"] == "Маніяк"


ROLES = NS(id="r", document_id="d", pages=[8], text=(
    "ОПИС РОЛЕЙ Дон мафії. Головний у команді. Прокидається двічі за ніч і вирішує, кого вбити. "
    "Лікар. Намагається врятувати когось із персонажів від убивства. Довідка. Ведучий говорить чіткими командами завжди. "
    "Шериф. Кожної ночі перевіряє колір одного гравця за столом."))
MENTIONS = NS(id="m", document_id="d", pages=[6], text=(
    "Дон мафії прокидається першим. Лікар прокидається після шерифа. Дон мафії перевіряє гравця. Лікар лікує персонажа. "
    "Шериф прокидається вночі. Шериф показує на гравця."))


def test_glossary_finds_dictionary_entries_only():
    es = tn.glossary([ROLES, MENTIONS])
    assert [e["term"] for e in es] == ["Дон мафії", "Лікар", "Шериф"]          # "Головний у команді" is a description, "Довідка" is rare
    assert es[1]["sentence"] == "Лікар. Намагається врятувати когось із персонажів від убивства." and es[1]["page"] == 8


def test_general_notes_for_same_language_terms():
    concepts = [{"name_as_in_rules": "Голосування", "plain_ukrainian_name": "Голосування", "role_in_play": "Механізм вигнання."}]
    text = "Лікаря будить ведучий. Лікар рятує гравця, а голосування відбувається вдень."
    notes = tn.build(text, [], [ROLES], {"r"}, concepts, entries=tn.glossary([ROLES, MENTIONS]), lang="uk")
    assert [(n["original"], text[n["start"]:n["end"]]) for n in notes] == [("Лікар", "Лікаря"), ("Голосування", "голосування")]
    assert notes[0]["sentence"].startswith("Лікар. Намагається") and notes[1]["role"] == "Механізм вигнання."
    en = tn.build("The doctor saves.", [], [ROLES], {"r"}, concepts, entries=[], lang="en")
    assert en == []                                                  # nothing to explain in English: no mark


def test_entry_needs_the_whole_name_and_no_repeat_of_the_answer():
    es = tn.glossary([ROLES, MENTIONS])
    concepts = [{"name_as_in_rules": "Мафія", "plain_ukrainian_name": "Мафія", "role_in_play": "Команда, що вбиває вночі."}]
    notes = tn.build("Лікар рятує від мафії.", [], [], set(), concepts, entries=es, lang="uk")
    mafia = [n for n in notes if n["original"] == "Мафія"][0]
    assert mafia["sentence"] is None and mafia["role"] == "Команда, що вбиває вночі."     # not the "Дон мафії" entry
    listed = "- **Мафія** — команда, що вбиває вночі."
    assert tn.build(listed, [], [], set(), concepts, entries=[], lang="uk") == []         # the answer already says it


def test_single_heading_like_sentence_is_not_a_glossary():
    assert tn.glossary([NS(id="w", document_id="d", pages=[9], text="And then. A flash and a bang blinded everyone in the room.")]) == []


def test_list_items_explain_their_terms_and_plain_names_only_across_languages():
    es = tn.glossary([ROLES, MENTIONS])
    concepts = [{"name_as_in_rules": "Нічна фаза", "plain_ukrainian_name": "Ніч", "role_in_play": "Час дій ролей."}]
    text = "У грі є ролі.\n\n- Дон мафії (головний у команді)\n- Лікар рятує гравців за ніч"
    assert tn.list_heads(text) == ["Дон мафії", "Лікар рятує гравців за ніч"]
    assert tn.build(text, [], [], set(), concepts, entries=es, lang="uk") == []   # listed / everyday "ніч": no marks
    en_rules = [{"name_as_in_rules": "Break", "plain_ukrainian_name": "Перерва", "role_in_play": "Фаза доходу."}]
    n = tn.build("Перерва настає пізніше.", [], [], set(), en_rules, entries=[], lang="uk")
    assert [x["original"] for x in n] == ["Break"]


def test_content_drops_foreign_originals_in_parentheses():
    from rulesapp.content.common import drop_foreign_parens
    assert drop_foreign_parens("Візьміть жетон влади (power counter) і карту (2 шт.).") == \
        "Візьміть жетон влади і карту (2 шт.)."
    assert drop_foreign_parens("Чорна команда (мафія) прокидається.") == "Чорна команда (мафія) прокидається."
    assert drop_foreign_parens("Take the power counter (жетон).") == "Take the power counter."


def test_note_sentences_in_another_language_get_a_checked_translation():
    from types import SimpleNamespace as NS
    from rulesapp import schemas_api as S
    from rulesapp.qa import service

    class Router:
        calls = 0
        def model_for(self, role): return "m"
        def complete(self, model, msgs, max_tokens, op, **kw):
            Router.calls += 1
            return NS(text='{"translations": ["Візьміть жетон перерви і покладіть його на стартову клітинку треку перерви, що відповідає кількості гравців."]}')

    class Db:
        def scalars(self, q): return [NS(id="en-doc", language="en")]

    n = S.TermNote(original="Break token", translation="жетон перерви", start=0, end=5, document_id="en-doc", page=3,
                   sentence="Take the Break token and place it on the start space of the Break track that corresponds to your player count.")
    out = service._translate_notes(Db(), [n], "uk", Router(), {})
    assert Router.calls == 1 and out[0].sentence_translation.startswith("Візьміть жетон перерви")
