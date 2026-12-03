"""Latin-script leaks in non-Latin answers and cards (qa/foreign.py, generation step, card quality gate). No real LLM."""
import json

import rulesapp.jobs  # noqa: F401  (import order)
from ragrules.llm.router import Router, TransportResult
from rulesapp import schemas_api as S
from rulesapp.content import quality
from rulesapp.deps import LIMITS_SYSTEM
from rulesapp.qa import foreign
from rulesapp.qa import generation as g
from rulesapp.qa.retrieval import RetrievedChunk
from test_content import P, db, world  # noqa: F401  (fixtures)
from test_content_quality import GEM, GPT, gen, staged
from test_content_support import UK, ov_json
from test_content_support import checks_on  # noqa: F401  (fixture)

EXC = ("Gold tokens track the gold. Players move the Militia card to the discard pile. Each player scores VP for a Large "
       "Bird Aviary in the Ark Nova zoo. The Witcher: Old World has Phase II. Place the dragon and fairy to the side. "
       "Then the player takes the card. The game of the year. Play the Wild Draw Four card. Ask for a Map A.")


def leaks(text, src=EXC, **kw):
    return foreign.check(text, src, **kw).leaks


def test_stray_function_word_between_cyrillic_words():
    assert leaks("Дві фігури перетинають одне the інше на полі.") == ["the"]
    assert leaks("Дві фігури перетинають одне The інше на полі.") == ["The"]      # "The" is mostly lower case in the excerpts


def test_proper_names_and_terms_present_in_excerpts_are_legit():
    t = "Карта Militia скидається. Гравець з Large Bird Aviary у зоопарку Ark Nova грає Wild Draw Four у Фазі II за The Witcher: Old World."
    assert leaks(t) == []


def test_name_from_the_question_or_title_is_legit():
    t = "Гра Wingspan розрахована на п’ять гравців."
    assert leaks(t, EXC) == ["Wingspan"]
    assert leaks(t, EXC, trusted=["Скільки гравців у Wingspan?"]) == []
    assert leaks(t, EXC, trusted=["Wingspan"]) == []


def test_abbreviations_and_labels_are_legit():
    assert leaks("Отримайте 3 VP за карту на ділянці A і жетон X, див. розділ II.", "nothing") == []


def test_english_sentence_in_ukrainian_text_is_a_leak():
    t = "Спочатку підготуйте поле. Place the dragon and fairy to the side. Потім починайте гру."
    assert leaks(t) == ["Place the dragon and fairy to the side"]      # present in the excerpts, but a sentence, not a name
    assert leaks("Спочатку підготуйте поле і розкладіть усі жетони. Determine a first player. Далі всі грають по черзі.",
                 "Rules. Determine a first player.") == ["Determine a first player"]


def test_not_in_excerpts_is_a_leak_even_when_capitalised():
    assert leaks("Візьміть Goal Mat і покладіть поруч.") == ["Goal Mat"]


def test_ignored_places_and_scripts():
    t = "Жетон (power counter) дає багато **Gold** [catan p.3] і «Place the dragon» та `code` гравцеві."
    assert leaks(t, "Take the Gold token.") == [] and leaks(t, "nothing") == ["Gold"]       # bold markers are removed, the word is checked
    assert leaks("Players take turns and place the cards on the table.", "nothing") == []       # a Latin answer is not judged
    assert leaks("Гравці кладуть кубиk поруч.", "nothing") == []        # mixed-script word is langcheck's job


def test_join_words_allowed_in_names():
    assert leaks("Дії гравців у грі Game of Thrones", "In Game of Thrones, each player") == []
    assert leaks("Дії всіх гравців у цій грі Game of thrones now означають багато", "In Game of Thrones, each player") == ["Game of thrones now"]


# ---- generation step ----
CH = [RetrievedChunk("m1", "munchkin", [1], "Хід", "Спочатку відкрийте двері. Спорядження кладуть перед собою обличчям догори.", 1.0, 20)]
Q = "Спочатку відкрийте двері. Спорядження кладуть перед собою обличчям догори."
# distinct sentences: the answer de-duplication (qa/textclean.py) would drop repeated copies of one sentence
BODY = ("Відкрийте двері та покладіть спорядження перед собою обличчям догори, як сказано в правилах гри 2 рази. "
        "Потім візьміть дві карти з колоди скарбів і покажіть їх решті гравців за столом. "
        "Після цього передайте ходу ліворуч, щоб наступний учасник теж міг діяти. ")
BAD = BODY + "Карти перетинають одне the інше."
GOOD = BODY + "Карти перетинають одна одну."


def reply(answer, quote=Q):
    return json.dumps({"answer": answer, "refusal": False, "terms": [],
                       "citations": [{"doc": "munchkin", "page": 1, "quote": quote, "quote_translation": None}]}, ensure_ascii=False)


def router(tmp_path, replies, seen):
    it = iter(replies)

    def tr(provider, model, messages, mct, *a):
        seen.append(messages)
        return TransportResult(text=next(it), prompt_tokens=10, completion_tokens=10)

    return Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr, clock=lambda: 0.0,
                  sleep=lambda s: None, mode="system")


def ask(tmp_path, replies, seen, lang="uk", **kw):
    return g.answer(router(tmp_path, replies, seen), "Як ходити?", CH, lang, no_translate_docs={"munchkin"}, coverage=False, **kw)


def test_leak_triggers_one_targeted_retry_and_accepts_cleaner(tmp_path):
    seen = []
    res = ask(tmp_path, [reply(BAD), reply(GOOD)], seen)
    assert len(seen) == 2 and res.answer == GOOD.strip()
    assert res.foreign == {"leaks": [], "first_leaks": ["the"], "action": "retried"}
    last = seen[1][-1]["content"]
    assert '"the"' in last and "Ukrainian" in last and seen[1][-2]["role"] == "assistant"


def test_retry_rejected_when_not_cleaner_or_loses_citation_or_numbers(tmp_path):
    seen = []
    res = ask(tmp_path, [reply(BAD), reply(BAD)], seen)
    assert res.answer == BAD.strip() and res.foreign == {"leaks": ["the"], "action": "rejected"}
    seen = []
    res = ask(tmp_path, [reply(BAD), reply(GOOD, quote="такої цитати немає в уривках")], seen)        # citation no longer verifies
    assert res.answer == BAD.strip() and res.foreign["action"] == "rejected"
    seen = []
    res = ask(tmp_path, [reply(BAD), reply(GOOD.replace("2 рази", "рази"))], seen)                    # a number lost
    assert res.answer == BAD.strip() and res.foreign["action"] == "rejected"


def test_clean_answer_and_english_answer_untouched(tmp_path):
    seen = []
    res = ask(tmp_path, [reply(GOOD)], seen)
    assert len(seen) == 1 and res.foreign is None
    seen = []
    en = "Open the door first and put the equipment face up in front of you, as the rules say. " * 3
    res = ask(tmp_path, [reply(en)], seen, lang="en")
    assert len(seen) == 1 and res.foreign is None


def test_retry_failure_keeps_first(tmp_path):
    seen = []
    res = ask(tmp_path, [reply(BAD), "not json at all"], seen)
    assert res.answer == BAD.strip() and res.foreign["action"] == "rejected"


# ---- cards: quality gate ----
def checklist(texts):
    return S.ChecklistContent(items=[S.ChecklistItem(text=t) for t in texts])


def test_card_problems_use_corpus_and_title():
    c = checklist([UK] * 5 + ["Покладіть Goal Mat поруч із полем Catan."])
    assert quality.text_problems("checklist", c, "uk") == {}                                     # no corpus: check skipped
    assert quality.text_problems("checklist", c, "uk", "Place the board. Catan", "Catan") == {"foreign": ["Goal Mat"]}
    assert quality.text_problems("checklist", checklist(["Players take turns and place the cards on the table."] * 6), "en", "x") == {}
    assert quality.assess("checklist", c, "uk", "x") == (False, 6) and quality.assess("checklist", c, "uk") == (True, 6)


UKH = ["Мета гри", "Кінець гри", "Хід гравця", "Що треба знати", "Інші правила"]


def ov_uk(text):
    return json.dumps({"paragraphs": [{"heading": UKH[i], "text": text, "document_id": P + "base", "page": 2} for i in range(5)]},
                      ensure_ascii=False)


def test_card_with_leak_retries_on_other_model(world, db, tmp_path, checks_on):
    router_, calls = staged(tmp_path, {GPT: [ov_uk(UK + " Перетинають одне the інше.")], GEM: [ov_uk(UK)]})
    key, row = gen(db, router_, world[2])
    assert [c[0] for c in calls] == [GPT, GEM] and row.model == GEM and row.json["quality"]["complete"]


def test_card_leak_kept_when_retry_not_better_and_recorded(world, db, tmp_path, checks_on):
    router_, calls = staged(tmp_path, {GPT: [ov_uk(UK + " Перетинають одне the інше.")]})
    key, row = gen(db, router_, world[2])
    q = row.json["quality"]
    assert len(calls) == 2 and q["complete"] is False and q["problems"]["foreign"] == ["the"]
