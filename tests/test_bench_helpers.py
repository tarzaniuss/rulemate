import numpy as np

from ragrules.embed.bench import cross_lingual_stats, p95, qwen_rerank_pair, yes_prob


def test_p95_and_yes_prob():
    assert p95(list(range(1, 101))) == np.percentile(np.arange(1, 101), 95)
    assert abs(float(yes_prob(np.array(0.0), np.array(0.0))) - 0.5) < 1e-9
    assert yes_prob(np.array(-1000.0), np.array(1000.0)) > 0.999  # stable at large logits
    assert "<Query>: q" in qwen_rerank_pair("q", "d")


def test_cross_lingual_stats():
    en = np.array([[1.0, 0], [0, 1.0]])
    uk = np.array([[2.0, 0], [0, 3.0]])  # identical directions
    s = cross_lingual_stats(en, uk)
    assert abs(s["pair_mean"] - 1.0) < 1e-9 and abs(s["unrelated_mean"]) < 1e-9
