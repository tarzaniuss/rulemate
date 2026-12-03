"""scripts/hrag_screen.py pure functions (screening rules, proxies, blind-pair order). No LLM, no DB."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("hrag_screen", ROOT / "scripts" / "hrag_screen.py")
hs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hs)


def test_stems_and_term_mention():
    assert hs.stems("Кубики дій і яйця") == ["куби", "дій", "яйця"]
    st = set(hs.stems("Гравці кладуть кубики дій на планшет"))
    assert hs.term_mentioned(hs.stems("кубик дій"), st)
    assert not hs.term_mentioned(hs.stems("годівниця"), st)
    assert not hs.term_mentioned([], st)


def test_concept_terms_name_and_gloss():
    u = {"text": "Action cubes (Кубики дій): це жетони, що позначають дії."}
    assert hs.concept_terms(u) == ["Action cubes", "Кубики дій"]
    assert hs.concept_terms({"text": "Рівень: показник"}) == ["Рівень"]


def test_tautology_needs_short_and_question_echo():
    q = "Скільки триває партія у грі?"
    assert hs.tautology("Партія у грі триває певний час.", q, 1)
    assert not hs.tautology("Партія триває близько години, бо кожен гравець робить вісім ходів.", q, 1)
    assert not hs.tautology("Партія у грі триває певний час. " * 3, q, 3)


def _rows(flags):
    return {i: {"anomalies": {"language": f}} for i, f in flags.items()}


def test_new_anomalies_only_where_v0_clean():
    v0 = _rows({"a": False, "b": True, "c": False})
    v1 = _rows({"a": True, "b": True, "c": False})
    assert hs.new_anomalies(v1, v0, "language") == ["a"]


def test_choose_best_prefers_highest_layer_with_not_worse_proxies():
    assert hs.choose_best(["V1", "V2", "V3"], {"V1": 5, "V2": 4, "V3": 4}) == "V3"
    assert hs.choose_best(["V1", "V2", "V3"], {"V1": 3, "V2": 4, "V3": 4}) == "V1"      # higher layers have worse proxies
    assert hs.choose_best(["V2", "V3"], {"V2": 2, "V3": 3}) == "V2"
    assert hs.choose_best(["V1"], {"V1": 9}) == "V1"
    assert hs.choose_best([], {}) is None


def test_blind_order_fixed_seed_and_balanced():
    ids = [f"q{i}" for i in range(18)]
    a, b = hs.blind_order(ids), hs.blind_order(ids)
    assert a == b and set(a) == set(ids)
    assert 4 <= sum(a.values()) <= 14                     # both orders occur
