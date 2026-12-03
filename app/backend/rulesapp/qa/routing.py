"""Question routing (no LLM): 'general' | 'setup' | 'turn' | 'terms' | 'specific'.

Meaning first: the question embedding (bge-m3, injectable) is compared with hand-written prototype questions of every
class (uk / en / pl). Class score = mean of the top-3 cosine similarities to its prototypes. Two steps: the best of
general / setup / turn against 'specific' (must lead by MARGIN and reach MIN_SIM), then which of the three is best (both set after looking at the 36 quality_demo questions,
not at the routing check set). The old word-pattern rules (general.is_general_question,
sections.is_sequence_question) stay as a second signal. Decision order (`classify_detail`):

  1. the embedding says 'specific' / 'setup' / 'turn' AND the question has a number, a counting word or a condition
     word ("скільки", "якщо", "if", "can I", "чи можна") and the old general rule does not fire -> specific
     (the pattern rules are overruled; added after the first check run, see reports/system/routing_check.md);
  2. embedding is confident (margin) -> its class; if it disagrees with the old rules and its lead over the
     runner-up is below STRONG_MARGIN and the old rules name another class, the old rules win;
  3. embedding unsure -> old rules; then the same patterns without the word cap (<= LONG_WORDS words, no digits) ->
     general / setup / turn; else specific.
  No embedder (embed=None) -> only step 3 (the old rules).

The prototypes are NOT the evaluation questions (annotations/questions/routing_check.jsonl is disjoint from them)."""
from __future__ import annotations

import re
from typing import Callable

import numpy as np

from . import general, sections

CLASSES = ("general", "setup", "turn", "terms", "specific")
TOP_K = 3
MIN_SIM = 0.45
MARGIN = 0.03
STRONG_MARGIN = 0.06
LONG_WORDS = 24

PROTOTYPES: dict[str, list[str]] = {
    "general": [
        "Поясни правила цієї гри для новачка", "Я ніколи не грав у цю гру, розкажи як вона працює",
        "Розкажи коротко про що ця гра", "Поясни основні правила простими словами", "Як грати? Поясни з нуля",
        "Дай короткий огляд правил", "Що треба знати новачку про цю гру",
        "Яка загальна ідея гри і як вона проходить від початку до кінця", "Як виграти в цій грі і що роблять гравці",
        "Допоможи зрозуміти гру, я новачок", "Розкажи про гру: мета, хід гри, кінець",
        "Explain the rules of this game to a complete beginner", "I have never played this game, how does it work?",
        "Give me a quick overview of the game", "What is this game about and how do you win?",
        "How do I play this game?", "Summarize the main rules in simple terms",
        "Wytłumacz mi zasady tej gry, nigdy w nią nie grałem", "O czym jest ta gra i jak się w nią gra?",
        "Opowiedz krótko jak wygląda rozgrywka", "Jaki jest cel gry i jak przebiega partia?",
    ],
    "setup": [
        "Як підготувати гру до першої партії?", "Як розставити все на столі перед початком?",
        "Що потрібно зробити, щоб почати партію?", "Що я отримую на початку гри?", "Яка початкова розстановка?",
        "Як роздати стартові карти і ресурси гравцям?", "Опиши підготовку до гри крок за кроком",
        "Хто ходить першим і що кладеться на стіл на старті?", "Що кладемо на поле на початку партії?",
        "Підкажи кроки підготовки гри для новачків", "Як налаштувати гру на двох гравців?",
        "How do I set up the game?", "What do I need to prepare before the first round?",
        "What does each player start with?", "Walk me through the setup steps",
        "How do we get started, what goes where on the table?", "What do I get at the beginning of the game?",
        "Jak przygotować grę do rozgrywki?", "Co dostaje każdy gracz na początku gry?",
        "Jak rozłożyć planszę i komponenty przed pierwszą turą?",
    ],
    "turn": [
        "Що я роблю у свій хід?", "Із чого складається хід гравця?", "Який порядок дій під час ходу?",
        "Які дії я можу виконати за хід?", "Опиши фази ходу по черзі", "Що відбувається, коли настає мій хід?",
        "Що робити по черзі в раунді?", "Які варіанти дій є у гравця в його хід?",
        "Що можна зробити під час свого ходу і в якому порядку?", "Як проходить раунд гри?",
        "What do I do on my turn?", "What are the phases of a turn?", "What actions can I take during my turn?",
        "Explain the turn structure step by step", "What is the order of play in a round?", "How does a turn work?",
        "Co robię w swojej turze?", "Z jakich faz składa się tura?", "Jakie akcje mogę wykonać w swojej kolejce?",
        "Jaka jest kolejność działań w rundzie?",
    ],
    "terms": [
        "Поясни мені терміни, які вживаються в цій грі", "Що означають усі ці ігрові слова в правилах?",
        "Дай глосарій цієї гри", "Поясни основні поняття гри для новачка", "Які ключові терміни треба знати перед грою?",
        "Розтлумач термінологію гри простими словами", "Які слова в правилах мають особливе значення?",
        "Explain the key terms used in this game", "What do all the game words in the rulebook mean?",
        "Give me a glossary of this game", "Which terms should a beginner know before playing?",
        "Walk me through the vocabulary of the game",
        "Wyjaśnij mi pojęcia używane w tej grze", "Jakie są najważniejsze terminy w tej grze?",
        "Podaj słowniczek tej gry",
    ],
    "specific": [
        "Скільки карт я беру на початку ходу?", "Чи можна будувати вольєр поруч із водою?",
        "Що станеться, якщо в мене закінчилися карти в колоді?", "Скільки очок дає найдовша дорога?",
        "Чи можна торгувати з банком до кидка кубиків?", "Який ліміт карт на руці в кінці ходу?",
        "Що означає слово «стримування» на картці?", "Чи можу я зіграти дві карти дій за один хід?",
        "Як працює здатність цієї карти, коли її скидають?", "Коли саме спрацьовує ефект під час фази купівлі?",
        "Скільки монет коштує будівля розміру 3?", "Хто виграє при рівній кількості очок?",
        "Чи можна міняти стартові карти після роздачі?",
        "У правилах сказано про початок гри, але чи можна міняти стартові карти?",
        "What happens if the deck runs out during my turn?", "Can I play a second action card after the first resolves?",
        "How many cards do I discard when a 7 is rolled?", "How many victory points is the longest road worth?",
        "Can two players share the same space at the end of the round?",
        "Is the starting player allowed to skip the buy phase?", "What does the symbol on the top left of the card mean?",
        "Which rule applies when a card contradicts the rulebook?",
        "Ile kart dobieram na początku swojej tury?", "Czy mogę zagrać dwie karty akcji w jednej turze?",
        "Co się dzieje, gdy skończą się żetony w puli?",
    ],
}

_DETAIL_RE = re.compile(
    r"\d|\b(якщо|коли\s+саме|чи\s+можна|чи\s+можу|чи\s+має|чи\s+потрібно|скільки|if|when\s+(?:exactly|does|do)|can\s+i|can\s+a|may\s+i|"
    r"is\s+it\s+allowed|how\s+many|how\s+much|jeśli|czy\s+mogę|ile)\b", re.I)

# a pure fact question (play time / player count) with no overview part asked next to it is never an overview
_FACT_RE = re.compile(r"скільки\s+(?:часу|триває|тривають)|займає\s+(?:одна\s+)?партія|how\s+long|play\s*time|"
                      r"для\s+скількох|how\s+many\s+(?:people|players)|ile\s+(?:trwa|osób|graczy)", re.I)
_OVERVIEW_PART_RE = re.compile(r"перемог|виграт|\bмета\b|ціль|закінч|завершу|як\s+грати|про\s+що|\bwin\b|\bgoal\b|\bend\b|"
                               r"how\s+to\s+play|wygra|\bcel\b|koniec|jak\s+grać", re.I)

_cache: dict[int, tuple[Callable, np.ndarray, list[str]]] = {}


def _unit(v) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def prototype_matrix(embed: Callable) -> tuple[np.ndarray, list[str]]:
    """Unit prototype vectors + the class of every row; computed once per embedder (cached)."""
    hit = _cache.get(id(embed))
    if hit is not None and hit[0] is embed:
        return hit[1], hit[2]
    texts, labels = [], []
    for c in CLASSES:
        texts += PROTOTYPES[c]
        labels += [c] * len(PROTOTYPES[c])
    mat = _unit(embed(texts))
    _cache[id(embed)] = (embed, mat, labels)
    return mat, labels


def scores(question: str, embed: Callable) -> dict[str, float]:
    mat, labels = prototype_matrix(embed)
    q = _unit(embed([question]))[0]
    sims = mat @ q
    out = {}
    for c in CLASSES:
        s = np.sort(sims[[i for i, l in enumerate(labels) if l == c]])[::-1][:TOP_K]
        out[c] = float(s.mean())
    return out


def _n_words(q: str) -> int:
    return len(re.findall(r"\w+", q, re.U))


def rules_class(q: str) -> str | None:
    """Old word-pattern rules (with their word caps): 'terms' | 'general' | 'setup' | 'turn' | None."""
    if general.is_terms_overview(q):
        return "terms"
    if general.is_general_question(q):
        return "general"
    if sections.is_sequence_question(q):
        return "turn" if sections.question_kind(q) == sections.KIND_TURN else "setup"
    return None


def uncapped_class(q: str) -> str | None:
    """Same patterns without the word cap, for chatty questions without digits (<= LONG_WORDS words)."""
    if _n_words(q) > LONG_WORDS or re.search(r"\d", q):
        return None
    if general._GENERAL_RE.search(q) and not general._ANAPHORA_RE.search(q):
        return "general"
    if sections._SEQ_RE.search(q):
        return "turn" if sections.question_kind(q) == sections.KIND_TURN else "setup"
    return None


def classify_detail(question: str, embed: Callable | None = None) -> dict:
    q = (question or "").strip()
    rc = rules_class(q)
    out: dict = {"rules": rc, "embedding": None, "scores": None, "source": None}
    if not q:
        return {**out, "class": "specific", "source": "empty"}
    if rc == "terms":                       # narrow rule (plural 'terms' / glossary word, no quoted term): it decides
        if embed is not None:
            out["scores"] = {c: round(v, 4) for c, v in scores(q, embed).items()}
        return {**out, "class": "terms", "source": "rules"}
    if _FACT_RE.search(q) and not _OVERVIEW_PART_RE.search(q):
        if embed is not None:
            out["scores"] = {c: round(v, 4) for c, v in scores(q, embed).items()}
        return {**out, "class": "specific", "source": "fact_rule"}
    emb_cls = None
    if embed is not None:
        sc = scores(q, embed)
        fam = sorted((c for c in CLASSES if c != "specific"), key=lambda c: -sc[c])      # general / setup / turn / terms
        top, inner = fam[0], sc[fam[0]] - sc[fam[1]]
        margin = abs(sc[top] - sc["specific"])
        out["scores"] = {c: round(v, 4) for c, v in sc.items()}
        out["margin"] = round(margin, 4)
        if margin >= MARGIN:                       # first: overview-like vs a detail question; then which overview
            if sc[top] > sc["specific"] and sc[top] >= MIN_SIM:
                emb_cls = top
            elif sc["specific"] > sc[top] and sc["specific"] >= MIN_SIM:
                emb_cls = "specific"
        out["embedding"] = emb_cls
        if emb_cls in ("specific", "setup", "turn") and rc != "general" and _DETAIL_RE.search(q):
            return {**out, "class": "specific", "source": "embedding+detail"}      # a number / condition = a detail
        weak = inner if emb_cls not in (None, "specific") and rc not in (None, "specific") else margin
        if emb_cls is not None and rc is not None and emb_cls != rc and weak < STRONG_MARGIN:
            return {**out, "class": rc, "source": "rules"}          # a weak embedding lead does not overrule the patterns
        if emb_cls is not None:
            return {**out, "class": emb_cls, "source": "embedding"}
    if rc is not None:
        return {**out, "class": rc, "source": "rules"}
    uc = uncapped_class(q)
    if uc is not None and emb_cls is None:
        return {**out, "class": uc, "source": "rules_uncapped"}
    return {**out, "class": "specific", "source": "default"}


def classify(question: str, embed: Callable | None = None) -> str:
    return classify_detail(question, embed)["class"]
