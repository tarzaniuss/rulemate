"""Answer-language safeguard (qa/langcheck.py + generation.answer retry path) and the short-question language guess."""
import json

from ragrules.llm.router import Router, TransportResult
from rulesapp.deps import LIMITS_SYSTEM
from rulesapp.qa import generation as g
from rulesapp.qa import langcheck as lc
from rulesapp.qa import terms
from rulesapp.qa.retrieval import RetrievedChunk

UK = "Спочатку збери рамку, поклади 19 шестикутників місцевості та числові жетони. Потім кожен гравець бере поселення (settlement) і дороги."
EN = "First assemble the frame by matching the numbers. Then place the 19 terrain hexes on the table and put the number tokens on them."
FR = "Pour commencer, assemblez le cadre et placez les hexagones de terrain, les jetons numérotés et les colonies avec les routes selon le mode de jeu."
DE = "Zuerst wird der Rahmen zusammengesetzt und dann werden die Landschaftsfelder und die Zahlenchips auf den Tisch gelegt, wie in der Anleitung."
RU = "Сначала собери рамку, затем выложи шестиугольники местности и жетоны с числами, после чего каждый игрок берёт свои поселения и дороги."


def test_checker_scripts_and_languages():
    assert lc.check(UK, "uk") == "ok"
    assert lc.check(EN, "uk") == "wrong"
    assert lc.check(FR, "uk") == "wrong"
    assert lc.check(UK, "en") == "wrong"
    assert lc.check(EN, "en") == "ok"
    assert lc.check(FR, "en") == "wrong"
    assert lc.check(DE, "en") == "wrong"
    assert lc.check(FR, "fr") == "ok"
    assert lc.check(RU, "uk") == "wrong"


def test_checker_ignores_parentheses_quotes_terms_and_short_text():
    t = "Гравець бере жетон (Longest Road Largest Army) і кладе його поруч із дошкою, як у правилах «Resource cards face up»; **Settlement** лишається."
    assert lc.check(t, "uk", ["Settlement"]) == "ok"
    assert lc.check("Yes.", "uk") == "skip"
    assert lc.check(EN, "unknown") == "skip"
    cs = "Nejdříve sestavte rám a pak položte devatenáct šestiúhelníků krajiny na stůl a na ně číselné žetony podle návodu."
    assert lc.check(cs, "cs") == "ok"          # an unlisted target code is never a reason to skip
    assert lc.check(EN, "cs") == "wrong"       # a strong known other language is "not the target"
    assert lc.check(UK, "zz") == "wrong"       # the script still decides


def test_short_cyrillic_question_gets_uk():
    assert terms.guess_lang("Як почати гру?", "unknown") == "uk"
    assert g.lang_name("uk") == "Ukrainian"


CH = [RetrievedChunk("s1", "catan", [2], "Setup", "First, assemble the frame as shown. Second, place the 19 terrain hexes. Each player takes a settlement.", 1.0, 20)]
Q = "assemble the frame as shown"


def _router(tmp_path, answers, seen):
    it = iter(answers)

    def tr(provider, model, messages, mct, *a):
        seen.append((model, messages))
        text = next(it)
        return TransportResult(text=json.dumps({"answer": text, "refusal": False, "terms": [],
                                                "citations": [{"doc": "catan", "page": 2, "quote": Q, "quote_translation": None}]},
                                               ensure_ascii=False), prompt_tokens=10, completion_tokens=10)

    return Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr, clock=lambda: 0.0,
                  sleep=lambda s: None, mode="system")


def _ask(tmp_path, answers):
    seen = []
    res = g.answer(_router(tmp_path, answers, seen), "Як почати гру?", CH, "uk", coverage=False)
    return res, seen


def test_right_language_no_retry(tmp_path):
    res, seen = _ask(tmp_path, [UK])
    assert res.lang_check == "ok" and len(seen) == 1


def test_wrong_language_retried_once_with_reminder(tmp_path):
    res, seen = _ask(tmp_path, [FR, UK])
    assert res.lang_check == "retried" and res.answer == UK and len(seen) == 2
    last = seen[1][1][-1]["content"]
    assert "Write the answer in Ukrainian" in last
    assert seen[1][0] == seen[0][0]


def test_still_wrong_goes_to_another_model_then_fails(tmp_path):
    res, seen = _ask(tmp_path, [FR, FR, UK])
    assert res.lang_check == "fallback" and res.answer == UK and len(seen) == 3
    assert seen[2][0] != seen[0][0]
    res, seen = _ask(tmp_path, [FR, FR, FR, FR, FR])
    assert res.lang_check == "failed" and res.answer == FR


def test_mixed_answer_with_copied_english_sentences_is_wrong():
    mixed = ("Щоб почати гру, гравці проходять фазу розстановки, де кожен будує по одній дорозі та одному поселенню. "
             "Third, place the circular number tokens on top of the designated terrain hexes. Finally, place your "
             "settlements and roads. Take the appropriate resource cards from their stacks. Select a color and take "
             "your 5 settlements, 4 cities, and 15 roads. Інші гравці роблять те саме за годинниковою стрілкою.")
    assert lc.check(mixed, "uk") == "wrong"
    assert lc.check(UK + " " + UK, "uk") == "ok"


KK = "Ережелерде бұл жағдай нақты көрсетілмеген."
KK_LONG = "Ережелерде бұл жағдай нақты көрсетілмеген, сондықтан ойыншылар өзара келісуі керек және ұпайлар бөлінеді."


def test_kazakh_answer_is_wrong_for_ukrainian_even_when_short():
    assert lc.check(KK, "uk") == "wrong"            # was 'skip' (37 letters) in the v12 run
    assert lc.check(KK_LONG, "uk") == "wrong"
    assert lc.check(KK, "ru") == "wrong"
    assert lc.check(KK, "en") == "wrong"
    assert lc.check("Опонент не повинен скидати жодної карти.", "uk") == "ok"      # short but right: not 'skip'
    assert lc.check("Yes.", "uk") == "skip"


def test_english_question_english_answer_ok():
    a = "Carcassonne can be played by two to five players. The player with the most points after the final scoring wins."
    assert lc.check(a, "en") == "ok"
    assert lc.check(a, "uk") == "wrong"
    assert lc.check(UK, "en") == "wrong"


def test_mixed_uk_en_sentences_both_directions():
    en_with_uk = (EN + " Потім кожен гравець бере поселення і дві дороги та кладе їх на поле перед початком гри. " + EN)
    assert lc.check(en_with_uk, "en") == "wrong"
    uk_with_en = UK + " Then every player takes two settlements and two roads and places them on the board. " + UK
    assert lc.check(uk_with_en, "uk") == "wrong"


def test_unsure_when_weak_signal():
    weak = UK + " " + UK + " Place the board now please today."          # 6 foreign words among many Ukrainian ones
    assert lc.check(weak, "uk") == "unsure"


def test_guess_lang_fixes_lingua_mislabel_of_short_ukrainian():
    q = "Що буде, якщо в одному місті в нас із суперником рівно по однаковій кількості лицарів?"
    assert terms.guess_lang(q, "kk") == "uk"       # qd_carcassonne_04: lingua said 'kk', the answer came in Kazakh
    assert terms.guess_lang(q, "mn") == "uk"
    assert terms.guess_lang("Что это значит, когда игрок берёт карты?", "kk") == "ru"
    assert terms.guess_lang("How many people can play and how do you win?", "en") == "en"
    assert terms.guess_lang("How many people can play and how do you win?", "tl") == "en"
    assert terms.guess_lang("Ile osób może grać?", "unknown") == "pl"


def test_unsure_answer_gets_one_cheap_retry_without_fallback(tmp_path):
    weak = UK + " " + UK + " Place the board now please today."
    res, seen = _ask(tmp_path, [weak, UK])
    assert res.lang_check == "retried" and res.answer == UK and len(seen) == 2
    uk2 = "Далі гравці по черзі ставлять свої міста на перехрестя поруч із суміжними гексами."       # distinct: de-duplication would merge a repeat
    res, seen = _ask(tmp_path / "b", [weak, weak, UK + " " + uk2])           # language retry not better: no fallback model; the leaked words
    assert res.answer == UK + " " + uk2 and len(seen) == 3 and res.foreign["action"] == "retried"       # get one targeted foreign-word retry
    assert res.lang_check == "retried"


def test_kazakh_answer_triggers_retry(tmp_path):
    res, seen = _ask(tmp_path, [KK, UK])
    assert res.lang_check == "retried" and res.answer == UK
