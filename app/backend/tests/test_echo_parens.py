"""Same-language content: a parenthesis that only repeats the preceding word is removed, others stay."""
from types import SimpleNamespace

from rulesapp.content import checklist
from rulesapp.content.common import drop_echo_parens


def test_drop_echo_parens():
    assert drop_echo_parens("голосують на суді (суд) за знищення") == "голосують на суді за знищення"
    assert drop_echo_parens("карти дверей (двері) і скарбів") == "карти дверей і скарбів"
    for keep in ("Чорна команда (мафія) прагне", "ведучий (див. с. 3)", "балаган (обговорення)", "плитка (tile)", ""):
        assert drop_echo_parens(keep) == keep


def test_checklist_cleans_only_same_language_items():
    chunk = SimpleNamespace(document_id="uk-doc", pages=[2], text="Ведучий оголошує суд. Гравці голосують на суді.")
    en = SimpleNamespace(document_id="en-doc", pages=[2], text="The host announces the trial. Players vote.")
    raw = checklist.LLMChecklist(items=[
        {"text": "Проведіть голосування на суді (суд).", "document_id": "uk-doc", "page": 2, "quote": None},
        {"text": "Проведіть суд (суді) повторно.", "document_id": "en-doc", "page": 2, "quote": None}])
    out = checklist.validate_sources(raw, [chunk, en], ["uk-doc", "en-doc"], no_translate_docs={"uk-doc"})
    assert [i.text for i in out.items] == ["Проведіть голосування на суді.", "Проведіть суд (суді) повторно."]
