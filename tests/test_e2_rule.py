import numpy as np

from ragrules.eval.e2_rule import decide, majority_language, switch_indexing, weighted_rrf

ORDER = ["dense", "hybrid", "hybrid_w05", "switch"]


def test_weighted_rrf_equal_weights_and_downweight():
    d, b = ["a", "b", "c"], ["c", "b", "x"]
    assert weighted_rrf([d, b], [1, 1])[0] == "c"
    assert weighted_rrf([d, b], [1, 0.0])[:3] == ["a", "b", "c"]
    assert weighted_rrf([d, b], [1, 0.5], n=2)[0] == "b"


def test_majority_and_switch():
    assert majority_language(["en", "en", "fr"]) == "en"
    assert majority_language(["en", "fr"]) is None and majority_language([]) is None
    assert switch_indexing("en", ["en", "en"]) == "hybrid"
    assert switch_indexing("uk", ["en"]) == "dense"
    assert switch_indexing("en", ["en", "fr"]) == "dense"


def test_decide_clear_winner_and_tie_goes_simple():
    rng = np.random.default_rng(1)
    n = 60
    base = (rng.random(n) < 0.5).astype(float)
    same = {v: list(base) for v in ORDER}
    r = decide(same, same, ORDER)
    assert r["choice"] == "dense" and set(r["tied"]) == set(ORDER)
    better = {**same, "switch": [1.0] * n}
    r = decide(better, better, ORDER)
    assert r["best"] == "switch" and r["choice"] == "switch" and r["tied"] == ["switch"]


def test_min_of_en_uk_matters():
    n = 80
    hi, lo = [1.0] * n, [0.0] * n
    en = {"dense": lo, "hybrid": hi, "hybrid_w05": hi, "switch": hi}
    uk = {"dense": hi, "hybrid": lo, "hybrid_w05": lo, "switch": hi}
    assert decide(en, uk, ORDER)["choice"] == "switch"
