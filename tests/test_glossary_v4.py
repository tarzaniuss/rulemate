"""Pure functions of scripts/glossary_v4.py (synthetic data, no DB / LLM / GPU)."""
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "scripts", ROOT / "src", ROOT / "app" / "backend"):
    sys.path.insert(0, str(p))

import glossary_v4 as g  # noqa: E402

NCFG = {"ngram_max": 3, "min_count": 2, "single_word_min_len": 4}


def test_stem_and_key():
    assert g.stem("Cards") == "card" and g.stem("abilities") == "ability" and g.stem("class") == "class"
    assert g.stem("bird's") == "bird" and g.stem("bird�s") == "bird"
    assert g.key_of("Bird Cards") == g.key_of("bird card")


def test_tokenize_boundaries():
    segs = g.tokenize("Take a card, then 3 eggs. Next turn")
    words = [[t.low for t in s] for s in segs]
    assert words == [["take", "a", "card"], ["then"], ["eggs"], ["next", "turn"]]   # comma, digit, full stop split
    assert segs[3][0].sent_start and not segs[1][0].sent_start                       # after '.' vs after ','
    # a short heading line breaks the segment, a wrapped long line does not
    segs = g.tokenize("Heading\nthe bird tray holds cards for all of the\nplayers at the table")
    assert len(segs) == 2
    assert [t.low for t in segs[1]][-3:] == ["players", "at", "the"] or len(segs[1]) > 8


def test_specificity_and_score():
    assert g.specificity(0, 20) == 1.0 and g.specificity(20, 20) == 0.0
    assert g.specificity(2, 20) > g.specificity(10, 20)
    base = g.score_candidate(0.8, 0.0, 4, 2)
    assert g.score_candidate(0.9, 0.0, 4, 2) > base          # more specific
    assert g.score_candidate(0.8, 1.0, 4, 2) > base          # emphasised
    assert g.score_candidate(0.8, 0.0, 9, 2) > base          # more frequent
    assert g.score_candidate(0.8, 0.0, 4, 5) > base          # more pages
    assert g.score_candidate(0.0, 1.0, 50, 9) == 0.0         # generic everywhere = 0


def test_calibrate_tau_separates_and_takes_middle():
    rows = [(0.0, False), (0.05, False), (0.1, False), (0.4, True), (0.6, True)]
    cal = g.calibrate_tau(rows)
    assert cal["accuracy"] == 1.0 and abs(cal["tau"] - 0.25) < 1e-9
    assert g.is_generic(0.4, cal["tau"]) and not g.is_generic(0.1, cal["tau"])
    # overlapping labels: the cut with the best accuracy is chosen, not a perfect one
    cal = g.calibrate_tau([(0.0, False), (0.3, True), (0.5, False), (0.7, True), (0.9, True)])
    assert 0.8 <= cal["accuracy"] <= 0.81 and (abs(cal["tau"] - 0.15) < 1e-9 or abs(cal["tau"] - 0.6) < 1e-9)
    assert g.calibrate_tau([])["n"] == 0


def test_drop_nested():
    c = {("bird",): {"count": 10}, ("bird", "card"): {"count": 9}, ("food",): {"count": 20}, ("food", "token"): {"count": 5},
         ("bird", "card", "tray"): {"count": 3}}
    d = g.drop_nested(c)
    assert ("bird",) in d                                  # 9 >= 0.7 * 10: almost always part of "bird card"
    assert ("food",) not in d                              # "food token" is a small share of "food"
    assert ("bird", "card") not in d                       # 3 < 0.7 * 9


def test_tautology():
    # definition only restates the term -> tautology
    t, n = g.tautology("Яйце — це яйце, яке кладуть на птаха.", "egg", "яйце")
    assert t and n < 3
    t, n = g.tautology("Жетон, який показує, скільки очок гравець отримає наприкінці партії за виконану ціль раунду.",
                       "goal", "ціль")
    assert not t and n >= 3
    # parenthesised originals do not count as content
    t, _ = g.tautology("Яйце (egg) (nest) (bird).", "egg", "яйце")
    assert t


def test_gate_item_reasons():
    ok = {"term": "bird tray", "ukrainian_name": "лоток для птахів", "quote_ok": True, "support": 0.8,
          "definition_uk": "Спільне місце на столі, де лежать відкриті картки птахів, які гравці можуть брати замість карт із колоди."}
    assert g.gate_item(ok, 0.6) == []
    assert "quote_unverified" in g.gate_item({**ok, "quote_ok": False}, 0.6)
    assert "support_below_threshold" in g.gate_item({**ok, "support": 0.4}, 0.6)
    assert g.gate_item({**ok, "support": 0.4}, None) == []             # no threshold: support not judged
    assert "tautology" in g.gate_item({**ok, "definition_uk": "Лоток для птахів."}, 0.6)
    assert "ukrainian_name_not_cyrillic" in g.gate_item({**ok, "ukrainian_name": "bird tray"}, 0.6)
    en = {**ok, "definition_uk": "The shared tray where face-up bird cards lie and players may take them instead of the deck."}
    why = g.gate_item(en, 0.6)
    assert any(w.startswith("language") or w == "definition_not_cyrillic" for w in why)
    cut = {**ok, "definition_uk": "Спільне місце на столі, де лежать відкриті картки птахів, які гравці можуть брати замість"}
    assert "truncated" in g.gate_item(cut, 0.6)
    assert g.gate_item({**ok, "definition_uk": ""}, 0.6)[-1] == "no_definition"


def test_merge_duplicates():
    items = [{"term": "Bird card", "ukrainian_name": "картка птаха", "score": 5},
             {"term": "bird cards", "ukrainian_name": "картки птахів", "score": 3},      # same stem key
             {"term": "birds", "ukrainian_name": "Картка птаха", "score": 2},             # same Ukrainian name
             {"term": "egg", "ukrainian_name": "яйце", "score": 1}]
    kept, dups = g.merge_duplicates(items)
    assert [k["term"] for k in kept] == ["Bird card", "egg"]
    assert {d["term"] for d in dups} == {"bird cards", "birds"}


def test_percentile():
    assert g.percentile([1, 2, 3, 4, 5], 50) == 3 and g.percentile([0, 10], 95) == 9.5


def chunk(i, text, pages=(1,)):
    return SimpleNamespace(id=f"c{i}", text=text, pages=list(pages))


def test_extract_candidates_sources_and_counts():
    chunks = [chunk(1, "Place the action cube on your player mat. Each Bird Feeder holds dice. The action cube is yours."),
              chunk(2, "Roll the dice from the Bird Feeder. You may use any action cube. A rare word appears once.", (2,))]
    stop = {"the", "you", "each", "from", "any", "may", "your", "this"}
    c = g.extract_candidates(chunks, Counter({"action cube": 1}), {}, stop, NCFG)
    k = g.key_of("action cube")
    assert c[k]["count"] == 3 and c[k]["pages"] == [1, 2] and "emphasis" in c[k]["sources"] and "ngram" in c[k]["sources"]
    assert 0 < c[k]["emph_share"] <= 1
    kb = g.key_of("bird feeder")
    assert "capitalised" in c[kb]["sources"] and c[kb]["count"] == 2
    assert g.key_of("rare") not in c                                    # occurs once
    assert all(not (t[0] in stop or t[-1] in stop) for t, e in c.items() if e["sources"] == {"ngram"})   # no stop-word edges


def test_extract_candidates_glossary_entry_kept_as_emphasised():
    chunks = [chunk(1, "Habitat: one of three areas of the mat. A habitat holds up to five birds."),
              chunk(2, "Each habitat has a row of slots.")]
    c = g.extract_candidates(chunks, Counter(), {"Habitat": chunks[0]}, set(), NCFG)
    k = g.key_of("habitat")
    assert "glossary" in c[k]["sources"] and c[k]["emph_share"] == 1.0
