"""Answer prompt has no fixed section template (user decision: structure follows the question)."""
from types import SimpleNamespace as NS

from rulesapp.qa import generation as g

CH = [NS(document_id="d", pages=[1], text="Goal: most points. Setup: ...", chunk_id="c1")]


def system(mode=None, **kw):
    msgs, _ = g.build_messages("q", CH, "uk", mode=mode, **kw)
    return msgs[0]["content"]


def test_no_template_example_or_forced_list():
    for mode in (None, "general", "term", "terms"):
        s = system(mode)
        assert "**Мета.**" not in s and "goal, setup, turn, end of game)" not in s
        assert "only if the question asks" in s
    assert "the goal of the game; the setup" not in system(None) and "the goal of the game; the setup" not in system("term")
    gen = system("general")
    assert "ONLY the aspects the question asks about" in gen and "as a whole" in gen


def test_other_addenda_have_no_fixed_sections():
    assert "goal of the game" not in g.SEQUENCE_ADDENDUM + g.COVERAGE_ADDENDUM + g.TERMS_ADDENDUM
    assert g.PROMPT_VERSION == "app-answer-v14" and g.TERM_PROMPT_VERSION.startswith("app-answer-v14")


def test_v12_interpretation_rules_present_and_consistent():
    s = system(None)
    assert "FACTS and EXPLANATION" in s and "reader who sees only the cited quote" in s
    assert "plain everyday words" in s and "Only the \"quote\" field is verbatim" in s
    assert "7a. DEPENDENT VALUES" in s and "10a." in s and "must not state any rule, number" in s
    seq = g.SEQUENCE_ADDENDUM
    assert "Merge nothing" not in seq and "one item per step" not in seq and "COMPOSE" in s and "need NO citation" in s
    assert "plain everyday words" in g.TERMS_ADDENDUM
    for hdr in ("Мета", "Підготовка", "Кінець гри", "**Goal"):
        assert hdr not in s + seq + g.TERMS_ADDENDUM
    assert g.TERMS_PROMPT_VERSION == "app-answer-v15-terms" and g.TERM_PROMPT_VERSION == "app-answer-v14-term"


def test_v14_composes_for_the_asker_not_transcribes():
    s = system(None, sequence=True)
    seq = g.SEQUENCE_ADDENDUM
    assert "COMPOSE A REPLY TO THE ASKER" in s and "do not copy the rulebook's item boundaries" in seq
    assert "Merge nothing" not in s and "one item per step" not in s and "EVERY step" not in s
    assert "keep the source order" not in s and "need NO citation" in s and "framing" in s
    assert "one-sentence direct answer" in s and "ONLY from the excerpts" in system(None, same_lang=True)
    assert "Keep EVERY fact" in seq                         # completeness of facts stays (hidden inventory checks it)
    for mode in ("general", "terms", "term"):               # refusal / verbatim quote / language rules are kept
        t = system(mode)
        assert "set refusal to true" in t and "VERBATIM" in t and "Write \"answer\" in Ukrainian" in t
