"""Minimum context share of deliberately selected documents (retrieval.select_with_slots / slot_first /
guaranteed_ids, sections.expand, general.merge_with_anchors) and the sanity floor. Synthetic chunks, no network."""
import pytest

from rulesapp.qa import autodocs, general, retrieval, sections
from rulesapp.qa.retrieval import RetrievedChunk, select_with_slots, slot_first

from test_ask_api import db  # noqa: F401


def ch(doc, i, score, tokens=100, section="S"):
    return RetrievedChunk(f"{doc}:{i}", doc, [i + 1], section, " ".join(["w"] * round(tokens * 0.75)), score, tokens)


def ranked(*chunks):
    return sorted(chunks, key=lambda c: -c.rerank_score)


def base_heavy():
    """20 base chunks ranked above every chunk of the expansion."""
    base = [ch("base", i, 10.0 - i * 0.2) for i in range(20)]
    exp = [ch("exp", i, 4.0 - i) for i in range(4)]              # 4 .. 1: within the floor of the best (10.0)
    return ranked(*base, *exp)


def test_flag_off_or_nothing_guaranteed_is_plain_selection(monkeypatch):
    cands = base_heavy()
    plain = [c.id for c in select_with_slots(cands, 1000, [])]
    assert plain == [f"base:{i}" for i in range(10)]
    monkeypatch.setattr(retrieval, "GUARANTEE_SELECTED", False)
    assert [c.id for c in select_with_slots(cands, 1000, ["exp"])] == plain


def test_selected_document_gets_its_best_chunks_and_budget_holds():
    cands = base_heavy()
    sel = select_with_slots(cands, 1000, ["exp"])
    ids = [c.id for c in sel]
    assert ids.count("exp:0") == 1 and "exp:1" in ids                 # its two best chunks, by rank
    assert sum(1 for c in sel if c.document_id == "exp") == retrieval.SLOT_CHUNKS
    assert sum(c.tokens for c in sel) <= 1000
    assert [c.id for c in sel] == [c.id for c in cands if c.id in set(ids)]           # rank order kept
    # the base document only gave up its lowest ranked chunks: base:0.. stays contiguous from the top
    base_ids = [c.id for c in sel if c.document_id == "base"]
    assert base_ids == [f"base:{i}" for i in range(len(base_ids))] and len(base_ids) == 8


def test_document_already_in_selection_is_left_alone():
    cands = ranked(*[ch("base", i, 10 - i) for i in range(3)], ch("exp", 0, 9.5), ch("exp", 1, 9.4), ch("exp", 2, 9.3))
    plain = [c.id for c in select_with_slots(cands, 400, [])]
    assert [c.id for c in select_with_slots(cands, 400, ["exp"])] == plain


def test_sanity_floor_keeps_irrelevant_document_out():
    base = [ch("base", i, 8.0 - i * 0.1) for i in range(30)]
    far = [ch("exp", i, 8.0 - retrieval.SLOT_FLOOR_GAP - 1 - i) for i in range(3)]      # below the floor
    sel = select_with_slots(ranked(*base, *far), 1000, ["exp"])
    assert not [c for c in sel if c.document_id == "exp"]
    near = [ch("exp", i, 8.0 - retrieval.SLOT_FLOOR_GAP + 1 - i * 0.1) for i in range(3)]   # just above the floor
    sel = select_with_slots(ranked(*base, *near), 1000, ["exp"])
    assert [c.id for c in sel if c.document_id == "exp"] == ["exp:0", "exp:1"]


def test_slot_share_limits_big_chunks_but_first_chunk_always_allowed():
    base = [ch("base", i, 10.0 - i) for i in range(6)]
    big = [ch("exp", i, 0.0 - i, tokens=400) for i in range(3)]
    sel = select_with_slots(ranked(*base, *big), 1000, ["exp"])          # share 0.2 -> 200 tokens < one chunk
    assert [c.id for c in sel if c.document_id == "exp"] == ["exp:0"]      # only the first one
    assert sum(c.tokens for c in sel) <= 1000


def test_several_selected_documents_each_get_a_slot():
    base = [ch("base", i, 10.0 - i * 0.2) for i in range(20)]
    a = [ch("a", i, 3.0 - i) for i in range(3)]
    b = [ch("b", i, 2.0 - i) for i in range(3)]
    sel = select_with_slots(ranked(*base, *a, *b), 700, ["a", "b"])
    assert {c.document_id for c in sel} == {"base", "a", "b"}
    assert sum(c.tokens for c in sel) <= 700


def test_unscored_chunks_never_pass_the_floor():
    cands = [ch("base", i, 5.0 - i) for i in range(10)] + [ch("exp", 0, None)]
    sel = select_with_slots(cands, 300, ["exp"])
    assert not [c for c in sel if c.document_id == "exp"]


def test_slot_first_moves_slot_chunks_to_the_front_only():
    chunks = [ch("base", 0, 1), ch("base", 1, 1), ch("exp", 0, 1), ch("exp", 1, 1), ch("exp", 2, 1)]
    out = slot_first(chunks, ["exp"], 1000)
    assert [c.id for c in out] == ["exp:0", "exp:1", "base:0", "base:1", "exp:2"]
    assert [c.id for c in slot_first(chunks, [], 1000)] == [c.id for c in chunks]


def test_merge_with_anchors_keeps_selected_document_when_budget_is_tight():
    anchors = [ch("base", 100, None, 200)]
    chunks = [ch("base", i, 5 - i) for i in range(5)] + [ch("exp", 0, 0.0)]
    plain = general.merge_with_anchors(anchors, chunks, 500)
    assert "exp:0" not in {c.id for c in plain}
    out = general.merge_with_anchors(anchors, chunks, 500, guaranteed=["exp"])
    assert "exp:0" in {c.id for c in out} and sum(c.tokens for c in out) <= 500


def test_expand_keeps_selected_document_under_a_tight_budget(db):
    main = [ch("base", i, 5 - i, 100, "SETUP") for i in range(6)]
    chunks = main + [ch("exp", 0, 0.0, 100, "SETUP")]
    plain = sections.expand(db, chunks, 600)
    assert "exp:0" not in {c.id for c in plain}                      # the current rule: the main section fills it
    out = sections.expand(db, chunks, 600, guaranteed=["exp"])
    assert "exp:0" in {c.id for c in out} and sum(c.tokens for c in out) <= 600
    assert len([c for c in out if c.document_id == "base"]) == 5      # base lost only its last chunk


def test_guaranteed_ids_excludes_base_and_unsearched_documents():
    got = retrieval.guaranteed_ids("base", ["exp", "base", "exp", "elsewhere"], ["base", "exp", "app"])
    assert got == ["exp"]


def test_edition_number_is_not_part_of_the_name():
    assert autodocs.distinctive("Carcassonne: Expansion 3 - The Princess & The Dragon Rulebook", "Carcassonne") == \
        ["princess", "dragon"]
    assert autodocs.distinctive("Game 2", "Game") == ["2"]            # nothing else to go by: the number stays
