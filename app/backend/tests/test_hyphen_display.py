"""Display-only dehyphenation of quotes: raw quote untouched, UI text joined."""
from rulesapp.qa import service
from rulesapp.qa.hyphen import dehyphenate


def test_joins_lowercase_continuation():
    assert dehyphenate("колоди две- рей і ска- рбів") == "колоди дверей і скарбів"
    assert dehyphenate("вре-\nшті решт") == "врешті решт"
    assert dehyphenate("the shuf- fle") == "the shuffle"


def test_keeps_real_dashes_and_capitals():
    for t in ("Dungeon- Master", "кольору- 5 карт", "по-друге", "a - b", "А-Б", "міні-гра", "x-1", ""):
        assert dehyphenate(t) == t
    assert dehyphenate(None) is None


def test_display_quote_none_when_unchanged():
    assert service._display_quote("plain text") is None
    assert service._display_quote("две- рей") == "дверей"
