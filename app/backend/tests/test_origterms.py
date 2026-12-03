"""Invented 'original term' parentheses (qa/origterms.py) and the language-dependent terminology rules (generation)."""
import json

from ragrules.llm.router import Router, TransportResult
from rulesapp.deps import LIMITS_SYSTEM
from rulesapp.qa import generation as g
from rulesapp.qa import origterms as ot
from rulesapp.qa.retrieval import RetrievedChunk

UK_SRC = ["У свій хід гравець відкриває двері та грає карту. Спорядження кладуть перед собою обличчям догори."]
EN_SRC = ["Place action cubes on the board. Each player takes a power counter. (VP) are scored at the end."]


def test_invented_originals_stripped_ukrainian_excerpts():
    t = "Відкрийте двері (door deck), візьміть спорядження (equip) і киньте (gear, face down) карту."
    rep = ot.check(t, UK_SRC)
    assert rep.text == "Відкрийте двері, візьміть спорядження і киньте карту."
    assert set(rep.unsupported) == {"door deck", "equip", "gear", "face down"} and rep.changed


def test_supported_original_kept_for_english_excerpts():
    t = "Покладіть кубики дій (action cubes) на поле. Кожен бере жетон (Power Counter)."
    rep = ot.check(t, EN_SRC)
    assert rep.text == t and not rep.unsupported


def test_term_absent_from_excerpts_stripped_but_supported_part_kept():
    t = "Покладіть кубики дій (action cubes, wild cube) на поле."
    rep = ot.check(t, EN_SRC)
    assert rep.text == "Покладіть кубики дій (action cubes) на поле." and rep.unsupported == ["wild cube"]


def test_legit_parentheses_survive():
    t = "Отримайте 2 очки (VP) за кожну карту (дві за рідкісну) і ще 3 (3 VP)."
    assert ot.check(t, ["nothing relevant here"]).text == t        # digits / own script untouched
    assert ot.check("Це так (VP).", UK_SRC).text == "Це так (VP)."          # short capital abbreviation


def test_known_term_memory_supports_original():
    rep = ot.check("Жетон влади (power counter) лежить поруч.", ["no latin here"], {"power counter": "жетон влади"})
    assert not rep.unsupported


def test_retry_threshold():
    rep, again = ot.process("Хід (equip) (gear).", UK_SRC)
    assert rep.unsupported and again
    rep, again = ot.process("Довгий опис ходу без зайвого. " * 20 + "Хід (equip).", UK_SRC)
    assert rep.unsupported and not again


# --- generation integration ---
UK_CH = [RetrievedChunk("m1", "munchkin", [1], "Хід", "Спочатку відкрийте двері. Спорядження кладуть перед собою обличчям догори.", 1.0, 20)]
Q = "Спочатку відкрийте двері. Спорядження кладуть перед собою обличчям догори."


def _router(tmp_path, answers, seen):
    it = iter(answers)

    def tr(provider, model, messages, mct, *a):
        seen.append(messages)
        return TransportResult(text=json.dumps({"answer": next(it), "refusal": False, "terms": [],
                                                "citations": [{"doc": "munchkin", "page": 1, "quote": Q, "quote_translation": None}]},
                                               ensure_ascii=False), prompt_tokens=10, completion_tokens=10)

    return Router(LIMITS_SYSTEM, tmp_path / "c", tmp_path / "c/l.jsonl", transport=tr, clock=lambda: 0.0,
                  sleep=lambda s: None, mode="system")


LONG = "Відкрийте двері та покладіть спорядження перед собою обличчям догори, як сказано в правилах гри. "


def test_same_language_prompt_forbids_originals_and_answer_is_stripped(tmp_path):
    seen = []
    ans = LONG * 3 + "Спорядження (equip) кладуть (face down)."
    res = g.answer(_router(tmp_path, [ans], seen), "Як ходити?", UK_CH, "uk", no_translate_docs={"munchkin"}, coverage=False)
    sys_msg = seen[0][0]["content"]
    assert "already in Ukrainian" in sys_msg and "power counter" not in sys_msg and '"terms": always []' in sys_msg
    assert "(equip)" not in res.answer and "(face down)" not in res.answer and res.answer.endswith("кладуть.")
    assert res.origterms["action"] == "stripped" and set(res.origterms["unsupported"]) == {"equip", "face down"}
    assert res.prompt_version.startswith("app-answer-v14") and len(seen) == 1


def test_different_language_prompt_keeps_original_rule(tmp_path):
    seen = []
    res = g.answer(_router(tmp_path, [LONG], seen), "Як ходити?", UK_CH, "uk", no_translate_docs=set(), coverage=False)
    sys_msg = seen[0][0]["content"]
    assert "power counter" in sys_msg and "already in Ukrainian" not in sys_msg and res.origterms is None


def test_mostly_invented_triggers_one_retry(tmp_path):
    seen = []
    bad = "Хід (equip) (gear) (door deck)."
    res = g.answer(_router(tmp_path, [bad, LONG], seen), "Як ходити?", UK_CH, "uk", no_translate_docs={"munchkin"}, coverage=False)
    assert len(seen) == 2 and res.answer == LONG.strip() and res.origterms["action"] == "retried"
