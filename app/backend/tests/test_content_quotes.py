"""S4 follow-up: verified verbatim `quote` for overview paragraphs / checklist items (highlighting), style rule, versions."""
from __future__ import annotations

import rulesapp.jobs  # noqa: F401  (import order: avoids a pre-existing circular import)
from rulesapp import schemas_api as S
from rulesapp.content import checklist, overview, quiz, service
from rulesapp.content.common import STYLE_RULE, verify_quote
from rulesapp.qa.retrieval import RetrievedChunk

TEXT = "Each player starts the game with two settlements and two roads placed on the board."
CH = [RetrievedChunk("c1", "d", [4, 5], "Setup", TEXT, None, 20)]


def test_verify_quote_ok_page_fix_and_rejects():
    assert verify_quote("two settlements and two roads", "d", 9, CH) == ("two settlements and two roads", "d", 4)
    assert verify_quote("two settlements and two roads", "d", 5, CH)[2] == 5
    assert verify_quote("two settlements and two roads", "other", 4, CH) is None      # other document
    assert verify_quote("completely invented phrase about dragons", "d", 4, CH) is None
    assert verify_quote("and two roads", "d", 4, CH) is not None and verify_quote("two roads", "d", 4, CH) is None  # < 3 words
    assert verify_quote(None, "d", 4, CH) is None


def test_checklist_quote_verified_or_null_item_kept():
    raw = checklist.LLMChecklist(items=[
        checklist.LLMItem(text="a", document_id="d", page=4, quote="two settlements and two roads"),
        checklist.LLMItem(text="b", document_id="d", page=5, quote="invented phrase not in the excerpt at all"),
        checklist.LLMItem(text="c", document_id="d", page=5, quote="placed on the board"),
        checklist.LLMItem(text="d", document_id="d", page=99, quote="not there at all really")])
    out = checklist.validate_sources(raw, CH, ["d"])
    assert [(i.text, i.page, i.quote) for i in out.items] == [
        ("a", 4, "two settlements and two roads"), ("b", 5, None), ("c", 5, "placed on the board")]


def test_prompt_versions_bumped_and_in_cache_key():
    assert overview.PROMPT_VERSION.endswith("v9") and checklist.PROMPT_VERSION.endswith("v10") and quiz.PROMPT_VERSION.endswith("v10")
    assert service.PROMPT_VERSIONS == {"overview": overview.PROMPT_VERSION, "checklist": checklist.PROMPT_VERSION,
                                       "quiz": quiz.PROMPT_VERSION}
    from rulesapp.content.common import cache_key
    assert cache_key(1, "overview", ["d"], {}, "uk", "app-overview-v1") != cache_key(1, "overview", ["d"], {}, "uk",
                                                                                      overview.PROMPT_VERSION)


def test_prompts_contain_style_and_quote_rules():
    for sysmsg in (overview.build_messages(CH, "uk")[0][0]["content"],
                   checklist.build_messages(CH, "uk")[0][0]["content"],
                   quiz.build_messages(CH, "uk")[0][0]["content"]):
        assert STYLE_RULE.split("{lang}")[0] in sysmsg and "Ukrainian" in sysmsg
        assert "TERMINOLOGY" in sysmsg and "NEVER add the original term in parentheses" in sysmsg
    assert "VERBATIM" in overview.build_messages(CH, "uk")[0][0]["content"]
    assert "VERBATIM" in checklist.build_messages(CH, "uk")[0][0]["content"]


def test_schema_fields_default_none():
    assert S.OverviewParagraph(text="t").quote is None and S.ChecklistItem(text="t").quote is None
    assert "quote" in S.QuizQuestion.model_fields
