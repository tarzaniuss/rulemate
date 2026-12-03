"""strip_internal_refs (shape rules) and sentence de-duplication of answers (no LLM)."""
import numpy as np
import pytest

from rulesapp.qa import generation as g
from rulesapp.qa import textclean as t


@pytest.mark.parametrize("src,want", [
    ("Take 5 cards [wingspan, 4, 6].", "Take 5 cards."),
    ("Take 5 cards [wingspan, 1, 4] and go.", "Take 5 cards and go."),
    ("Draw [ark-nova, 3] now", "Draw now"),
    ("Draw [ark-nova] now", "Draw now"),
    ("Bonus [wingspan 4, 5, p. 6].", "Bonus."),
    ("Players: 1-5 [BoardGameGeek data].", "Players: 1-5."),
    ("Players [Game notes] ok", "Players ok"),
    ("Do it [doc=a-b page=2] then.", "Do it then."),
    ("Do it (document rules-x, page 3).", "Do it."),
    ("Pick [wingspan, 4, 6]\nNext line", "Pick\nNext line"),
])
def test_strip_removes_source_labels(src, want):
    assert t.strip_internal_refs(src) == want
    assert g.strip_internal_refs(src) == want


@pytest.mark.parametrize("keep", [
    "Use [1] and [2] cards.", "See [1, 2] there.", "Use [A] cards.", "He said [sic] twice.",
    "Take the card (bird card) now.", "Roll [2d6] dice.", "Table [Step 2] says",
])
def test_strip_keeps_citation_markers_and_prose(keep):
    if "Step 2" in keep:                      # slug-like word + number is the inventory-label shape: stripped by design
        assert t.strip_internal_refs(keep) == "Table says"
    else:
        assert t.strip_internal_refs(keep) == keep


def test_strip_empty_and_none():
    assert t.strip_internal_refs("") == "" and t.strip_internal_refs(None) == ""


S1 = "The player who reaches level 10 first wins the whole game."
S2 = "Each player draws 5 cards at the start of the game."


def test_dedup_lexical_drops_repeat_and_logs():
    text = f"{S1} {S2} The player who reaches level 10 first wins the game."
    log = []
    out = t.dedup_sentences(text, log=log)
    assert out == f"{S1} {S2}" and log == ["The player who reaches level 10 first wins the game."]


def test_dedup_keeps_when_numbers_differ():
    text = "Each player draws 5 cards at the start of the game. Each player draws 7 cards at the start of the game."
    assert t.dedup_sentences(text) == text


def test_dedup_keeps_list_entries_and_short_sentences():
    text = "Setup:\n1. Place the bird tray near the board.\n2. Place the bird tray near the board.\nOk. Ok."
    assert t.dedup_sentences(text) == text


def test_dedup_merges_missing_marker_into_first():
    text = f"{S1} {S2} The player who reaches level 10 first wins the game [2]."
    out = t.dedup_sentences(text)
    assert out == f"{S1} [2] {S2}" and "[2]" in out


def test_dedup_does_not_duplicate_existing_marker():
    text = f"{S1} [1] {S2} The player who reaches level 10 first wins the game [1]."
    assert t.dedup_sentences(text).count("[1]") == 1


def test_dedup_semantic_with_embedder_and_numbers_guard():
    sa, sb, sc = "Перемагає той, хто першим досягне вісім рівнів у грі.", "Щоб виграти, потрібно першим стати вісім рівнів.", \
        "Зовсім інше речення про підготовку столу до початку гри."
    vecs = {sa: [1, 0, 0], sb: [0.95, 0.1, 0], sc: [0, 1, 0]}
    embed = lambda xs: np.array([vecs[x] for x in xs], dtype=np.float32)
    text = f"{sa} {sc} {sb}"
    assert t.dedup_sentences(text, embed=embed) == f"{sa} {sc}"
    assert t.dedup_sentences(text) == text                      # lexical only: paraphrase stays
    bad = lambda xs: (_ for _ in ()).throw(RuntimeError("no encoder"))
    assert t.dedup_sentences(text, embed=bad) == text


def test_dedup_start_protects_earlier_sentences():
    base = f"{S1} {S2}"
    text = base + "\n\n" + "The player who reaches level 10 first wins the game."
    assert t.dedup_sentences(text, start=len(base) + 2) == base
    assert t.dedup_sentences(f"{S1} {S1}", start=len(S1) + 1) == f"{S1}"
