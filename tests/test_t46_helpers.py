import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from t46_local_vs_remote import agreement, base_matches, load_truth, parse_json  # noqa: E402


def test_base_matches():
    assert base_matches("The Settlers of Catan", "catan")
    assert base_matches("Babel", "7-wonders-babel")
    assert base_matches("Pandemic: The Cure", "pandemic-the-cure")
    assert not base_matches("Pandemic", "pandemic-the-cure")
    assert not base_matches("7 Wonders", "7-wonders-duel")
    assert base_matches(None, None) and base_matches("null", None) and not base_matches("Catan", None)


def test_parse_json():
    assert parse_json('noise {"a": 1} tail') == {"a": 1}
    assert parse_json("no json") is None and parse_json("{bad") is None


def test_agreement():
    a, p = agreement({"1": "rule", "2": "example", "3": "rule"}, {"1": "rule", "2": "rule", "3": "rule", "4": "x"})
    assert abs(a - 2 / 3) < 1e-9 and p[("example", "rule")] == 1


def test_truth_has_20():
    t = load_truth()
    assert len(t) == 20 and t["dominion-intrigue"]["kind"] == "standalone_compatible"
