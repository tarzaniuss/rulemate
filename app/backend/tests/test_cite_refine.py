"""cite_refine: strict second marker, citations added to uncited rule sentences, renumbering by first appearance,
BoardGameGeek gating (fake embedder, no model)."""
import json

import numpy as np
import pytest

from rulesapp.qa import cite_align as ca
from rulesapp.qa import cite_refine as cr
from rulesapp.qa import hrag, planner

from test_cite_align import fake_embed


class Chunk:
    def __init__(self, id, document_id, pages, text):
        self.id, self.document_id, self.pages, self.text = id, document_id, pages, text


def al_for(text, marks, n, sc):
    sents = ca.split_sentences(text)
    cs = [[] for _ in range(n)]
    for j, cis in marks.items():
        for c in cis:
            cs[c].append(j)
    spans = [ca.Span(sents[j][0], sents[j][1], sorted(cis), j) for j, cis in sorted(marks.items())]
    return ca.Alignment(sents, spans, cs, np.asarray(sc, dtype=np.float32))


TEXT = "Роздайте кожному гравцеві по чотири карти. Складність гри залежить від кількості карт епідемії. Оберіть рівень."
C_HAND = {"quote": "Deal four cards to each player", "quote_translation": "Роздайте кожному гравцеві чотири карти."}
C_DIFF = {"quote": "Set the difficulty with epidemic cards", "quote_translation": "Складність гри задають картками епідемії."}


def test_second_marker_dropped_when_weak_and_not_needed():
    # sentence 0 is backed by C_HAND (0.9); C_DIFF is a weak extra (0.4) on it, and has its own sentence 1
    al = al_for(TEXT, {0: [0, 1], 1: [1]}, 2, [[0.9, 0.1, 0.0], [0.4, 0.8, 0.0]])
    out, dropped = cr.strict_markers(TEXT, [C_HAND, C_DIFF], al, al.scores)
    assert [sp.citation_indexes for sp in out.spans] == [[0], [1]]
    assert dropped == [{"citation_index": 1, "sentence_index": 0}]


def test_second_marker_kept_when_near_best_and_adds_content():
    t = "Роздайте чотири карти, а складність задайте картками епідемії."
    al = al_for(t, {0: [0, 1]}, 2, [[0.80], [0.74]])
    out, dropped = cr.strict_markers(t, [C_HAND, C_DIFF], al, al.scores)
    assert out.spans[0].citation_indexes == [0, 1] and dropped == []


def test_second_marker_dropped_when_near_but_nothing_new():
    t = "Роздайте кожному гравцеві чотири карти."
    al = al_for(t + " Інше речення про щось різне тут.", {0: [0, 1], 1: [1]}, 2, [[0.8, 0.0], [0.79, 0.6]])
    out, dropped = cr.strict_markers(t + " Інше речення про щось різне тут.", [C_HAND, dict(C_HAND)], al, al.scores)
    assert out.spans[0].citation_indexes == [0] and len(dropped) == 1


def test_no_citation_vanishes():
    al = al_for(TEXT, {0: [0, 1]}, 2, [[0.9, 0.1, 0.0], [0.4, 0.1, 0.0]])
    out, dropped = cr.strict_markers(TEXT, [C_HAND, C_DIFF], al, al.scores)
    assert all(out.citation_sentences) and dropped == []         # citation 1 had only that sentence: its marker stays


def test_renumber_by_first_appearance_and_unreferenced_last():
    t = "Первое предложение про карты и гравцев тут. Второе предложение про кубики и поле тут. Третье про фишки."
    sents = ca.split_sentences(t)
    al = ca.Alignment(sents, [ca.Span(*sents[0], [2], 0), ca.Span(*sents[1], [0, 3], 1), ca.Span(*sents[2], [3], 2)],
                      [[1], [], [0], [1, 2], []])
    order = cr.renumber(al, 5)
    assert order == [2, 0, 3, 1, 4]
    out = cr.apply_order(al, order)
    assert [s.citation_indexes for s in out.spans] == [[0], [1, 2], [2]]
    assert out.citation_sentences == [[0], [1], [1, 2], [], []]


def test_rule_sentences_skip_framing_and_short():
    text = "Ось кроки:\n1. Кожен гравець отримує 3 карти.\nДалі просто переходьте до гри."
    al = ca.Alignment(ca.split_sentences(text), [], [[]])
    got = [text[a:b] for a, b in (al.sentences[j] for j in cr.rule_sentences(text, al, []))]
    assert "Кожен гравець отримує 3 карти." in got and "Ось кроки:" not in got


def _emb_concepts(texts):
    groups = [("роль", "role"), ("фігурк", "pawn"), ("карт", "card"), ("епідем", "epidemic"), ("рівен", "level")]
    out = np.zeros((len(texts), len(groups)), dtype=np.float32)
    for i, t in enumerate(texts):
        for k, g in enumerate(groups):
            out[i, k] = any(x in t.lower() for x in g)
    return out + 1e-3


def test_add_missing_citation_from_context_and_verified():
    text = "Дайте кожному гравцеві роль і 1 фігурку.\n1. Роздайте картки епідемії."
    cits = [{"quote": "Deal the epidemic card to every pile now", "quote_translation": None}]
    chunks = [Chunk("c1", "doc", [2], "Give each player a role and a pawn of that color. Then do other things."),
              Chunk("c2", "doc", [3], "Nothing relevant lives here at all.")]
    seen = []

    def make(chunk, window):
        seen.append((chunk.id, window))
        return {"quote": window, "quote_translation": None, "verified": True, "chunk_id": chunk.id, "document_id": "doc"}

    r = cr.refine(text, cits, "uk", _emb_concepts, chunks=chunks, make_citation=make, same_docs={"doc"})
    assert seen and seen[0][0] == "c1" and "role" in seen[0][1]
    assert len(r.citations) == 2 and r.added and r.added[0]["support"] >= cr.ADD_THRESHOLD_SAME
    first = r.alignment.spans[0]
    assert text[first.start:first.end].startswith("Дайте кожному")
    assert r.citations[first.citation_indexes[0]]["chunk_id"] == "c1"       # the new citation is numbered first (appears first)
    assert cr.info(r)["citations_added"][0]["citation_index"] == first.citation_indexes[0]


def test_add_missing_threshold_and_existing_citation_reuse():
    text = "Дайте кожному гравцеві роль і 1 фігурку."
    cits = [{"quote": "Give each player a role and a pawn of that color. Other text here too.", "quote_translation": None}]
    made = []
    # a bag-of-hash embedder knows nothing about meaning: nothing reaches the threshold -> nothing added
    r = cr.refine(text, cits, "uk", fake_embed, chunks=[Chunk("c", "d", [1], "Zzz yyy xxx www vvv uuu")],
                  make_citation=lambda ch, w: made.append(w))
    assert not made and not r.added
    # meaningful embedder + the passage is already cited -> the EXISTING citation carries the marker, nothing new
    r2 = cr.refine(text, cits, "uk", _emb_concepts, chunks=[Chunk("c", "d", [1], cits[0]["quote"])],
                   make_citation=lambda ch, w: made.append(w), same_docs={"d"})
    assert not made and len(r2.citations) == 1 and r2.alignment.spans


def test_make_citation_refusal_adds_nothing():
    text = "Дайте кожному гравцеві роль і 1 фігурку."
    r = cr.refine(text, [{"quote": "Unrelated epidemic stuff here ok", "quote_translation": None}], "uk", _emb_concepts,
                  chunks=[Chunk("c1", "d", [1], "Give each player a role and a pawn today.")], make_citation=lambda c, w: None)
    assert not r.added and len(r.citations) == 1


# ---------------------------------------------------------------- BGG gating
def test_planner_meta_facts_flag_parsed_and_default_false():
    base = {"standalone_question": "q?", "type": "specific", "term": None, "queries": ["q"], "documents": []}
    assert planner.parse(json.dumps(base), set()).meta_facts is False
    assert planner.parse(json.dumps({**base, "meta_facts": True}), set()).meta_facts is True
    assert planner.parse(json.dumps({**base, "meta_facts": "yes"}), set()).meta_facts is False


class Ext:
    class status:
        value = "auto"
    min_players, max_players, playing_time, min_age, bgg_id = 2, 4, 45, 8, 1


@pytest.mark.parametrize("use_bgg", [True, False])
def test_prepare_sends_bgg_block_only_when_wanted(use_bgg, tmp_path):
    (tmp_path / "contexts").mkdir()
    (tmp_path / "game_models").mkdir()
    chunks = [Chunk("c1", "d", [1], "Each player takes four cards from the deck.")]
    _, layers, info = hrag.prepare("V3", game=type("G", (), {"base_document_id": "d"}), ext=Ext, question="How to start?",
                                   chunks=chunks, v0_tokens=2000, embed=fake_embed, root=tmp_path, use_bgg=use_bgg)
    assert bool(info["bgg"]) is use_bgg and ("BoardGameGeek data" in layers.block) is use_bgg


def test_excluded_sentence_gets_no_marker_and_no_added_citation():
    text = "За даними BoardGameGeek, гра йде 45 хвилин. Дайте кожному гравцеві роль і 1 фігурку."
    chunks = [Chunk("c1", "d", [1], "Give each player a role and a pawn of that color today.")]
    made = []

    def make(ch, w):
        made.append(w)
        return {"quote": w, "quote_translation": None, "document_id": "d"}

    r = cr.refine(text, [], "uk", _emb_concepts, chunks=chunks, make_citation=make, same_docs={"d"},
                  exclude=lambda s: "BoardGameGeek" in s)
    spans = [text[sp.start:sp.end] for sp in r.alignment.spans]
    assert spans == ["Дайте кожному гравцеві роль і 1 фігурку."] and len(made) == 1


# ---------------------------------------------------------------- whole sentences, translation, strictness, framing, dedup
WRAPPED = ("Replenish the\ndisplay of partner zoos and universities so that each zoo\nand university is again available "
           "exactly once.\nThey no longer\nhave any effect.\nWhoever achieves the best\ncombination of appeal has built the most\n"
           "successful zoo and wins the game.")


def test_excerpt_sentences_join_wrapped_lines_and_mark_cut_ones():
    sents = [WRAPPED[a:b] for a, b, ok in cr.excerpt_sentences(WRAPPED) if ok]
    assert sents[0].startswith("Replenish the\ndisplay") and sents[0].endswith("exactly once.")     # one sentence over 3 lines
    assert any(s.endswith("wins the game.") and s.startswith("Whoever") for s in sents)           # never the bare tail line
    assert not any(s.startswith("successful") or s.startswith("and university") for s in sents)
    cut = "It ends the round. The rest of a cut\nsentence is lost here.\nExample: If your"
    flags = {cut[a:b]: ok for a, b, ok in cr.excerpt_sentences(cut)}
    assert flags["It ends the round."] is True and flags["Example: If your"] is False


def test_windows_are_whole_sentences_only():
    for w in cr._windows(WRAPPED):
        assert w[0].isupper() and w.rstrip().endswith(".")


def _emb_zoo(texts):
    groups = [("display", "дисплей", "дисплеї"), ("university", "університет"), ("wins", "перемагає", "переможе"), ("hand", "руці")]
    out = np.zeros((len(texts), len(groups)), dtype=np.float32)
    for i, t in enumerate(texts):
        for k, g in enumerate(groups):
            out[i, k] = any(x in t.lower() for x in g)
    return out + 1e-3


def _mk(doc):
    return lambda chunk, window: {"quote": window, "quote_translation": None, "verified": True, "chunk_id": chunk.id, "document_id": doc}


def test_added_citation_is_a_whole_sentence_of_the_excerpt():
    text = "Поставте 6 карт на дисплей і підготуйте університет.\nДругий рядок тексту без значення."
    ch = Chunk("c1", "en", [3], WRAPPED)
    r = cr.refine(text, [], "uk", _emb_zoo, chunks=[ch], make_citation=_mk("en"), same_docs={"en"})
    q = r.citations[0]["quote"]
    assert r.added and q.startswith("Replenish") and q.endswith("exactly once.") and "\n" in q


def test_cross_lingual_passage_needs_a_translation():
    text = "Поставте 6 карт на дисплей і підготуйте університет."
    ch = Chunk("c1", "en", [3], WRAPPED)
    # no translator -> not added
    assert not cr.refine(text, [], "uk", _emb_zoo, chunks=[ch], make_citation=_mk("en")).added
    # translator fails -> not added
    assert not cr.refine(text, [], "uk", _emb_zoo, chunks=[ch], make_citation=_mk("en"), translate=lambda xs: [None] * len(xs)).added
    # translator succeeds -> added with quote_translation
    tr = lambda xs: [dict(x, quote_translation="Поповніть дисплей університетів.") for x in xs]   # noqa: E731
    r = cr.refine(text, [], "uk", _emb_zoo, chunks=[ch], make_citation=_mk("en"), translate=tr)
    assert r.added and r.citations[0]["quote_translation"].startswith("Поповніть")
    # a translation that does not support the sentence is rejected as well
    bad = lambda xs: [dict(x, quote_translation="Щось зовсім інше про карти в руці.") for x in xs]   # noqa: E731
    assert not cr.refine(text, [], "uk", _emb_zoo, chunks=[ch], make_citation=_mk("en"), translate=bad).added


def test_pick_threshold_and_margin():
    cands = [cr.Cand("a b c d e", "chunk", None, True), cr.Cand("f g h i j", "chunk", None, True),
             cr.Cand("k l m n o", "chunk", None, False)]
    assert cr.pick([0.9, 0.5, 0.1], cands, 0.7, 0.7, 0.08)[0] == 0
    assert cr.pick([0.65, 0.2, 0.1], cands, 0.7, 0.6, 0.08) is None                 # cross-lingual: below its threshold
    assert cr.pick([0.1, 0.2, 0.65], cands, 0.7, 0.6, 0.08)[0] == 2                 # same language: lower threshold applies
    assert cr.pick([0.85, 0.80, 0.1], cands, 0.7, 0.7, 0.08) is None                # no clear lead over another place
    # ... but when the two places say the same thing (rule written twice), either is right: the best one is taken
    assert cr.pick([0.85, 0.80, 0.1], cands, 0.7, 0.7, 0.08, twin=lambda a, b: 0.9)[0] == 0
    assert cr.pick([0.85, 0.80, 0.1], cands, 0.7, 0.7, 0.08, twin=lambda a, b: 0.7) is None
    # a rival from the SAME place (overlapping words) does not count against the best
    near = [cr.Cand("a b c d e", "chunk", None, True), cr.Cand("a b c d e f", "chunk", None, True)]
    assert cr.pick([0.85, 0.84], near, 0.7, 0.7, 0.08) is not None


def test_framing_lead_in_and_restatement_get_no_new_citation():
    text = ("Для того щоб почати гру, виконайте підготовку поля та компонентів кожного учасника.\n"
            "1. Покладіть поле в центрі столу і візьміть 2 жетони.\n2. Роздайте картки гравцям.")
    al = ca.Alignment(ca.split_sentences(text), [], [[]])
    js = cr.rule_sentences(text, al, [{"quote": "x", "quote_translation": "підготовку поля компонентів кожного учасника"}])
    got = [text[al.sentences[j][0]:al.sentences[j][1]] for j in js]
    assert not any(g.startswith("Для того") for g in got) and any("жетони" in g for g in got)
    t2 = "Кожен гравець бере карти зоопарку. Кожен гравець бере карти зоопарку знову."
    al2 = ca.Alignment(ca.split_sentences(t2), [], [[]])
    assert cr.restates_others(t2, al2, 1)


def test_dedup_clause_level_repeat_is_removed():
    from rulesapp.qa import textclean
    text = ("Насамкінець візьміть 25 грошей із запасу на блокнот, після чого відкрийте 6 карт на дисплеї.\n\n"
            "Розкрийте 6 карт на дисплеї після вибору стартових карт.")

    def emb(texts):
        out = np.zeros((len(texts), 3), dtype=np.float32)
        for i, t in enumerate(texts):
            out[i] = [("дисплеї" in t) * 1.0, ("грош" in t) * 1.0, ("карт" in t) * 1.0]
        return out + 1e-3

    log = []
    out = textclean.dedup_sentences(text, log=log, embed=emb)
    assert "Розкрийте" not in out and len(log) == 1
    # a different number keeps the sentence
    text2 = text.replace("Розкрийте 6 карт", "Розкрийте 7 карт")
    assert "Розкрийте 7" in textclean.dedup_sentences(text2, embed=emb)


def test_appended_coverage_paragraph_is_deduped_and_translated():
    from types import SimpleNamespace
    from rulesapp.qa import generation as g

    def emb(texts):
        out = np.zeros((len(texts), 3), dtype=np.float32)
        for i, t in enumerate(texts):
            out[i] = [("дисплеї" in t) * 1.0, ("грош" in t) * 1.0, ("карт" in t) * 1.0]
        return out + 1e-3

    before = "Насамкінець візьміть 25 грошей із запасу на блокнот, після чого відкрийте 6 карт на дисплеї."
    s_dup, s_new = "Розкрийте 6 карт на дисплеї після вибору стартових карт.", "Кожен гравець бере 3 жетони з банку."
    text = before + "\n\n" + s_dup + " " + s_new
    mk = lambda doc: g.CitationResult(doc, 4, "Take the tokens from the bank now", True)   # noqa: E731
    extra = [mk("en"), mk("en")]
    info = {"appended": [s_dup, s_new]}

    class R:
        def model_for(self, role):
            return "m"

        def complete(self, *a, **k):
            return SimpleNamespace(text=json.dumps({"translations": ["Візьміть жетони з банку зараз"]}))

    out, ex = g._finish_appended(R(), before, text, extra, info, emb, set(), {}, "uk")
    assert s_dup not in out and s_new in out and len(ex) == 1 and ex[0].quote_translation.startswith("Візьміть")
    assert info["appended_n"] == 1
    # a failed translation drops the citation AND its sentence
    class Bad(R):
        def complete(self, *a, **k):
            raise RuntimeError("limit")

    out2, ex2 = g._finish_appended(Bad(), before, text, [mk("en"), mk("en")], {"appended": [s_dup, s_new]}, emb, set(), {}, "uk")
    assert out2 == before and ex2 == []
    # documents in the answer language need no translation
    out3, ex3 = g._finish_appended(Bad(), before, text, [mk("uk"), mk("uk")], {"appended": [s_dup, s_new]}, emb, {"uk"}, {}, "uk")
    assert s_new in out3 and len(ex3) == 1


def test_fill_from_block_marks_list_items_copied_from_one_quote():
    """A list copied from one quote: the items the similarity rule left unmarked (short or lower scored) get the same
    marker; a sentence outside the quote and a sentence in another block do not."""
    from rulesapp.qa import cite_align as ca
    from rulesapp.qa.cite_refine import _build, _marks_of, fill_from_block
    text = ("Ролі прокидаються в такому порядку:\n\n1. Злодій (блокує іншого гравця)\n2. Шериф (здійснює перевірку на мафію)\n"
            "3. Маніяк (вбиває)\n4. Ведучий записує результати голосування\n\nМаніяк (вбиває) теж.")
    cits = [{"quote": "в такому порядку: 1. Злодій (блокує іншого гравця) 2. Шериф (здійснює перевірку на мафію) "
                      "3. Маніяк (вбиває)", "quote_translation": None}]
    sents = ca.split_sentences(text)
    first_item = next(j for j, (a, b) in enumerate(sents) if "Злодій" in text[a:b])
    al = fill_from_block(text, cits, _build(sents, {first_item: [0]}, 1))
    marked = {text[sents[j][0]:sents[j][1]].strip() for j in _marks_of(al)}
    assert {"Злодій (блокує іншого гравця)", "Шериф (здійснює перевірку на мафію)", "Маніяк (вбиває)"} <= marked
    assert not any("Ведучий записує" in s or s.endswith("теж.") for s in marked)
