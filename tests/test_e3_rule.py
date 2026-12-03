from types import SimpleNamespace as Q

from ragrules.eval.e3_rule import chunk_stats, decide, group_ids


def test_v2_chosen_when_never_worse_and_sometimes_better():
    d = {("1500", "all"): 0.05, ("1500", "en"): 0.0, ("2500", "uk"): 0.1}
    r = decide(d)
    assert r["choice"] == "structural_v2" and not r["worse"]


def test_one_worse_cell_keeps_baseline():
    d = {("1500", "all"): 0.05, ("2500", "simple"): -0.02}
    r = decide(d)
    assert r["choice"] == "structural" and r["worse"] == [("2500", "simple")]


def test_tie_everywhere_keeps_baseline():
    assert decide({("1500", "all"): 0.0, ("2500", "all"): 0.0})["choice"] == "structural"
    assert decide({})["choice"] == "structural"


def test_groups():
    qs = [Q(id="a", language="en", qtype="fact"), Q(id="b", language="uk", qtype="cross_ref"),
          Q(id="c", language="en", qtype="expansion"), Q(id="d", language="en", qtype="other")]
    g = group_ids(qs)
    assert g["en"] == ["a", "c", "d"] and g["uk"] == ["b"] and g["simple"] == ["a"] and g["complex"] == ["b", "c"]
    assert g["all"] == ["a", "b", "c", "d"]
    assert "uk" not in group_ids(qs[:1])


def test_chunk_stats():
    s = chunk_stats([10, 50, 100, 200])
    assert s["n"] == 4 and s["total_tokens"] == 360 and s["share_lt40"] == 0.25 and s["mean"] == 90
