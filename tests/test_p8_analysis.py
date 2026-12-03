"""Tests for the cause classifier (synthetic numbers) and the coverage helpers of the P8 analysis scripts."""
import importlib.util
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


ea = _load("p8_error_analysis")
cov = _load("p8_coverage_check")


def test_text_lost_has_priority():
    assert ea.classify_cause(0.1, 0.1, None, 3) == "text_lost"
    assert ea.classify_cause(0.5, 0.5, None, 0) == "text_lost"   # no chunk on the page at all


def test_ranking_when_hitting_chunk_exists():
    assert ea.classify_cause(1.0, 0.95, 7, 4) == "ranking"
    assert ea.classify_cause(0.9, 0.8, None, 4) == "ranking"


def test_split_altered_other():
    assert ea.classify_cause(0.95, 0.3, None, 4) == "split_or_order"
    assert ea.classify_cause(0.7, 0.6, None, 4) == "altered_text"
    assert ea.classify_cause(0.5, 0.3, None, 4) == "other"


def test_lossy_threshold_is_strict():
    assert cov.is_lossy(5.01, 5.0) and not cov.is_lossy(5.0, 5.0)
    assert not cov.is_lossy(None, 5.0)
