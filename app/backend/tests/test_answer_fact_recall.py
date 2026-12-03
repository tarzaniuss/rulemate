"""Pure functions of scripts/system_answer_fact_recall.py (synthetic data, no models)."""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "system_answer_fact_recall.py"
spec = importlib.util.spec_from_file_location("afr", SCRIPT)
afr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(afr)


def test_sig_numbers_skips_zero_and_one_and_normalises_decimals():
    assert afr.sig_numbers("1 settlement, 2 roads, 0 cards, 3,5 points, 12") == {"2", "3.5", "12"}


def test_numbers_ok_and_missing():
    assert afr.numbers_ok("гравець бере 5 карт", "Ви берете 5 карт.") == (True, [])
    ok, miss = afr.numbers_ok("порожні 3 купки і 8 карт", "порожні три купки, 8 карт")
    assert not ok and miss == ["3"]
    assert afr.numbers_ok("лише 1 карта", "одна карта")[0]


def test_windows():
    assert afr.windows(["a", "b", "c"]) == ["a", "b", "c", "a b", "b c"]
    assert afr.windows(["a"]) == ["a"]


def test_choose_threshold_separates_clean_classes():
    thr, ba = afr.choose_threshold([0.8, 0.9, 0.85], [0.3, 0.4, 0.5])
    assert 0.5 < thr <= 0.8 and ba == 1.0


def test_choose_threshold_overlap_gives_balanced_accuracy_below_one():
    thr, ba = afr.choose_threshold([0.5, 0.6, 0.9], [0.4, 0.62, 0.3])
    assert 0.5 < ba < 1.0


def test_classify_miss():
    assert afr.classify_miss(True, True) == "REFUSAL"
    assert afr.classify_miss(True, False) == "GENERATION"
    assert afr.classify_miss(False, False) == "RETRIEVAL"


def test_recall_stats():
    assert afr.recall_stats([{"recalled": True}, {"recalled": False}, {"recalled": True}]) == (2, 3)


def test_rank_unsupported_numbers_first_then_low_support():
    rows = [{"id": "a", "support": 0.2, "numbers_missing": [], "flag_low": True},
            {"id": "b", "support": 0.9, "numbers_missing": ["7"], "flag_low": False},
            {"id": "c", "support": 0.1, "numbers_missing": [], "flag_low": True},
            {"id": "d", "support": 0.95, "numbers_missing": [], "flag_low": False}]
    got = afr.rank_unsupported(rows, top=3)
    assert [r["id"] for r in got] == ["b", "c", "a"]


def test_flat_text_joins_wrapped_lines_keeps_paragraphs():
    assert afr.flat_text("one two\nthree.\n\nNext para") == "one two three.\n\nNext para"
