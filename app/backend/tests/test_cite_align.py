"""cite_align: sentence splitting with exact offsets + citation -> sentence attachment (fake embedder, no model)."""
import hashlib
import re

import numpy as np

from rulesapp.qa import cite_align as ca

DIM = 256


def fake_embed(texts):
    out = np.zeros((len(texts), DIM), dtype=np.float32)
    for i, t in enumerate(texts):
        for w in re.findall(r"\w+", t.lower()):
            out[i, int(hashlib.md5(w[:5].encode()).hexdigest(), 16) % DIM] += 1
    return out


def sents(t):
    return [t[a:b] for a, b in ca.split_sentences(t)]


def test_split_basic_and_abbrev_decimals():
    t = "Беріть 2.5 карти. Див. с. 5 правил. Then draw 3 cards (p. 4). Done!"
    assert sents(t) == ["Беріть 2.5 карти.", "Див. с. 5 правил.", "Then draw 3 cards (p. 4).", "Done!"]


def test_split_numbered_list_bullets_newlines_offsets():
    t = "Кроки:\n1. Покладіть поле на стіл.\n2) Роздайте по 4 карти. Оберіть першого гравця.\n- Готово\n\n• Грайте далі"
    got = sents(t)
    assert got == ["Кроки:", "Покладіть поле на стіл.", "Роздайте по 4 карти.", "Оберіть першого гравця.", "Готово",
                   "Грайте далі"]
    for a, b in ca.split_sentences(t):
        assert t[a:b] == t[a:b].strip() and t[a:b] in got


def test_split_pl_en_question_exclam():
    t = "Czy mogę to zrobić? Tak! You may, if p. 3 says so. Ok."
    assert sents(t)[:3] == ["Czy mogę to zrobić?", "Tak!", "You may, if p. 3 says so."]


CITS = [
    {"quote": "Each player starts with 4 resource cards and one settlement", "quote_translation":
        "Кожен гравець починає з 4 картами ресурсів і одним поселенням"},
    {"quote": "The robber blocks the hex from producing resources",
     "quote_translation": "Розбійник блокує гекс, і гекс не виробляє ресурси"},
    {"quote": "Quantum entanglement of photons in vacuum", "quote_translation": None},
]
ANS = ("Кожен гравець починає з 4 картами ресурсів і одним поселенням.\n"
       "1. Розбійник блокує гекс і він не виробляє ресурси (resources).\n"
       "2. Потім хід переходить до наступного гравця.\n"
       "Кожен гравець отримує 4 картами ресурсів, а розбійник блокує гекс.")


def test_align_attach_multi_marker_unattached_offsets():
    al = ca.align_full(ANS, CITS, "uk", embed=fake_embed)
    assert al.citation_sentences[2] == []                             # unrelated citation stays unattached
    assert 0 in al.citation_sentences[0] and 1 in al.citation_sentences[1]
    assert all(len(x) <= 2 for x in al.citation_sentences)
    spans = ca.align(ANS, CITS, "uk", embed=fake_embed)
    for sp in spans:
        assert ANS[sp.start:sp.end] == ANS[sp.start:sp.end].strip() and sp.citation_indexes
    unmarked = [ANS[a:b] for a, b in al.sentences if all((a, b) != (s.start, s.end) for s in spans)]
    assert any(s.startswith("Потім хід") for s in unmarked)
    d = spans[0].to_dict()
    assert set(d) == {"start", "end", "citation_indexes"}


def test_markers_do_not_change_text_and_insert():
    spans = ca.align(ANS, CITS, "uk", embed=fake_embed)
    out = ca.insert_markers(ANS, spans)
    assert out.replace("[1]", "").replace("[2]", "") == ANS


def test_empty_inputs_and_short_sentences():
    assert ca.align("", CITS, "uk", embed=fake_embed) == []
    assert ca.align("Ось кроки:", CITS, "uk", embed=fake_embed) == []
    assert ca.align(ANS, [], "uk", embed=fake_embed) == []


def test_object_citations_and_missing_translation():
    class C:
        quote = "The robber blocks the hex from producing resources"
        quote_translation = "Розбійник блокує гекс, і гекс не виробляє ресурси"
    al = ca.align_full(ANS, [C()], "uk", embed=fake_embed)
    assert al.citation_sentences[0] == [1]


def test_multi_marker_on_one_sentence():
    t = "Вступ до цього розділу. Кожен гравець починає з 4 картами ресурсів і одним поселенням, а розбійник блокує гекс."
    al = ca.align_full(t, CITS, "uk", embed=fake_embed, threshold=0.25)
    assert [sp.citation_indexes for sp in al.spans] == [[0, 1]] and al.citation_sentences == [[1], [1], []]


# ---- regression: message 557 (Ark Nova, "Як почати гру?") - citation 4 went to the "Zoo cards" sentence
S3 = ("Перетасуйте карти зоопарку (Zoo cards) у стопку сорочкою догори та викладіть 6 карт обличчям догори "
      "на спеціальні місця, утворивши дисплей.")
S4 = ("Кожен гравець бере мапу зоопарку (zoo map), набір карт дій (Action cards), жетони гравця (player tokens), "
      "асоційованих працівників, гроші та стартові карти.")
ARK = [
    {"quote": "3 Shuffle the Zoo cards to create a face-down deck on the\ngame board on the space marked with . Deal 6 face-\n"
              "down cards from the deck to the spaces provided on\nthe game board. This is the display.",
     "quote_translation": "Перетасуйте карти зоопарку, щоб створити колоду сорочкою догори. Покладіть 6 карт обличчям догори "
                          "на місця на ігровому полі. Це дисплей."},
    {"quote": "For your personal setup, each of you takes the following steps:\nA Take a random Map A zoo map , and place it "
              "with that side\nup in front of you.",
     "quote_translation": "Для особистої підготовки кожен із вас виконує такі кроки: А. Візьміть випадкову мапу зоопарку "
                          "Мапа А та покладіть її цією стороною догори перед собою."},
]


def tie_embed(texts):                       # every text identical: embeddings carry no information
    return np.ones((len(texts), 8), dtype=np.float32)


def test_paren_terms_and_bonus():
    assert ca._paren_terms(S4) == [["zoo", "map"], ["action", "card"], ["player", "token"]]
    assert ca._paren_terms("Це (див. стор. 5) і (зоопарк) та (Break token)") == [["break", "token"]]


def test_regression_557_original_terms_fix_tie(monkeypatch):
    monkeypatch.setattr(ca, "COMPETE_MARGIN", 9.0)           # competition rule off: lexical features alone must decide
    al = ca.align_full(S3 + " " + S4, ARK, "uk", embed=tie_embed, threshold=0.3)
    assert al.citation_sentences == [[0], [1]]


def test_regression_557_with_competition():
    al = ca.align_full(S3 + " " + S4, ARK, "uk", embed=tie_embed, threshold=0.3)
    assert al.citation_sentences == [[0], [1]]
    al = ca.align_full(S3 + " " + S4, ARK, "uk", embed=fake_embed, threshold=0.3)
    assert al.citation_sentences == [[0], [1]]


# ---- support score (meaning check) ----
def test_support_paraphrase_beats_unrelated_and_weak_flag():
    quote = "Each player takes five cards from the deck at the start of the game."
    cit = [{"quote": quote, "quote_translation": "Кожен гравець бере п'ять карт з колоди на початку гри."}]
    good = "На початку гри кожен гравець бере п'ять карт з колоди."
    bad = "Переможець отримує кубики сірого кольору зі склянки."

    def emb(texts):                          # concept bag: same meaning -> same axes, whatever the wording
        groups = [("гравець", "player"), ("карт", "cards"), ("колод", "deck"), ("початку", "start"), ("кубик",)]
        out = np.zeros((len(texts), len(groups)), dtype=np.float32)
        for i, t in enumerate(texts):
            for k, g in enumerate(groups):
                out[i, k] = any(x in t.lower() for x in g)
        return out + 1e-3

    res = {}
    for name, text in (("good", good), ("bad", bad)):
        al = ca.Alignment([(0, len(text))], [], [[0]])
        res[name] = ca.support_scores(text, al, cit, emb, threshold=0.6)
    assert res["good"]["scores"][0] > res["bad"]["scores"][0]
    assert res["good"]["weak_support"] == [] and res["bad"]["weak_support"] == [0]


def test_support_no_markers_or_quote_fallback():
    al = ca.Alignment([(0, 5)], [], [[]])
    assert ca.support_scores("hello", al, [{"quote": "x"}], fake_embed)["scores"] == {}
    al = ca.Alignment([(0, 12)], [], [[0]])
    r = ca.support_scores("take 5 cards.", al, [{"quote": "take 5 cards."}], fake_embed)   # no translation: verbatim quote
    assert r["scores"][0] > 0.99 and r["weak_support"] == []


def test_support_ignores_sentences_without_marker():
    """Framing sentences carry no marker: they are never scored and never flagged weak."""
    text = "Ось що потрібно знати. Take 5 cards at the start."
    al = ca.Alignment([(0, 22), (23, len(text))], [], [[1]])
    r = ca.support_scores(text, al, [{"quote": "Take 5 cards at the start."}], fake_embed)
    assert list(r["scores"]) == [1] and r["weak_support"] == []


def test_long_quote_backs_a_group_of_sentences():
    """A citation whose quote holds several sentences may carry markers on more than 2 answer sentences."""
    text = ("Take 5 cards at the start. Shuffle the deck first. Place the board in the middle. "
            "Each player gets 10 tokens. Choose a first player.")
    quote = ("Shuffle the deck. Place the board in the middle. Take 5 cards. Each player gets 10 tokens. "
             "Choose a first player.")
    short = {"quote": "Take 5 cards at the start."}
    al_long = ca.align_full(text, [{"quote": quote}], "en", fake_embed, threshold=0.2)
    al_short = ca.align_full(text, [short], "en", fake_embed, threshold=0.2)
    assert len(al_short.citation_sentences[0]) <= ca.MAX_SENT_PER_CITATION
    assert len(al_long.citation_sentences[0]) <= ca.GROUP_MAX
    assert ca._group_limit({"quote": quote}) == 5 and ca._group_limit(short) == 2
