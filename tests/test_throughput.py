import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "compute_throughput", Path(__file__).resolve().parents[1] / "scripts" / "compute_throughput.py")
ct = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ct)


def test_prompt_and_answer_tokens():
    p = ct.prompt_tokens(base=300, n_frag=8, frag_tokens=200, label=8)
    assert p == 300 + 8 * 208
    a = ct.answer_tokens(p, 870, 1600)
    assert a["used"] == p + 870 and a["reserved"] == p + 1600
    assert a["ok_6000"] is True
    assert ct.answer_tokens(4500, 100, 1600)["ok_6000"] is False


def test_rates_and_days():
    # TPM-bound: 8000/4000 = 2 per minute although RPM allows 30
    assert ct.per_minute(30, 8000, 4000) == 2
    assert ct.per_minute(30, 8000, 100) == 30
    assert ct.per_minute(None, None, 100) is None
    # TPD-bound: 200000/2000 = 100 per day < RPD 1000
    assert ct.per_day(1000, 200000, 2000) == 100
    d, b = ct.days_needed(500, 300000, 1000, 200000)
    assert b == "TPD" and abs(d - 1.5) < 1e-9
    d, b = ct.days_needed(2000, 100000, 1000, 200000)
    assert b == "RPD" and abs(d - 2.0) < 1e-9
    assert ct.days_needed(10, 10, None, None) == (None, "unknown")


def test_per_day_rounds_down():
    assert ct.per_day(None, 200000, 2657) == 75          # 75.27 -> 75
    assert ct.per_day(None, 200000, 1999) == 100         # 100.05 -> 100
    assert ct.per_day(None, 200000, 2001) == 99          # 99.95 -> 99, not 100
