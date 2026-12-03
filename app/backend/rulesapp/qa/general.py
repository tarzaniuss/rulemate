"""General questions (about the game as a whole) and the no-LLM rewrite gate. No LLM here (rules only).
General question -> anchor fragments (objective/intro sections + first pages of the base document) are put in front of
the normal retrieval results. Anchors take at most ANCHOR_BUDGET tokens of the same 2500-token context budget."""
from __future__ import annotations

import re
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from . import ordering, retrieval, toc

CONTEXT_BUDGET = 2500
ANCHOR_BUDGET = 1000
ANCHOR_PAGES = 3
MAX_GENERAL_WORDS = 9
ANCHOR_RE = re.compile(r"intro|overview|object|goal|winning|\bwin\b|component|contents|setup|мета|ціль|вступ|огляд|"
                       r"перемог|компонент|вміст|cel gry|wstęp|zawartość|elementy", re.I)

# "how to play" counts only as the whole question (optionally "... this game"), not "how to play X when Y"
_END = r"(?:\s+(?:в\s+)?(?:цю\s+|нашу\s+)?(?:гру|this\s+game|the\s+game|tę\s+grę|w\s+tę\s+grę))?\s*[?!.]*\s*$"
_GENERAL = [
    # uk
    r"про\s+(цю\s+|нашу\s+)?гру", r"розкажи", r"опиши", r"що\s+за\s+гра", r"\bмета\b", r"\bмету\b", r"\bціль\b",
    r"як\s+(виграти|перемогти|вигра(ти|ють)|перемагають)", r"\bпереможець\b", r"хто\s+(виграє|перемагає)",
    r"скільки\s+(гравців|людей|учасників)", r"для\s+скількох", r"(на|із|з)\s+скільки[хм]?\s+(гравців|людей)",
    r"тривалість", r"скільки\s+(триває|часу)", r"\bвік\b", r"з\s+якого\s+віку", r"що\s+(є\s+)?в\s+коробці",
    r"що\s+входить", r"\bкомпоненти\b", r"\bкомплектація\b", r"основні\s+правила", r"суть\s+гри",
    r"як\s+(мені\s+|нам\s+)?(грати|починати\s+грати|почати\s+грати|грають)"+_END, r"як\s+почати\s+(грати|гру)"+_END,
    # en
    r"how\s+(do\s+(i|you|we)\s+|to\s+|can\s+i\s+|should\s+i\s+)(start\s+to\s+)?play"+_END, r"how\s+is\s+(it|this\s+game)\s+played"+_END,
    r"tell\s+me\s+about", r"about\s+(this|the)\s+game", r"\bobjective\b", r"\bgoal\s+of\b", r"how\s+(do\s+(i|you)\s+|to\s+)win",
    r"who\s+wins", r"how\s+many\s+players", r"how\s+long", r"\bplaying\s+time\b", r"\bage\b", r"what('s|\s+is)\s+in\s+the\s+box",
    r"\bcomponents\b", r"\bwhat\s+is\s+this\s+game", r"explain\s+the\s+game", r"game\s+overview", r"\boverview\b",
    # pl
    r"jak\s+(się\s+)?(gra|grać)"+_END, r"jak\s+(zacząć|zagrać)"+_END, r"opowiedz", r"o\s+tej\s+grze", r"\bcel\s+gry\b", r"jak\s+wygra", r"ilu\s+graczy", r"ile\s+graczy", r"czas\s+gry",
    r"od\s+ilu\s+lat", r"co\s+jest\s+w\s+pudełku", r"\bskładniki\b", r"\bzawartość\b", r"\bzwycięzca\b",
]
_GENERAL_RE = re.compile("|".join(f"(?:{p})" for p in _GENERAL), re.I)

_ANAPHORA = [
    r"а\s+(що|якщо|як|коли|якби|було)", r"і\s+ще", r"а\s+ще", r"тоді", r"\b(він|вона|воно|вони|його|її|їх|це|ці|цей|ця|цього|цьому|то|той|така|такий)\b",
    r"\bа\s+(в|у|для|на|якщо)\b",
    r"\b(it|its|that|those|they|them|this|these|then)\b", r"\band\s+(if|what|how|when)\b", r"\bwhat\s+about\b", r"\bwhat\s+if\b",
    r"\bhow\s+about\b", r"\bthe\s+same\b",
    r"\ba\s+(jeśli|co|jak|kiedy)\b", r"\bi\s+jeśli\b", r"\b(ona|ono|oni|ten|tamten|tamto)\b", r"\bwtedy\b",
]
_ANAPHORA_RE = re.compile("|".join(f"(?:{p})" for p in _ANAPHORA), re.I)
_LEAD_RE = re.compile(r"^\s*(а|і|та|and|but|a|also|а ще)\b", re.I)


def _words(q: str) -> list[str]:
    return re.findall(r"\w+", q, re.U)


def is_general_question(q: str) -> bool:
    """Rules only: a general-question pattern (about the game, goal, how to win, players, duration, age, box contents)
    in a short question (<= MAX_GENERAL_WORDS words)."""
    q = (q or "").strip()
    return bool(q) and len(_words(q)) <= MAX_GENERAL_WORDS and bool(_GENERAL_RE.search(q))


# "terms overview": the user wants the game's terms explained in general (no specific term named)
_TERMS_OVERVIEW = [
    r"\bтерміни\b", r"\bтермінів\b", r"\bтермінам\b", r"\bтермінами\b", r"\bтермінах\b", r"\bтермінолог\w+", r"\bглосар\w+",
    r"\bсловнич\w+", r"\bсловник\w*", r"\b(?:ключов|основн|ігров|важлив)\w*\s+поняття\b", r"\bігров\w+\s+слова\b",
    r"\bglossary\b", r"\bterminology\b", r"\b(?:game|key|main|basic|important|special)\s+(?:terms|vocabulary|words|keywords)\b",
    r"\bexplain\s+(?:the\s+)?terms\b", r"\bvocabulary\b", r"\bwhat\s+do\s+(?:the\s+)?terms\b",
    r"\bterminy\b", r"\bterminologi\w*", r"\bsłowniczek\b", r"\bglosariusz\b", r"\bkluczowe\s+pojęcia\b",
]
_TERMS_OVERVIEW_RE = re.compile("|".join(f"(?:{p})" for p in _TERMS_OVERVIEW), re.I | re.U)
_TERMS_NOT_RE = re.compile(r"[«»\"“”„]|\d|\bin\s+terms\s+of\b", re.I)
MAX_TERMS_WORDS = 14


def is_terms_overview(q: str) -> bool:
    """Rules only: 'explain the game terms / glossary / terminology' - the plural 'terms' or a glossary word, no quoted
    term, no number, a short question. A question about ONE term ('що таке X') is not this."""
    q = (q or "").strip()
    return bool(q) and len(_words(q)) <= MAX_TERMS_WORDS and not _TERMS_NOT_RE.search(q) and bool(_TERMS_OVERVIEW_RE.search(q))


def needs_rewrite(q: str) -> bool:
    """False when the question is clearly standalone: >= 4 words and no anaphoric / elliptical marker. General
    questions are standalone by definition."""
    q = (q or "").strip()
    if is_general_question(q) or is_terms_overview(q):
        return False
    if len(_words(q)) < 4:
        return True
    return bool(_ANAPHORA_RE.search(q) or _LEAD_RE.search(q))


def anchor_fragments(db: Session, base_id: str | None, method: str = retrieval.DEFAULT_METHOD,
                     budget: int = ANCHOR_BUDGET) -> list[retrieval.RetrievedChunk]:
    """Base document: chunks of intro/overview/objective/goal/winning/components sections first, then the first
    ANCHOR_PAGES pages; page order; whole chunks only, total <= budget tokens."""
    if not base_id:
        return []
    rows = [c for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == base_id, m.Chunk.method == method))
            if c.pages and not toc.is_toc_chunk(c.text)]
    rows.sort(key=lambda c: (min(c.pages), c.id))
    pick = [c for c in rows if ANCHOR_RE.search(c.section_path or "")]
    pick += [c for c in rows if c not in pick and min(c.pages) <= ANCHOR_PAGES]
    out, used = [], 0
    for c in pick:
        t = int(c.tokens or 0) or max(1, len(c.text) // 4)
        if used + t > budget:
            continue
        used += t
        out.append(retrieval.RetrievedChunk(c.id, c.document_id, list(c.pages), c.section_path, c.text, None, t))
    return out


# ---------------------------------------------------------------- general questions: one anchor group per rule part
PARTS = ("goal", "setup", "turn", "end")
PART_SHARE = {"goal": 0.18, "setup": 0.18, "turn": 0.36, "end": 0.18}     # of the real context budget
PART_MAX_CHUNKS = {"goal": 2, "setup": 2, "turn": 6, "end": 2}
_ASSIGN_ORDER = ("setup", "end", "turn", "goal")      # a chunk belongs to one part; the narrower parts choose first
STRONG_TITLE = {
    "goal": re.compile(r"intro|overview|object|\bgoal|about|winning|\bwin\b|мета|ціль|вступ|огляд|перемог|cel\s+gry|wstęp|zwycięstw", re.I),
    "setup": re.compile(r"set\s*-?\s*up|setting\s+up|getting\s+started|preparation|prepare|підготов|розстановк|przygotow", re.I),
    "turn": re.compile(r"\bturns?\b|\brounds?\b|phase|gameplay|game\s*play|how\s+to\s+play|playing\s+the\s+game|sequence|"
                       r"хід|ходу|раунд|фаз|ігровий|przebieg|\btur[aeyęi]\b|runda|faza|rozgrywk", re.I),
    "end": re.compile(r"end\s+of\s+(the\s+)?game|game\s+end|ending\s+the\s+game|final\s+scor|end\s*game|кінець\s+гри|кінці\s+гри|завершення|"
                      r"підрахунок|koniec\s+gry|końc|punktacja|zakończenie", re.I),
}
WEAK_TITLE = {"turn": re.compile(r"\bactions?\b|дії|akcj", re.I)}
SIDE_RE = re.compile(r"sample|solo|variant|credits|glossary|almanac|faq|scenario|expansion|appendix|index|"
                     r"соло|варіант|глосарій|розширення|dodatek|wariant", re.I)       # side material: only as a last resort
NOT_OVERVIEW_RE = re.compile(r"content|component|зміст|компонент|zawartość|elementy", re.I)
TEXT_RE = {      # every pattern counts once; used when no section title says it
    "setup": [re.compile(p, re.I) for p in (r"\bset\s*-?\s*up\b|\bsetting up\b", r"\bshuffle", r"\bdeals?\b",
                                             r"\bplace (the|a|one|your|each)\b",
                                             r"\beach player (receives?|takes?|gets?|starts?|chooses?)\b",
                                             r"\bstarting (hand|player|resources?|cards?)\b",
                                             r"\bat the (beginning|start) of the game\b")],
    "turn": [re.compile(p, re.I) for p in (r"\b(on|during|in) (your|a|each|the) turn\b|\bturns?\b",
                                            r"\b(choose|perform|take|select) (an?|one|the|exactly one) action\b|\baction phase\b|\bbuy phase\b",
                                            r"\bclockwise\b|\btake turns\b|\bin turn\b", r"\bphases?\b")],
    "end": [re.compile(p, re.I) for p in (r"\bgame ends?\b|\bends when\b|\bend of the game\b|\bgame is over\b",
                                           r"\bfinal scor|\bscoring\b", r"\bwinner\b|\bwins the game\b|\bmost (victory|appeal|points)\b",
                                           r"\btie\b|\btiebreak")],
}
TEXT_MIN_HITS = {"setup": 3, "turn": 3, "end": 2}
TEXT_REQUIRED = {"end": 0}          # index of a pattern that must be among the hits ("the game ends ...")


def _levels(path: str | None) -> list[str]:
    return [" ".join(x.split()) for x in (path or "").split(">") if x.strip()]


def part_scores(path: str | None, text: str) -> dict[str, tuple[int, int]]:
    """Per rule part: (title tier, text hits). Title tier: 2 = the DEEPEST section title (or a short first line) names
    the part, 1 = a weak word of it ('action'), 0 = none (titles of ancestors are ignored: some rulebooks have a noisy
    top level). Side material (solo, sample, glossary ...) anywhere in the path gets tier 0 and no text candidacy."""
    lv = _levels(path)
    first = next((ln.strip() for ln in (text or "").splitlines() if ln.strip()), "")
    is_head = 0 < len(first) <= 60 and len(first.split()) <= 8 and not re.search(r"[.,;]\s*$", first)   # a heading, not a sentence
    heads = ([lv[-1]] if lv else []) + ([first] if is_head else [])
    side = bool(SIDE_RE.search(" ".join(lv)))
    out = {}
    for part in PARTS:
        tier = 0
        hits = 0 if (side or part not in TEXT_RE) else sum(1 for r in TEXT_RE[part] if r.search(text or ""))
        if not side:
            if any(STRONG_TITLE[part].search(h) for h in heads):
                tier = 2
            elif part in WEAK_TITLE and any(WEAK_TITLE[part].search(h) for h in heads) and (
                    hits >= 1 or any(STRONG_TITLE[part].search(a) for a in lv[:-1])):
                tier = 1                  # 'Action' alone is weak: needs turn wording in the text or in a parent title
        if part in TEXT_REQUIRED and hits and not TEXT_RE[part][TEXT_REQUIRED[part]].search(text or ""):
            hits = 0
        out[part] = (tier, hits)
    return out


def anchor_plan(db: Session, base_id: str | None, budget: int, cost=None,
                method: str = retrieval.DEFAULT_METHOD) -> dict[str, list[retrieval.RetrievedChunk]]:
    """Base document, contents / index chunks excluded: for every part of the rules (goal, setup, turn structure,
    end of game) the chunks whose section title (deepest level) names it, else chunks whose text reads like it; each
    part within its share of `budget` (tokens of the real request), one chunk per distinct title first (breadth),
    then the rest. No LLM. A part that is not found stays empty. 'goal' without a title: the first pages."""
    plan: dict[str, list[retrieval.RetrievedChunk]] = {p: [] for p in PARTS}
    if not base_id:
        return plan
    rows = [c for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == base_id, m.Chunk.method == method))
            if c.pages and not toc.is_toc_chunk(c.text)]
    rows.sort(key=lambda c: (ordering.chunk_pos(c), c.id))
    cost = cost or (lambda c: c.tokens)

    def rc(c):
        t = int(c.tokens or 0) or max(1, len(c.text) // 4)
        return retrieval.RetrievedChunk(c.id, c.document_id, list(c.pages), c.section_path, c.text, None, t)

    scores = {c.id: part_scores(c.section_path, c.text) for c in rows}
    taken: set[str] = set()
    for part in _ASSIGN_ORDER:
        titled = [(pos, c) for pos, c in enumerate(rows) if scores[c.id][part][0] > 0 and c.id not in taken]
        pool = sorted(titled, key=lambda x: (-scores[x[1].id][part][0], x[0]))
        if not any(scores[c.id][part][0] == 2 for _, c in titled) and part in TEXT_MIN_HITS:
            texty = [(pos, c) for pos, c in enumerate(rows) if c.id not in taken and
                     scores[c.id][part][1] >= TEXT_MIN_HITS[part] and scores[c.id][part][0] == 0]
            texty.sort(key=lambda x: (-scores[x[1].id][part][1], -x[0] if part == "end" else x[0]))
            pool += texty[:1] if part == "end" else texty
        cap = int(budget * PART_SHARE[part])
        used, seen_titles, rest = 0, set(), []
        for pos, c in pool:                              # pass 1: one chunk per distinct title
            title = (_levels(c.section_path) or [""])[-1].lower()
            if title in seen_titles:
                rest.append((pos, c))
                continue
            seen_titles.add(title)
            r = rc(c)
            w = cost(r)
            if len(plan[part]) < PART_MAX_CHUNKS[part] and used + w <= cap:
                plan[part].append(r)
                taken.add(c.id)
                used += w
        for pos, c in rest:                              # pass 2: more of the same titles
            r = rc(c)
            w = cost(r)
            if len(plan[part]) < PART_MAX_CHUNKS[part] and used + w <= cap:
                plan[part].append(r)
                taken.add(c.id)
                used += w
    if not plan["goal"]:                                    # no overview section: the first pages of the document
        used = 0
        for c in rows:
            if min(c.pages) > ANCHOR_PAGES or c.id in taken or SIDE_RE.search(c.section_path or "")                     or NOT_OVERVIEW_RE.search((_levels(c.section_path) or [""])[-1]):
                continue
            sc = scores[c.id]
            if any(sc[p][0] == 2 for p in PARTS if p != "goal") or sc["setup"][1] >= 2:
                continue                                    # that is setup / turn / end text, not an introduction
            r = rc(c)
            w = cost(r)
            if used + w <= int(budget * PART_SHARE["goal"]) and len(plan["goal"]) < PART_MAX_CHUNKS["goal"]:
                plan["goal"].append(r)
                used += w
    for part in PARTS:
        plan[part].sort(key=lambda r: (min(r.pages), r.id))
    return plan


def part_anchors(db: Session, base_id: str | None, budget: int, cost=None,
                 method: str = retrieval.DEFAULT_METHOD) -> tuple[list[retrieval.RetrievedChunk], dict[str, str]]:
    """Flat anchor list in part order (goal, setup, turn, end) and {chunk_id: part}."""
    plan = anchor_plan(db, base_id, budget, cost, method)
    return [c for p in PARTS for c in plan[p]], {c.id: p for p in PARTS for c in plan[p]}


# ---------------------------------------------------------------- setup / turn questions: seeds before retrieval
_STEP_VERBS = (r"place|take|shuffle|deal|draw|give|put|set|choose|return|reveal|flip|lay|arrange|distribute|select|"
               r"each player|every player|all players|"
               r"розміст\w*|розмісти\w*|візьм\w*|перетасу\w*|роздай\w*|покла\w*|розкла\w*|викла\w*|виберіть|оберіть|дайте|"
               r"кожен гравець|кожний гравець|кожному гравцю|"
               r"umieść|umieszcz\w*|weź|wezmą|przetasuj|rozdaj|połóż|ułóż|wybierz|każdy gracz|każdy z graczy")
_STEP_START = re.compile(r"^(?:[A-Z]\d?|\d{1,2})?[.):]?\s*(?:" + _STEP_VERBS + r")\b", re.I)
_SENT_SPLIT = re.compile(r"(?<=[.!?:;])\s+|\n\s*(?=(?:[A-Z]\d?|\d{1,2})[.)]?\s)|\n\s*[-•*]\s*")


def setup_steps(text: str) -> int:
    """Number of sentences / list lines that open with an imperative component-placement verb ("Take one set of ...",
    "C1 Place the counters ...", "1. Shuffle ...", "Розмістіть ...") - the shape of setup instructions. Rules only."""
    n = 0
    for part in _SENT_SPLIT.split(text or ""):
        part = " ".join((part or "").split())
        if part and _STEP_START.match(part):
            n += 1
    return n


def _setup_titled(path: str | None) -> bool:
    return any(STRONG_TITLE["setup"].search(lv) for lv in _levels(path))


def is_setup_like(path: str | None, text: str) -> bool:
    """Setup text: a setup-titled section (any level), or >= 2 imperative placement sentences, or >= 3 setup-pattern hits."""
    if SIDE_RE.search(path or ""):
        return False
    return _setup_titled(path) or setup_steps(text) >= 2 or part_scores(path, text)["setup"][1] >= TEXT_MIN_HITS["setup"]


SEED_MAX = {"setup": 4, "turn": 4}


def sequence_seeds(db: Session, doc_ids: Sequence[str], kind: str, budget: int, cost=None,
                   method: str = retrieval.DEFAULT_METHOD) -> list[retrieval.RetrievedChunk]:
    """Chunks that ARE the answer to a setup / turn question, found by section title AND by content, independent of
    the search: setup = chunks of a setup-titled section, else the chunks that read like setup steps (also under an
    'Introduction' title); turn = the 'turn' part of anchor_plan. Page order, at most SEED_MAX[kind] per document,
    within `budget`. Contents / index chunks and side material (solo, sample, glossary ...) are never seeds."""
    if kind not in SEED_MAX:
        return []
    cost = cost or (lambda c: c.tokens)
    out: list[retrieval.RetrievedChunk] = []

    def rc(c):
        t = int(c.tokens or 0) or max(1, len(c.text) // 4)
        return retrieval.RetrievedChunk(c.id, c.document_id, list(c.pages), c.section_path, c.text, None, t)

    for doc in doc_ids:
        if kind == "turn":
            got = anchor_plan(db, doc, budget, cost)["turn"]
        else:
            rows = [c for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc, m.Chunk.method == method))
                    if c.pages and not toc.is_toc_chunk(c.text) and not SIDE_RE.search(c.section_path or "")]
            rows.sort(key=lambda c: (ordering.chunk_pos(c), c.id))
            pool = [c for c in rows if _setup_titled(c.section_path)]
            if not pool:
                sc = {c.id: setup_steps(c.text) * 2 + part_scores(c.section_path, c.text)["setup"][1] for c in rows}
                pool = [c for c in rows if setup_steps(c.text) >= 2
                        or part_scores(c.section_path, c.text)["setup"][1] >= TEXT_MIN_HITS["setup"]]
                groups: dict = {}
                for c in pool:                               # one section: the one with the most setup-like text
                    lv = _levels(c.section_path)
                    groups.setdefault(lv[0].lower() if lv else "", []).append(c)
                if groups:
                    pool = max(groups.values(), key=lambda g: sum(sc[c.id] for c in g))   # max keeps the first on ties
                pool = sorted(pool, key=lambda c: -sc[c.id])[:SEED_MAX["setup"]]
                pool.sort(key=lambda c: (ordering.chunk_pos(c), c.id))
            got = [rc(c) for c in pool]
        used = 0
        for r in got[:SEED_MAX[kind]]:
            w = cost(r)
            if used + w <= budget or not used:
                out.append(r)
                used += w
    return out


def merge_with_anchors(anchors: Sequence[retrieval.RetrievedChunk], chunks: Sequence[retrieval.RetrievedChunk],
                       budget: int = CONTEXT_BUDGET, cost=None, guaranteed: Sequence[str] = ()
                       ) -> list[retrieval.RetrievedChunk]:
    cost = cost or (lambda c: c.tokens)
    out, seen, used = list(anchors), {c.id for c in anchors}, sum(cost(c) for c in anchors)
    for c in retrieval.slot_first(chunks, guaranteed, budget, cost):
        if c.id not in seen and used + cost(c) <= budget:
            out.append(c)
            seen.add(c.id)
            used += cost(c)
    return out


# ---------------------------------------------------------------- "explain the game terms": glossary / definition seeds
TERMS_GLOSSARY_RE = re.compile(r"glossary|almanac|terminolog|definition|keyword|key\s+terms|vocabular|словник|глосар|термін|термінолог|"
                               r"słowniczek|glosariusz|pojęci", re.I)
TERMS_APPENDIX_RE = re.compile(r"appendix|appendices|\bindex\b|reference|iconograph|\bsymbols?\b|додат|покажчик|індекс|dodatek|skorowidz", re.I)
TERMS_GLOSSARY_SHARE = 0.6          # of the budget: glossary-titled chunks; the rest is left for the defining passages
TERMS_CONTEXT_MAX = 9000            # never more than this, and never more than TERMS_DOC_SHARE of the document
TERMS_DOC_SHARE = 0.6            # of each document
_DEF_CUES = [re.compile(p) for p in (
    r"(?i:\b(?:called|known as|referred to as|is defined as|refers to|are called|is called|means|named)\b)",
    r"(?i:назива\w+|\bозначає\b|\bnazywa\w*|\boznacza\b)",
    r"[“\"«][^”\"»\n]{2,30}[”\"»]", r"(?i:\(see\b|\(див\.|\(zob\.)",
    r"(?<=[a-z,;] )[A-Z][a-z]+(?: [A-Z][a-z]+)+", r"\*\*[^*\n]{2,30}\*\*")]


def definition_score(text: str) -> int:
    """How much a chunk reads like it defines terms (cue words, quoted / bold / capitalised names). Rules only."""
    return sum(len(r.findall(text or "")) for r in _DEF_CUES)


def _titles(c) -> str:
    """Section path plus the first line of the text when it is a short heading."""
    first = next((ln.strip() for ln in (c.text or "").splitlines() if ln.strip()), "")
    head = first if 0 < len(first) <= 40 and len(first.split()) <= 4 and not re.search(r"[.,;]\s*$", first) else ""
    return f"{c.section_path or ''} > {head}"


def _numeric_heavy(text: str) -> bool:
    toks = re.findall(r"\w+", text or "", re.U)
    return bool(toks) and sum(t.isdigit() for t in toks) / len(toks) > 0.3      # an index page: words and page numbers


def terms_seed_plan(db: Session, doc_ids: Sequence[str], budget: int, cost=None,
                    method: str = retrieval.DEFAULT_METHOD) -> list[tuple[retrieval.RetrievedChunk, str]]:
    """Context for 'explain the game terms' (no LLM): per document (base first) (chunk, label) in page order, within
    `budget` tokens of the request (and TERMS_CONTEXT_MAX / TERMS_DOC_SHARE of the document). Priority: glossary-titled
    chunks (<= TERMS_GLOSSARY_SHARE of the budget) > the setup and turn chunks of anchor_plan (where the rules define
    their vocabulary) > other chunks that read like definitions (also the only source when there is no glossary) >
    appendix / index chunks (without index pages of bare numbers). Contents chunks are never used.
    Labels: glossary | setup | turn | definitions | appendix."""
    cost = cost or (lambda c: c.tokens)
    out: list[tuple[retrieval.RetrievedChunk, str]] = []
    left = budget                                        # the documents share ONE budget, in the order given
    for doc in doc_ids:
        rows = [c for c in db.scalars(select(m.Chunk).where(m.Chunk.document_id == doc, m.Chunk.method == method))
                if c.pages and not toc.is_toc_chunk(c.text)]
        if not rows or left <= 0:
            continue
        rows.sort(key=lambda c: (ordering.chunk_pos(c), c.id))
        total = sum(int(c.tokens or 0) or max(1, len(c.text) // 4) for c in rows)
        room = min(left, TERMS_CONTEXT_MAX, int(total * TERMS_DOC_SHARE))
        by_id = {c.id: c for c in rows}

        def rc(c):
            t = int(c.tokens or 0) or max(1, len(c.text) // 4)
            return retrieval.RetrievedChunk(c.id, c.document_id, list(c.pages), c.section_path, c.text, None, t)

        chosen: dict[str, str] = {}
        used = 0

        def take(c, label, limit) -> None:
            nonlocal used
            if c.id in chosen:
                return
            w = cost(rc(c))
            if used + w <= limit:
                chosen[c.id] = label
                used += w

        gloss = [c for c in rows if TERMS_GLOSSARY_RE.search(_titles(c))]
        for c in gloss:
            take(c, "glossary", int(room * TERMS_GLOSSARY_SHARE))
        plan = anchor_plan(db, doc, room * 3, cost, method)       # the shares are of the argument: ask wide, `take` caps at room
        for part in ("setup", "turn"):
            for r in plan[part]:
                take(by_id[r.id], part, room)
        defs = sorted((c for c in rows if c.id not in chosen and not SIDE_RE.search(_titles(c))
                       and definition_score(c.text) >= 2), key=lambda c: -definition_score(c.text))
        for c in defs:
            take(c, "definitions", room)
        for c in gloss:                                  # glossary chunks that did not fit the glossary share
            take(c, "glossary", room)
        for c in rows:
            if TERMS_APPENDIX_RE.search(_titles(c)) and not _numeric_heavy(c.text):
                take(c, "appendix", room)
        out += [(rc(c), chosen[c.id]) for c in rows if c.id in chosen]
        left -= used
    return out


def terms_seeds(db: Session, doc_ids: Sequence[str], budget: int, cost=None,
                method: str = retrieval.DEFAULT_METHOD) -> list[retrieval.RetrievedChunk]:
    return [c for c, _ in terms_seed_plan(db, doc_ids, budget, cost, method)]


# ---------------------------------------------------------------- "explain the game terms": key concepts of the game model
TERMS_CONCEPT_MIN = 3        # fewer concepts with an excerpt than this -> the glossary / definition seeds are used instead


def _norm_ws(s: str) -> str:
    return " ".join((s or "").lower().split())


def terms_concept_plan(db: Session, game_id: int, doc_id: str | None, budget: int, cost=None, lang: str = "uk",
                       guide_cost=None) -> tuple[list[retrieval.RetrievedChunk], list[dict]] | None:
    """Terms overview from the verified game model of the base document (no LLM): ALL its key concepts, in the order of
    the model, each with the source chunks of that concept as citable excerpts, within `budget` tokens of the request
    (guide_cost(block text) -> tokens of the non-citable notes block of ALL concepts, reserved first). Every concept gets at least one
    excerpt, the chunk that contains the term as written in the rules first; a concept that does not fit is left out;
    the rest of the budget adds more excerpts that contain the term. Returns (chunks in document order, concepts
    [{name, plain, role, chunk_ids, pages}]) or None (no complete model, other language, fewer than TERMS_CONCEPT_MIN
    concepts with an excerpt) -> the caller falls back to terms_seeds."""
    from ..understanding import store as ustore
    if db is None or not doc_id or lang != ustore.LANG:
        return None
    row = ustore.best_game_model(db, game_id, doc_id, lang)
    if row is None:
        return None
    kcs = [k for k in ((row.json or {}).get("game_model") or {}).get("key_concepts") or []
           if isinstance(k, dict) and (k.get("name_as_in_rules") or "").strip() and (k.get("role_in_play") or "").strip()
           and k.get("source_chunk_ids")]
    if len(kcs) < TERMS_CONCEPT_MIN:
        return None
    cost = cost or (lambda c: c.tokens)
    ids = {i for k in kcs for i in k["source_chunk_ids"]}
    by_id = {c.id: c for c in db.scalars(select(m.Chunk).where(m.Chunk.id.in_(ids))) if c.pages and not toc.is_toc_chunk(c.text)}

    def rc(c):
        t = int(c.tokens or 0) or max(1, len(c.text) // 4)
        return retrieval.RetrievedChunk(c.id, c.document_id, list(c.pages), c.section_path, c.text, None, t)

    srcs: list[list] = []
    for k in kcs:
        name = _norm_ws(k["name_as_in_rules"])
        cs = [by_id[i] for i in dict.fromkeys(k["source_chunk_ids"]) if i in by_id]
        cs.sort(key=lambda c: (name not in _norm_ws(c.text), ordering.chunk_pos(c), c.id))
        srcs.append(cs)
    guide = terms_concept_block([{"name": k["name_as_in_rules"], "plain": k.get("plain_ukrainian_name"), "role": k["role_in_play"],
                                  "pages": [999, 999]} for k in kcs])
    limit = min(budget - (guide_cost(guide) if guide_cost else 0), TERMS_CONTEXT_MAX)
    chosen: dict[str, object] = {}
    used = 0
    covered: list[int] = []
    for i, cs in enumerate(srcs):                                # pass 1: one excerpt for every concept
        if any(c.id in chosen for c in cs):
            covered.append(i)
            continue
        for c in cs:
            w = cost(rc(c))
            if used + w <= limit:
                chosen[c.id] = c
                used += w
                covered.append(i)
                break
    if len(covered) < TERMS_CONCEPT_MIN:
        return None
    for i in covered:                                            # pass 2: more excerpts that contain the term itself
        name = _norm_ws(kcs[i]["name_as_in_rules"])
        for c in srcs[i]:
            if c.id not in chosen and name in _norm_ws(c.text):
                w = cost(rc(c))
                if used + w <= limit:
                    chosen[c.id] = c
                    used += w
    chunks = [rc(c) for c in sorted(chosen.values(), key=lambda c: (ordering.chunk_pos(c), c.id))]
    concepts = []
    for i in covered:
        k = kcs[i]
        mine = [c for c in srcs[i] if c.id in chosen]
        concepts.append({"name": k["name_as_in_rules"].strip(), "plain": (k.get("plain_ukrainian_name") or "").strip(),
                         "role": " ".join(k["role_in_play"].split()), "chunk_ids": [c.id for c in mine],
                         "pages": sorted({p for c in mine for p in c.pages[:1]})})
    return chunks, concepts


def terms_concept_block(concepts: Sequence[dict]) -> str:
    """The non-citable notes block of the terms overview: one line per key concept (term as in the rules, plain name,
    its role in play, the pages of its excerpts)."""
    lines = []
    for c in concepts:
        plain = f" ({c['plain']})" if c.get("plain") else ""
        pages = ", ".join(str(p) for p in c.get("pages") or [])
        lines.append(f"- {c['name']}{plain}: {c['role']} [excerpts: page {pages}]")
    return ("Game notes (the key concepts of this game, from the verified game model; NOT rules text, NOT citable). "
            "Explain every one of them, in this order:\n" + "\n".join(lines))
