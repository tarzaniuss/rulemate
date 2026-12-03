"""Answer generation (SPEC 6.1 steps 5-7, DECISIONS 21/27): prompt `app-answer-v2`, one router call (role `chat`,
fallback on, per-model params from limits_system.yaml), JSON parse with one retry, citation check.

Context format (shared with fake_llm.py): header + text per fragment: `[doc=<id> page=<n>] <text>`
(n = first page of the chunk). The answer is never discarded because of citations (DECISIONS 27)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Sequence

from ragrules.eval.citation_parse import REFUSAL_MARKER, loads_lenient, parse_answer, salvage_answer, verify_quote
from ragrules.llm.router import SmallerRequestNeeded, estimate_tokens
from ragrules.textnorm import words

from .. import budget
from . import coverage as cov
from . import langcheck
from . import foreign
from . import origterms
from . import truncation
from . import ordering, quote_translation, textclean

PROMPT_VERSION = "app-answer-v14"
HRAG_RULES_REV = "r3"              # revision of the HRAG_* rules below (r2: BGG named explicitly, intent-first adds the rules' determinant)
TERM_PROMPT_VERSION = "app-answer-v14-term"
TERMS_PROMPT_VERSION = "app-answer-v15-terms"      # "explain the game terms" (no specific term)
DISPUTE_PROMPT_VERSION = "app-answer-v14-dispute2"  # a disagreement between players: verdict per position
DISPUTE_VERDICTS = ("right", "partly", "wrong", "unclear")
OPERATION = "app_answer"
CRITIC_VERSION = "critic2"          # prompt version suffix when the answer critic is on (qa/critic.py)
ROLE = "chat"
MIN_QUOTE_WORDS = 4
COVERAGE = 0.80
MAX_REQUEST_TOKENS = 6000    # default cap (experiments, Groq, local); the real cap is the PRIMARY model's (budget.model_cap)
REQUEST_SAFETY = 80          # the router's own token estimate can differ slightly from ours: keep a margin below the cap
GUARD_COMPLETION = 1600      # max_completion_tokens when the cap is 6000 (gpt-oss); 3000 for a 16000-cap model (budget)
JSON_MODE = {"type": "json_object"}
COVERAGE_PASS = True             # sequence / general questions: hidden inventory + code check + at most ONE repair call
COVERAGE_MIN_COMPLETION = 2500   # the inventory needs room in the completion: only for models with the big completion (cap >= 12000)
COVERAGE_VERSION = "+cov1"
COVERAGE_ALL = False             # also for specific / compat / edge-case / numeric / multi-part answers (narrow inventory); False: sequence + general only
COVERAGE_NARROW_VERSION = "+cov2"
REPAIR_MIN_COMPLETION = 1200

SYSTEM_TEMPLATE = (
    "You answer questions about board game rules. Use ONLY the rule excerpts provided by the user; "
    "do not use outside knowledge.\n"
    "Reply with ONE JSON object and nothing else, exactly of this shape:\n"
    '{{"answer": string, "refusal": boolean, "citations": [{{"doc": string, "page": integer, "quote": string, "quote_translation": string or null}}], "terms": [{{"original": string, "translation": string}}]}}\n'
    "Rules:\n"
    '1. Write "answer" in {lang}.\n'
    "2. Each excerpt starts with a header giving its document id and page; these are INTERNAL labels for the "
    "citations field only. NEVER write document ids, page numbers or markers like \"(document ..., page N)\" or "
    "\"[doc=...]\" in the answer text. Only when the excerpts come from several documents, say in plain words which "
    "one the rule comes from (e.g. the base game or a named expansion), without ids.\n"
    '3. If refusal is false, citations are REQUIRED: every sentence or group of sentences that STATES SOMETHING TAKEN FROM THE RULES (a fact, number, condition, exception, order of play) must be backed by a citation; one citation may back a whole group of related sentences. Sentences that only introduce, connect, summarise or explain in plain words need NO citation, and you must not cite a passage that does not state what the sentence says. "doc" and "page" are copied '
    'from the header of the excerpt used; "quote" is the COMPLETE passage of that excerpt that fully supports the sentence(s) it backs, copied VERBATIM, '
    "character by character, in the language of the document, as long as needed: for a step of a numbered or lettered list the WHOLE step including its follow-up sentences "
    "(e.g. \"Do not place any tiles...\", \"Return the remaining tiles to the box...\"), for a paragraph the paragraph. Never cut a quote before a number, condition, "
    "exception or follow-up sentence that the answer states. Never translate or paraphrase \"quote\" itself.\n"
    "3a. \"quote_translation\" is a translation of the WHOLE \"quote\" (every sentence of it) into {lang}. It must be faithful in meaning and EXACT in "
    "numbers, names and game terms: do not add or drop any content, do not paraphrase or summarise. Use the known "
    "translations of game terms (listed at the end, if any); do not translate names of cards, factions, characters or "
    "of the game. If {lang} is the language of the excerpt (no translation needed), set it to null.\n"
    '4. If the excerpts do not contain the answer, do not guess: set refusal to true, citations to [], and say '
    'briefly in "answer" that the provided rules do not answer the question.\n'
    "5. If the excerpts answer only part of the question, answer that part and state what is missing.\n"
    "6. If game settings are given, take them into account (rules often differ by player count or mode).\n"
    "7. FACTS and EXPLANATION. Every rule, number, condition or exception you state must come from the excerpts and be "
    "backed by a citation (rule 3). You may say a rule in your own words and add a short clarification that FOLLOWS from "
    "the cited passage (what it means in practice, why, its obvious consequence); cite the passage it is based on. Test: "
    "would a reader who sees only the cited quote agree that your sentence says the same thing or an obvious consequence "
    "of it? If not, leave the sentence out. You may also write your own framing: an opening sentence, transitions between "
    "parts, a short plain-words explanation of an unfamiliar term, a closing remark; these carry no citation, but they "
    "must not state any rule, number, exception or condition that the excerpts do not. Never generalise or extrapolate "
    "beyond the excerpts (a rule that mentions a 3-player game does not tell the total number of players), and never "
    "lose a fact that matters for the question. "
    "If the question is not answered directly, say plainly that the rules do not state it and give only what they do say.\n"
    "7a. DEPENDENT VALUES: every number must come from the rule it belongs to. If a quantity depends on a choice the "
    "question does not fix (difficulty, player count, variant, expansion), give it per option exactly as the rules do "
    "(e.g. \"4, 5 or 6 by difficulty\") or use the option the question names; never reuse a number from another rule "
    "(e.g. the player count) in its place.\n"
    "8. COMPOSE A REPLY TO THE ASKER, as an experienced player explaining at the table to someone who has never played. "
    "Do NOT retype the rulebook and do NOT follow its order, headings or sentence structure: work out what the asker needs "
    "and arrange the facts in the order that helps them (what first, what next, what to watch out for). Open with a "
    "one-sentence direct answer or framing, then give the details, grouped sensibly (related actions in one step or "
    "paragraph), with natural transitions. Use plain everyday words and short sentences; turn clumsy or legalistic "
    "phrasing into natural, idiomatic language. A fact that matters for the question must not be dropped, but a sentence "
    "of the rules that does not help the asker (a joke, an aside, a remark about the book itself, a reminder about something "
    "else) is not needed: leave it out. Explain every game term that a newcomer would not understand in a few words at "
    "its first mention, in the same sentence, using the excerpts' own explanation of it if they give one (rule 10a), "
    "and keep the term itself as the rules use it. Only the \"quote\" field is verbatim (rule 3); the answer text is NOT. "
    "Do not repeat the question and do not use bureaucratic phrases like \"згідно з правилами\" / \"according to the "
    "rules\" more than once.\n"
    "8a. FORMAT (plain text with light Markdown): the structure follows the QUESTION, not the rulebook. A short question "
    "gets 1-3 sentences, no headings. A broader one gets a one-sentence opening and then short paragraphs or a numbered "
    "list whose items are logical GROUPS of actions in the order the asker will do them, not one item per rulebook "
    "sentence. There is no fixed set of sections: add a part (goal, setup, turn, end of game, ...) only if the question "
    "asks for it. You may start a paragraph with a bold lead word only to label a part the question itself names, in the "
    "question's own words (in {lang}). Use only **bold**, paragraphs and lists; no headings, tables or links.\n"
    "9. Be concise.\n"
    "{t10}"
    "{t10a}"
    "{t11}"
    "12. ORDER: the excerpts are listed in the order of the document, for reference only. Arrange the answer for the asker "
    "(rule 8). Where the rules prescribe a sequence (who acts when, what happens before what), the answer must keep that "
    "sequence correct and complete, but it need not copy the rulebook's numbering or item boundaries.{known}"
)

# Rules 10 / 10a / 11 depend on whether the excerpts are already in the answer language (decided in CODE from the
# documents' language, see same_language): translating terms and adding originals only makes sense when they differ.
TERM_RULES_DIFFERENT = {
    "t10": '10. TERMINOLOGY: when the answer language differs from the language of the excerpts, then for game terms (components, actions, phases, states, names of rules) that appear in the excerpts, at the FIRST mention in the answer write the translation and right after it the original term in parentheses, e.g. "жетон влади (power counter)"; afterwards use the SAME translated variant without parentheses. Never invent different translations of one term. If the excerpts contain an established translation (the document is in the answer language), use it. Do not translate proper names of cards, factions or characters: keep them as in the original. Quotes stay verbatim in the original language (rule 3). NEVER translate or transliterate the name of the game, document titles, or names of cards, factions, characters (wrong: "Ark Nova (арк нова)"); parentheses with the original are ONLY for game terms, and the original must be copied exactly from the excerpts: if a term does not occur in the excerpts, write NO original for it (never add a term from your own knowledge of the game).\n',
    "t10a": '10a. The reader may never have played: at the first mention of a game-specific term that is not self-explanatory (a phase, track, action or component name, a role, a kind of card or deck), add a few words saying what it is, taken ONLY from the excerpts, and do not guess if they do not say (e.g. "перерва (Break) — етап між ходами, коли ..."). Translate headings and step names too; never leave English headings in a {lang} answer and never calque them word by word.\n',
    "t11": '11. "terms": when the answer language differs from the language of the excerpts, list 1-4 game terms you translated in the answer, as {{"original": term exactly as in the excerpts, "translation": the translation you used}}. Only terms that occur in the excerpts. Otherwise "terms": [].\n',
}
# experiments/term_notes.yaml, variant B: no originals in the text at all; the UI shows them in a term note
# (qa/term_notes.py) built from "terms".
TERM_NOTES_VERSION = "tn1"
TERM_RULES_NOTES = {
    "t10": '10. TERMINOLOGY: the excerpts are in another language than the answer. Write the WHOLE answer in {lang}: translate game terms (components, actions, phases, states, roles, names of rules) and use ONE translation per term throughout. Do NOT write the original term in parentheses or anywhere in the answer text and never mix languages in a sentence: the reader sees each original separately, from "terms" (rule 11). If the excerpts contain an established {lang} translation, use it. Proper names of cards, factions or characters are names, not terms: keep them as written in the excerpts. Quotes stay verbatim in the original language (rule 3). Never translate or transliterate the name of the game or document titles.\n',
    "t10a": '10a. The reader may never have played: at the first mention of a game-specific term that is not self-explanatory (a phase, track, action or component name, a role, a kind of card or deck), add a few words saying what it is, taken ONLY from the excerpts, in {lang} and without the original term, and do not guess if they do not say. Translate headings and step names too; never leave headings in another language and never calque them word by word.\n',
    "t11": '11. "terms": list EVERY game term you translated in the answer (at most 6, the most important first), as {{"original": the term exactly as written in the excerpts, "translation": the translation exactly as you wrote it in the answer}}. Only terms that occur in the excerpts.\n',
}


def term_notes_on() -> bool:
    try:
        from ..config import get_settings
        return bool(get_settings().TERM_NOTES)
    except Exception:  # noqa: BLE001
        return False


TERM_RULES_SAME = {
    "t10": '10. TERMINOLOGY: the excerpts are already in {lang}, the language of the answer. Use the game terms EXACTLY as the excerpts write them and keep the same wording for one term throughout. Do NOT add a translation or an original term in parentheses, and do not use any term, name or wording from outside the excerpts (for example from another edition or language of the game); if the excerpts do not contain a term, describe the thing in plain words instead. Parentheses are for short clarifications in {lang} only. Never translate or transliterate the name of the game, document titles, or names of cards, factions, characters.\n',
    "t10a": '10a. The reader may never have played: at the first mention of a game-specific term that is not self-explanatory (a phase, track, action or component name, a role such as a race or class, a kind of card or deck), add a few words saying what it is, taken ONLY from the excerpts, in plain words and without any original-language term in parentheses. If the excerpts do not say what it is, use the term as written and do not guess.\n',
    "t11": '11. "terms": always [].\n',
}

TERM_ADDENDUM = (
    "\n13. TERM QUESTION (the user asks what a game term means). This overrides the last sentence of rule 7 for this "
    "case. If there is no direct definition but the excerpts describe the role or use of the term, ASSEMBLE a short "
    "description from 2-3 excerpts (what it is, where it is used, what it affects), with citations (rule 3), and do NOT "
    "refuse. If there is no formal definition, say so in one sentence at the start (e.g. \"There is no direct definition, "
    "but the rules show that...\", in the answer language). Invent nothing outside the excerpts. Set refusal to true only "
    "if the excerpts do not mention the term at all. The term may be written in another language than the excerpts: "
    "match it to the equivalent term in the excerpts.")


TERMS_ADDENDUM = (
    "\n16. TERMS OVERVIEW (the user asks to explain the terms of the game in general; no single term is named). This "
    "overrides rule 9 (concise) and the short-answer format of 8a. Write a list of the game's key terms and explain "
    "each one. Start with one short sentence that says what the list is for, then one list item per term: the bold term "
    "(in {lang}{orig}), a dash, and an explanation in plain everyday words for someone who has never played (not the "
    "rulebook wording): what the thing IS FOR in play, built ONLY from the excerpts and the game notes and what obviously "
    "follows from them. TERM LIST: if the user message has \"Game notes\" that list the key concepts of the game, make "
    "exactly one item for EACH listed concept, in the listed order, with the term as written in the rules (the first name "
    "of the line), and do not add terms of your own or skip any; the line's role text says what the concept is for, "
    "and its pages say which excerpts describe it. Otherwise take the terms from the glossary / index / appendix excerpts "
    "when there are any, else from the passages that define or introduce vocabulary in the setup and turn sections "
    "(capitalised, bold or quoted terms, names of phases, actions, components, tracks and states), the ones a new player "
    "meets first at the top, then the others in the order of the document. Back EVERY term with a citation (rule 3) "
    "holding a complete verbatim passage of the excerpts that defines or describes it (for a listed concept: one of the "
    "excerpts of its pages); do not list a term without one and do not invent terms or meanings. The explanation may be "
    "your own plain words (which need no extra citation) as long as it says nothing the notes and excerpts do not. Do "
    "not limit the number of terms or the length of quotes. Set refusal to true only if the excerpts contain no game "
    "terms at all.\n"
)


@dataclass
class HragLayers:
    """Experiment layers of the hierarchical-RAG prototype (experiments/hierarchical_rag.yaml, qa/hrag.py). None everywhere
    in the product (flags off). notes: chunk id -> stage-1 context line shown before the chunk (V1+); block: text of the
    labelled sources after the excerpts (game-model units and BoardGameGeek data, V2+); intent_first / plan: extra
    instructions (V2+ / V3)."""
    name: str
    notes: dict = field(default_factory=dict)
    block: str = ""
    intent_first: bool = False
    plan: bool = False


HRAG_NOTES_RULE = (
    "\n17. EDITOR'S NOTES. Some excerpts are preceded by a line \"Note on the next excerpt (not rules text): ...\". It "
    "says where that excerpt sits in the rulebook and what it is about. It is NOT rules text: never quote it, never cite it, "
    "never copy it; use it only to understand the role of the excerpt in the game.\n"
)

HRAG_SOURCES_RULE = (
    "\n18. LABELLED BACKGROUND SOURCES. After the excerpts the user message may contain (a) \"Game notes\": short "
    "summaries of how the game works, generated from the same rulebook, and (b) \"BoardGameGeek data\": facts about the "
    "game from the BoardGameGeek website, which are NOT part of the rulebook. Neither is an excerpt: never put them in "
    "\"citations\", never write a marker or a quote for them. Game notes help you understand how the concepts fit "
    "together so that you can explain them; a rule, number or condition may still be stated as a rule only if an excerpt "
    "supports it (rules 3 and 7). Use BoardGameGeek data only when it helps to answer the question (for example for how many players or how long a game lasts). If you use it, name the source explicitly in the answer, in the answer language, by writing the name \"BoardGameGeek\" itself (for example \"according to BoardGameGeek\"; never \"a website\", \"external data\" or \"online\"), and do not present it as a statement of the rulebook. Do not mention a field that is not given.\n"
)

HRAG_INTENT_RULE = (
    "\n19. INTENT FIRST. Answer exactly what the question asks, in the first sentence. If the rules do not state what is "
    "asked, say so plainly in the first sentence, and then give what the rules say that determines or bears on it (for "
    "example the condition under which something ends). Never answer a different question than the one asked. When the "
    "rules do not state it but BoardGameGeek data does, give that value right after, with the source named (\"according "
    "to BoardGameGeek ...\"), and then, as a separate sentence, say what the rules say determines it: look in the excerpts and game notes for "
    "the end-of-game condition, the number of rounds or turns, or what each turn consists of, and state it; skip this only if "
    "nothing of the kind is given, and never invent a number the rules do not give.\n"
)

HRAG_PLAN_RULE = (
    "\n20. PLAN (a hidden working field, never shown to the user). The JSON object has one more field, \"plan\": string, "
    "written FIRST, before everything else. In at most 70 words (any language) it states: what the asker really needs to "
    "know or do; which concepts of the game a newcomer must understand for that and how they connect; what the excerpts "
    "do not state. Then write \"answer\" so that it follows this plan. Never write the plan, or any mention of it, in "
    "\"answer\".\n"
)


def hrag_system_addendum(h: HragLayers | None) -> str:
    if h is None:
        return ""
    return ((HRAG_NOTES_RULE if h.notes else "") + (HRAG_SOURCES_RULE if h.block else "")
            + (HRAG_INTENT_RULE if h.intent_first else "") + (HRAG_PLAN_RULE if h.plan else ""))


def known_terms_text(known: dict | None) -> str:
    if not known:
        return ""
    items = list(known.items())[:15]
    return ("\nKnown translations used earlier in this game (use exactly these, same wording): "
            + "; ".join(f"{o} = {t}" for o, t in items) + ".")


@dataclass
class CitationResult:
    document_id: str
    page: int
    quote: str
    verified: bool | None
    page_match: bool | None = None
    quote_translation: str | None = None
    translation_checked: bool | None = None
    chunk_id: str | None = None          # the retrieved chunk that verified the quote (None: unverified / not found)


@dataclass
class AnswerResult:
    answer: str
    refusal: bool
    citations: list[CitationResult]
    lang: str
    model: str
    provider: str
    fallback_used: bool
    latency_s: float
    prompt_tokens: int
    completion_tokens: int
    prompt_version: str = PROMPT_VERSION
    parse_failed: bool = False          # output was not valid JSON twice: plain text, no citations
    retried: bool = False
    used_chunk_ids: list[str] = field(default_factory=list)
    terms: list[dict] = field(default_factory=list)      # [{original, translation}] found in the excerpts
    coverage: dict | None = None         # {inventory_n, steps_n, missing_n, repaired, ...}; None: no coverage step
    inventory: list[str] = field(default_factory=list)   # hidden inventory of the model (diagnostics, not shown)
    truncation: str = "ok"               # ok | retried | fallback | failed (answer looked cut off, see qa/truncation.py)
    truncation_signals: list[str] = field(default_factory=list)
    origterms: dict | None = None        # {unsupported, share, action: stripped|retried|kept} when invented originals were found
    foreign: dict | None = None          # {leaks, action: none|retried|rejected} when Latin-script leaks were found in a non-Latin answer
    lang_check: str = "ok"               # ok | skip | unsure | retried (wrong language, the retry fixed it) | fallback | failed
    critic: dict | None = None           # answer critic diagnostics {status, used_revision, issues, ...}; None: critic off / not run
    plan: str | None = None              # V3 prototype only: the hidden plan field of the reply (diagnostics, not shown)
    dispute: dict | None = None          # dispute mode: {"positions": [{who, claim, verdict}]} (validated), else None

    @property
    def tokens(self) -> dict:
        return {"prompt": self.prompt_tokens, "completion": self.completion_tokens}


_LANG_NAMES: dict[str, str] = {}


def lang_name(code: str | None) -> str:
    """Full lingua language map (ISO 639-1 -> English name); unknown -> 'the language of the question'."""
    if not _LANG_NAMES:
        from lingua import Language
        for lg in Language.all():
            _LANG_NAMES[lg.iso_code_639_1.name.lower()] = lg.name.title()
    return _LANG_NAMES.get((code or "").lower(), "the same language as the question")


def _get(o: Any, k: str):
    return o.get(k) if isinstance(o, dict) else getattr(o, k, None)


def _settings_text(settings: Any) -> str:
    if not settings:
        return ""
    parts = []
    if _get(settings, "players") is not None:
        parts.append(f"players: {_get(settings, 'players')}")
    if _get(settings, "mode"):
        parts.append(f"mode: {_get(settings, 'mode')}")
    for k, v in (_get(settings, "extra") or {}).items():
        parts.append(f"{k}: {v}")
    return "Game settings: " + "; ".join(parts) + "\n\n" if parts else ""


def format_fragment(c: Any, note: str | None = None) -> str:
    """`note` (prototype V1+): the stage-1 context line of the chunk, shown on its own line before the fragment."""
    pages = _get(c, "pages") or [1]
    base = f"[doc={_get(c, 'document_id')} page={pages[0]}] {_get(c, 'text').strip()}"
    return f"Note on the next excerpt (not rules text): {note}\n{base}" if note else base


GENERAL_ADDENDUM = (
    "\n7. This question is broad. Answer it as a helpful explainer would: start with one or two sentences that say what the "
    "game is about or what the answer covers, then give the parts that matter to the asker, in a natural order for them, "
    "built only from the fragments. If the question is about the game as a whole (e.g. 'what is the game about', 'how to "
    "play'), cover what the fragments support of: the goal; what is needed to start in a few words; how a turn goes; how "
    "the game ends. Otherwise cover ONLY the aspects the question asks about. Skip any part the fragments do not cover "
    "instead of guessing. Do not refuse just because the fragments also describe individual mechanics; summarise what they say.\n"
)


SEQUENCE_ADDENDUM = (
    "\n14. SEQUENCE QUESTION (start, setup, order of play, steps). This overrides any instruction above to keep the answer "
    "very short. Compose the reply for someone who wants to do it: (1) one or two sentences of direct answer or framing; "
    "(2) what is needed or decided first, if the excerpts say it (players, components, roles, who goes first); (3) the "
    "actions in the order the asker will do them, grouped into a few logical steps (a numbered list is fine; one item "
    "may hold several related actions; do not copy the rulebook's item boundaries or numbering); (4) how play begins "
    "and, if the excerpts say it, what to watch out for. Cover the sequence from its beginning to its end as far as the "
    "fragments go (every phase or step they describe), never only its first part, and never end on an unfinished list. "
    "Do not write the steps as one block of text: use a numbered list (or short paragraphs separated by blank lines). Keep EVERY fact of the fragments that matters for the question "
    "(who, what, how many, in which order, conditions, exceptions), but not the document's structure or its remarks about "
    "itself. Explain unfamiliar terms in a few words from the fragments (rule 10a). Back each step or group of rule "
    "statements with a citation holding the complete verbatim passage (rule 3); the opening, transitions and plain-word "
    "explanations need none. If the fragments end before the sequence does, do not guess the rest.\n"
)


COVERAGE_ADDENDUM = (
    "\n15. INVENTORY (a hidden working field, never shown to the user). The JSON object has one more field, "
    "\"inventory\": [string], and you write it FIRST, before \"answer\". It lists, in the order of the document, every "
    "distinct rule, step or fact of the excerpts that is relevant to THIS question, covering the whole span the question "
    "asks about (all phases or steps, from the first to the last): one short string (at most 14 words, "
    "in {lang}) per item, ending with the label [document id, page]; the label belongs to the inventory ONLY - never write "
    "it, nor any document id or page number, in \"answer\". Do not skip small items (who starts and which marker they "
    "take, how shared components are laid out, 'no X in the first turns', exceptions, counts and numbers). Then write "
    "\"answer\" so that EVERY inventory item is expressed in it (related items may share a sentence, but none may be "
    "dropped), with citations as in rule 3. List only what the excerpts state.\n"
)

COVERAGE_NARROW_ADDENDUM = (
    "\n15. INVENTORY (a hidden working field, never shown to the user). The JSON object has one more field, "
    "\"inventory\": [string], and you write it FIRST, before \"answer\". It lists the facts of the excerpts that this "
    "question NEEDS for a complete and correct reply: the direct answer, and each condition, exception, number, limit "
    "or alternative that changes or qualifies it; a question with several parts needs an item for every part. At most "
    "8 items, one short string (at most 14 words, in {lang}) per item, ending with the label [document id, page]; the "
    "label belongs to the inventory ONLY - never write it, nor any document id or page number, in \"answer\". Do NOT list "
    "facts the question does not ask for, even if the excerpts state them. Then write \"answer\" as a natural reply to "
    "the asker that states EVERY inventory item (related items may share a sentence), with citations as in rule 3. "
    "The answer is only as long as these items need: no padding, no background, no list of unrelated facts. "
    "List only what the excerpts state.\n"
)


DISPUTE_ADDENDUM = (
    "\n16. DISPUTE. The asker describes a disagreement between players about a rule: who claims what. The JSON object has "
    "one more field, \"dispute\": {{\"positions\": [{{\"who\": string, \"claim\": string, \"verdict\": "
    "\"right\"|\"partly\"|\"wrong\"|\"unclear\"}}]}}, written BEFORE \"answer\". List every position the asker "
    "describes (usually two), in the order they are described: \"who\" names that side the way the asker does (a name, "
    "\"I\", \"my friend\", in {lang}); \"claim\" restates it in at most 15 words in {lang}. Verdict, decided ONLY from "
    "the excerpts: right = the excerpts confirm the claim; wrong = they contradict it; partly = part of it is right; "
    "unclear = the excerpts do not mention the point at all. Judge every claim FOR THE SITUATION IN DISPUTE (the action, "
    "card, moment the asker describes): a claim that is true only for a different action, card or situation is wrong "
    "here (you may add where it does apply); partly is only for a claim that is itself half right for this situation. "
    "Never decide from general knowledge of the game: if the excerpts do not state the deciding rule, every position is "
    "unclear and the answer says that the provided rules do not settle it. "
    "Then write \"answer\": its first sentence says plainly who is right, in agreement with the verdicts (or that both "
    "are partly right / nobody is / the rules do not say), naming the sides as the asker does; then the rule that decides "
    "it, with citations (rule 3); then, briefly, what the other side misses. The answer is in {lang} only: never paste "
    "the rules text in another language into it (quotes belong in the citations). Be neutral and friendly: judge the "
    "claims, not the people.\n"
)


def coverage_wanted(mode: str | None, sequence: bool, flag: bool | None = None) -> bool:
    """Does this kind of question get the coverage step? Never term questions; sequence and general questions always (when
    the step is on), every other answer (specific, compat, edge case, numeric, multi-part) when COVERAGE_ALL."""
    on = COVERAGE_PASS if flag is None else flag
    return bool(on and mode not in ("term", "terms") and (sequence or mode == "general" or COVERAGE_ALL))


def coverage_narrow(mode: str | None, sequence: bool) -> bool:
    """Narrow inventory (only what the question needs) for questions that are neither sequence nor general."""
    return not sequence and mode != "general"


def coverage_active(cap: int, mode: str | None, sequence: bool, flag: bool | None = None) -> bool:
    """Is the inventory instruction part of the request? See coverage_wanted; only when the model's completion is big
    enough to hold the inventory next to the answer."""
    return bool(coverage_wanted(mode, sequence, flag) and budget.answer_completion(cap) >= COVERAGE_MIN_COMPLETION)


def build_messages(question: str, chunks: Sequence[Any], lang: str, settings: Any = None,
                   max_completion: int | None = None, mode: str | None = None,
                   known_terms: dict | None = None, doc_rank: dict[str, int] | None = None,
                   sequence: bool = False, cap: int | None = None,
                   coverage: bool | None = None, same_lang: bool = False,
                   hrag: HragLayers | None = None) -> tuple[list[dict], list[Any]]:
    """same_lang: all excerpts are already in the answer language -> rules 10/10a/11 forbid originals in parentheses.
    Trims trailing (lowest-ranked) fragments until estimate + max_completion <= cap (default 6000; the primary
    model's cap in the app), THEN puts the kept ones in document order (doc_rank -> page -> position).
    max_completion=None -> budget.answer_completion(cap). Returns (messages, used chunks in document order)."""
    cap = MAX_REQUEST_TOKENS if cap is None else cap
    max_completion = budget.answer_completion(cap) if max_completion is None else max_completion
    system = SYSTEM_TEMPLATE.format(lang=lang_name(lang), known=known_terms_text(known_terms),
                            **{k: v.format(lang=lang_name(lang)) for k, v in
                               (TERM_RULES_SAME if same_lang else TERM_RULES_NOTES if term_notes_on()
                                else TERM_RULES_DIFFERENT).items()})
    if mode == "term":
        system += TERM_ADDENDUM
    elif mode == "terms":
        system += TERMS_ADDENDUM.format(lang=lang_name(lang), orig="" if same_lang else
                                           ", with the original in parentheses at the first mention, rule 10")
    elif mode == "general":
        system += GENERAL_ADDENDUM
    elif mode == "dispute":
        system += DISPUTE_ADDENDUM.format(lang=lang_name(lang))
    if sequence and mode not in ("term", "terms"):
        system += SEQUENCE_ADDENDUM
    if coverage_active(cap, mode, sequence, coverage):
        system += (COVERAGE_NARROW_ADDENDUM if coverage_narrow(mode, sequence) else COVERAGE_ADDENDUM).format(lang=lang_name(lang))
    system += hrag_system_addendum(hrag)
    notes = hrag.notes if hrag is not None else {}
    used = list(chunks)
    while True:
        shown = ordering.sort_chunks(used, doc_rank)
        body = "Rule excerpts:\n\n" + ("\n\n".join(format_fragment(c, notes.get(_get(c, "id"))) for c in shown)
                                       if shown else "(none)")
        if hrag is not None and hrag.block:
            body += "\n\n" + hrag.block
        user = f"{body}\n\n{_settings_text(settings)}Question: {question}"
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        if estimate_tokens(msgs) + max_completion + REQUEST_SAFETY <= cap:
            return msgs, shown
        if not used:
            raise ValueError("question + prompt alone exceed the request cap")
        used.pop()


def fragment_cost(c: Any, note: str | None = None) -> int:
    """Tokens one fragment adds to the request (header + text + the blank line between fragments), by the same estimator
    as the request guard. `note`: prototype context line shown before the fragment (qa/hrag.py)."""
    return max(1, estimate_tokens([{"role": "user", "content": format_fragment(c, note) + "\n\n"}]) - 6)


def context_budget(question: str, lang: str, settings: Any = None, max_completion: int | None = None,
                   mode: str | None = None, known_terms: dict | None = None, sequence: bool = False,
                   cap: int | None = None, coverage: bool | None = None, same_lang: bool = False) -> int:
    """Tokens left for fragments in THIS request: cap - max_completion - (system prompt + question + settings + the
    empty 'Rule excerpts' frame). Computed with build_messages' own wording, so no tail trimming is needed."""
    cap = MAX_REQUEST_TOKENS if cap is None else cap
    max_completion = budget.answer_completion(cap) if max_completion is None else max_completion
    msgs, _ = build_messages(question, [], lang, settings, max_completion, mode, known_terms, None, sequence, cap, coverage, same_lang)
    return max(0, cap - max_completion - REQUEST_SAFETY - estimate_tokens(msgs))


def same_language(chunks: Sequence[Any], no_translate_docs: set[str] | None) -> bool:
    """True if EVERY excerpt comes from a document written in the answer language (service: documents whose language
    equals the question language = no_translate_docs, the same test that decides whether a quote needs a translation)."""
    ids = {_get(c, "document_id") for c in chunks}
    return bool(ids) and bool(no_translate_docs) and ids <= set(no_translate_docs)


def check_citations(cits, chunks: Sequence[Any]) -> list[CitationResult]:
    """DECISIONS 27: < 4 words -> verified None; coverage >= 0.80 in a chunk of the cited document first (page_match =
    cited page is among the verifying chunk's pages), else in any chunk (page_match False); otherwise verified False."""
    out: list[CitationResult] = []
    ctx = [{"text": _get(c, "text")} for c in chunks]

    def pages_of(i):
        return list(_get(chunks[i], "pages") or [1])

    for c in cits:
        if len(words(c.quote)) < MIN_QUOTE_WORDS:
            out.append(CitationResult(c.doc or "", c.page or 1, c.quote, None))
            continue
        same = [i for i, ch in enumerate(chunks) if _get(ch, "document_id") == c.doc]
        good = [i for i in same if verify_quote(c.quote, [ctx[i]], COVERAGE).verified]
        good.sort(key=lambda i: ":figdesc:" in str(_get(chunks[i], "id") or ""))     # rulebook text before a figure description
        if good:
            pm = c.page is not None and any(c.page in pages_of(i) for i in good)
            out.append(CitationResult(c.doc, c.page if c.page is not None else pages_of(good[0])[0], c.quote, True, pm,
                                      chunk_id=_get(chunks[good[0]], "id")))
            continue
        a = verify_quote(c.quote, ctx, COVERAGE)
        if a.verified:
            ch = chunks[a.chunk_index]
            out.append(CitationResult(_get(ch, "document_id"),
                                      c.page if c.page is not None else pages_of(a.chunk_index)[0],
                                      c.quote, True, False, chunk_id=_get(ch, "id")))
        elif (w := _spanning(c.quote, chunks, ctx)) is not None:       # a long quote that runs across a chunk boundary
            ch = chunks[w]
            out.append(CitationResult(_get(ch, "document_id"),
                                      c.page if c.page is not None else pages_of(w)[0], c.quote, True, False,
                                      chunk_id=_get(ch, "id")))
        else:
            out.append(CitationResult(c.doc or "", c.page or 1, c.quote, False, None))
    return out


def _spanning(quote: str, chunks: Sequence[Any], ctx: list[dict], max_join: int = 3) -> int | None:
    """Index of the chunk (the one holding most of the quote) if >= COVERAGE of the quote's words are found in 2-3
    consecutive chunks of one document (a whole step with follow-up sentences can cross a chunk boundary)."""
    for n in range(2, max_join + 1):
        for i in range(len(chunks) - n + 1):
            grp = range(i, i + n)
            if len({_get(chunks[k], "document_id") for k in grp}) != 1:
                continue
            if verify_quote(quote, [{"text": " ".join(ctx[k]["text"] for k in grp)}], COVERAGE).verified:
                return max(grp, key=lambda k: verify_quote(quote, [ctx[k]], COVERAGE).coverage)
    return None


def extract_terms(raw: str | None, used: Sequence[Any]) -> list[dict]:
    """Optional `terms` of the answer JSON; kept only if the original occurs in the excerpts (case-insensitive)."""
    try:
        v = loads_lenient(raw)["terms"]
    except Exception:  # noqa: BLE001
        return []
    ctx = " ".join(" ".join((_get(c, "text") or "").lower().split()) for c in used)
    out, seen = [], set()
    for t in v if isinstance(v, list) else []:
        o = " ".join(str(_get(t, "original") or "").split())
        tr = " ".join(str(_get(t, "translation") or _get(t, "translation_uk") or "").split())
        if (o and tr and o.lower() in ctx and o.lower() != tr.lower() and o.lower() not in seen
                and len(o) <= 60 and len(tr) <= 80):
            seen.add(o.lower())
            out.append({"original": o, "translation": tr})
    return out[:6 if term_notes_on() else 4]


def strip_internal_refs(text: str) -> str:
    """Remove internal document-id / page / source-label markers the model leaks into the answer text (shape rules in
    qa/textclean.py)."""
    return textclean.strip_internal_refs(text)


def dedup_answer(text: str, embed=None, info: dict | None = None, start: int = 0) -> str:
    """No-LLM removal of near-duplicate sentences (qa/textclean.py); never fails the answer."""
    log: list[str] = []
    try:
        enc = embed
        if enc is None:
            from ..ingest import indexer
            enc = indexer.get_encoder()
        out = textclean.dedup_sentences(text, log=log, embed=enc, start=start)
    except Exception:  # noqa: BLE001
        return text
    if log and info is not None:
        info.setdefault("dedup_removed", []).extend(log)
    return out


def attach_translations(cits: list[CitationResult], raw: str | None, no_translate_docs: set[str] | None,
                        memory: dict | None) -> None:
    """Fills quote_translation/translation_checked from the model's raw JSON (same order as parsed citations) after the
    code check (quote_translation.finalize). `verified` is never touched. No translation for documents in the answer
    language and for citations whose original quote was not found."""
    try:
        raw_c = loads_lenient(raw)["citations"]
    except Exception:  # noqa: BLE001
        return
    if not isinstance(raw_c, list) or len(raw_c) != len(cits):
        return
    for c, rc in zip(cits, raw_c):
        tr = rc.get("quote_translation") if isinstance(rc, dict) else None
        skip = c.verified is False or c.document_id in (no_translate_docs or set())
        c.quote_translation, c.translation_checked = quote_translation.finalize(c.quote, tr, skip=skip, memory=memory)


def _raw_translations(raw: str | None) -> list[str]:
    try:
        v = loads_lenient(raw)["citations"]
    except Exception:  # noqa: BLE001
        return []
    return [str(c.get("quote_translation") or "") for c in v if isinstance(c, dict)] if isinstance(v, list) else []


def _term_originals(raw: str | None) -> list[str]:
    try:
        v = loads_lenient(raw)["terms"]
    except Exception:  # noqa: BLE001
        return []
    return [str(_get(t, "original") or "") for t in v if isinstance(v, list)] if isinstance(v, list) else []


def _digest(r, parsed):
    """(failed, answer text) of one model reply."""
    failed = bool(parsed.parse_error) or parsed.fmt != "json"
    text = parsed.answer.replace(REFUSAL_MARKER, "").strip() if failed else parsed.answer
    if failed and (salv := salvage_answer(r.text)):       # truncated JSON: show the answer text, not raw JSON
        text = salv
    return failed, strip_internal_refs(text)


def _append_missing(pending, text: str, used, same_lang: bool, embed, info: dict, lang: str = "en") -> tuple[str, list[CitationResult]]:
    """Non-destructive tail of the coverage step: items still missing from the FINAL answer that have a verified excerpt
    sentence are appended as one short paragraph (the item's own wording, its citation = that sentence). Items without
    a verified quote, or whose wording is not in the answer language (a model sometimes writes its inventory in the
    language of the excerpts), are not added. info["action"] = appended | kept; info["appended"] lists the added texts."""
    from types import SimpleNamespace
    try:
        plan = cov.append_plan(pending, used, text, same_lang, embed)
    except Exception:  # noqa: BLE001  (encoder unavailable: keep the answer as it is)
        plan = []
    cits: list[CitationResult] = []
    sents: list[str] = []
    for p in plan:
        c = check_citations([SimpleNamespace(doc=p["doc"], page=p["page"], quote=p["quote"])], used)[0]
        if c.verified and langcheck.check(p["text"], lang, []) not in ("wrong", "unsure"):
            cits.append(c)
            sents.append(p["text"])
    if not sents:
        info["action"] = "kept"
        return text, []
    info.update(action="appended", appended=sents, appended_n=len(sents))
    return text.rstrip() + "\n\n" + " ".join(sents), cits


def _finish_appended(router, before: str, text: str, extra: list[CitationResult], info: dict, embed,
                     no_translate_docs: set[str] | None, memory: dict | None, lang: str) -> tuple[str, list[CitationResult]]:
    """The appended coverage paragraph is checked like the rest of the answer: a sentence that repeats the earlier text is
    dropped (textclean, offset-limited to the paragraph) and a citation from a document in another language than the answer
    gets a translation (one call, same code check as the model's own translations); no translation -> sentence and citation
    are dropped. Returns the final (text, extra citations)."""
    sents = list(info.get("appended") or [])
    if len(sents) != len(extra):
        return text, extra
    start = len(before.rstrip())
    deduped = dedup_answer(text, embed, info, start=start) if text.rstrip() != before.rstrip() else text
    keep = [i for i, snt in enumerate(sents) if snt in deduped]
    need = [i for i in keep if extra[i].document_id not in (no_translate_docs or set())]
    if need:
        trs = quote_translation.translate_quotes(router, router.model_for(ROLE), [extra[i].quote for i in need],
                                                 lang_name(lang), memory)
        for i, tr in zip(need, trs):
            extra[i].quote_translation, extra[i].translation_checked = quote_translation.finalize(extra[i].quote, tr, skip=False,
                                                                                                memory=memory)
            if not extra[i].quote_translation:
                keep.remove(i)
    if len(keep) == len(sents):
        return deduped, extra
    base = before.rstrip()
    new_text = base + ("\n\n" + " ".join(sents[i] for i in keep) if keep else "")
    info.update(appended=[sents[i] for i in keep], appended_n=len(keep), action="appended" if keep else "kept")
    return new_text, [extra[i] for i in keep]


def answer(router, question: str, chunks: Sequence[Any], lang: str, settings: Any = None, *,
           mode: str | None = None, known_terms: dict | None = None,
           no_translate_docs: set[str] | None = None, doc_rank: dict[str, int] | None = None,
           sequence: bool = False, coverage: bool | None = None, step_chunk_ids: Sequence[str] = (),
           embed=None, game_title: str | None = None, hrag: HragLayers | None = None,
           critic: bool | None = None) -> AnswerResult:
    """coverage: None -> COVERAGE_PASS. Sequence / general questions (never term): the request asks for a hidden
    `inventory`; after the answer a code check (qa/coverage.py) finds inventory items / seed-chunk steps that neither the
    answer text nor its citations express; if any, ONE repair call (same model) asks for the complete JSON including
    them. The repaired reply replaces the first only if its citations still verify (none lost), no covered item is lost
    and fewer items are missing."""
    model = router.model_for(ROLE)
    cap = budget.model_cap(router, model)
    excluded: list[str] = []
    same = same_language(chunks, no_translate_docs)
    state: dict[str, Any] = {}
    eligible = coverage_wanted(mode, sequence, coverage)
    narrow = coverage_narrow(mode, sequence)
    pending: list = []                  # inventory items / steps still missing in the final answer (appended at the end)

    def build(c: int) -> list[dict]:
        m, state["used"] = build_messages(question, chunks, lang, settings, mode=mode, known_terms=known_terms,
                                          doc_rank=doc_rank, sequence=sequence, cap=c, coverage=eligible, same_lang=same,
                                          hrag=hrag)
        state["completion"] = budget.answer_completion(c)
        return m

    from ..config import get_settings
    reasoning = get_settings().CHAT_REASONING or None      # chat answer call only (not repair / critic / service calls)
    think = {"reasoning_effort": reasoning} if reasoning else {}

    def call(extra: list[dict], use_cache: bool):
        """One router call. If only candidates with a smaller cap are left (primary failed, fallback too small for this
        request), the request is rebuilt for that cap (lowest-ranked fragments trimmed) and sent to the remaining ones."""
        nonlocal cap
        while True:
            m = state.get("msgs") or build(cap)
            state["msgs"] = m
            try:
                return router.complete(model, m + extra, state["completion"], OPERATION, temperature=0,
                                       response_format=JSON_MODE, use_cache=use_cache, allow_fallback=True,
                                       use_model_params=True, exclude=excluded, **think)
            except SmallerRequestNeeded as e:
                if e.cap >= cap:
                    raise e.cause or e
                cap = e.cap
                excluded.extend(t for t in e.tried if t not in excluded)
                state["msgs"] = None

    r = call([], True)
    parsed = parse_answer(r.text)
    pt, ct, lat, retried = r.prompt_tokens, r.completion_tokens, r.latency_s, False
    if parsed.parse_error or parsed.fmt != "json":
        retried = True
        r = call([{"role": "user", "content": "Your previous reply was not a valid JSON object of the required "
                   "shape. Reply again with ONLY that JSON object."}], False)
        parsed = parse_answer(r.text)
        pt, ct, lat = pt + r.prompt_tokens, ct + r.completion_tokens, lat + r.latency_s
    used = state["used"]
    failed, text = _digest(r, parsed)
    trunc_state, trunc_sig = "ok", truncation.signals(None if parsed.refusal else text, r.finish_reason)
    if trunc_sig:
        # cut-off answer = failed quality gate: ONE retry on the same model (explicit "finish it" note), then another model
        # of the chain; a replacement must parse as JSON, not be cut itself and not be a refusal when the first was not.
        note = {"role": "user", "content": "Your previous reply was cut off before it was complete. Reply again with ONLY "
                "the complete JSON object: finish every sentence and list item, and keep the wording compact so the whole "
                "object fits (short \"inventory\" if you use one)."}
        trunc_state = "failed"
        for stage, name in ((0, "retried"), (1, "fallback")):
            try:
                if stage == 1:
                    excluded.append(r.model)
                r4 = call([note], False)
            except Exception:  # noqa: BLE001  (limit / transport / no other model: keep what we have)
                continue
            pt, ct, lat = pt + r4.prompt_tokens, ct + r4.completion_tokens, lat + r4.latency_s
            p4 = parse_answer(r4.text)
            f4, t4 = _digest(r4, p4)
            if f4 or (p4.refusal and not parsed.refusal) or truncation.signals(None if p4.refusal else t4, r4.finish_reason):
                continue
            r, parsed, failed, text = r4, p4, f4, t4
            trunc_state = name
            break
    cits = [] if failed else check_citations(parsed.citations, used)
    cov_info, inventory = None, []
    has_inv = "15. INVENTORY" in str(state["msgs"][0]["content"])
    if eligible and not failed and not parsed.refusal:
        inventory = cov.parse_inventory(r.text) if has_inv else []
        steps = cov.step_items(used, step_chunk_ids) if sequence else []
        rep = cov.check(inventory, steps, text, [c.quote for c in cits if c.verified is not False],
                        _raw_translations(r.text), embed=embed)
        cov_info = rep.to_dict()
        if rep.missing:
            pending = list(rep.missing)
            instr = cov.repair_instruction(rep.missing, lang_name(lang), narrow=narrow)
            msgs = list(state["msgs"]) + [{"role": "assistant", "content": r.text}, {"role": "user", "content": instr}]
            mcap = budget.model_cap(router, r.model)
            comp = min(budget.answer_completion(mcap), mcap - estimate_tokens(msgs) - REQUEST_SAFETY)
            if comp < max(REPAIR_MIN_COMPLETION, int(r.completion_tokens * 1.3)):
                cov_info["skipped"] = "no_room"
            else:
                try:
                    r2 = router.complete(r.model, msgs, comp, OPERATION, temperature=0, response_format=JSON_MODE,
                                         use_cache=False, allow_fallback=False, use_model_params=True)
                except Exception as e:  # noqa: BLE001  (limit, transport, too large: keep the first answer)
                    cov_info["skipped"] = f"error:{type(e).__name__}"
                else:
                    pt, ct, lat = pt + r2.prompt_tokens, ct + r2.completion_tokens, lat + r2.latency_s
                    cov_info["repair_calls"] = 1
                    p2 = parse_answer(r2.text)
                    f2, t2 = _digest(r2, p2)
                    if not f2 and truncation.signals(t2, r2.finish_reason):
                        f2 = True
                    c2 = [] if f2 else check_citations(p2.citations, used)
                    if f2 or p2.refusal:
                        cov_info["rejected"] = "unparsable" if f2 else "refusal"
                    else:
                        ok1 = sum(1 for c in cits if c.verified)
                        ok2 = sum(1 for c in c2 if c.verified)
                        bad1, bad2 = sum(1 for c in cits if c.verified is False), sum(1 for c in c2 if c.verified is False)
                        rep2 = cov.check(inventory, steps, t2, [c.quote for c in c2 if c.verified is not False],
                                         _raw_translations(r2.text), embed=embed)
                        miss2 = {(i.kind, i.text) for i in rep2.missing}
                        miss1 = {(i.kind, i.text) for i in rep.missing}
                        lost = [i for i in rep.items if (i.kind, i.text) not in miss1 and (i.kind, i.text) in miss2]
                        if len(t2) < 0.9 * len(text) or not cov.nums(text) <= cov.nums(t2):
                            cov_info["rejected"] = "content_removed"
                        elif ok2 < ok1 or bad2 > bad1:
                            cov_info["rejected"] = "citations_lost"
                        elif lost:
                            cov_info["rejected"] = "items_lost"
                        elif len(rep2.missing) >= len(rep.missing):
                            cov_info["rejected"] = "no_gain"
                        else:
                            r, parsed, failed, text, cits = r2, p2, f2, t2, c2
                            cov_info.update(repaired=True, missing_after=len(rep2.missing))
                            pending = list(rep2.missing)
    if cov_info is not None:
        cov_info["action"] = "repaired" if cov_info.get("repaired") else "none"
    if critic is None:
        from ..config import get_settings
        critic = bool(get_settings().ANSWER_CRITIC)
    critic_info = None
    if critic and not failed and not parsed.refusal:
        # answer critic (qa/critic.py, flag ANSWER_CRITIC): one call on the `content` model with the same excerpts; a usable
        # revision replaces the draft here, the normal post-processing below runs on it; any problem keeps the draft.
        from . import critic as critic_mod
        cres = critic_mod.review(router, question, text, used, hrag)
        pt, ct, lat = pt + cres.prompt_tokens, ct + cres.completion_tokens, lat + cres.latency_s
        critic_info = {**cres.to_dict(), "draft": text}      # the draft is kept in the diagnostics (not shown) to compare with the revision
        if cres.status == "revised" and cres.revised:
            text = cres.revised
    text = strip_internal_refs(text)
    lang_state = langcheck.check(text, lang, _term_originals(r.text))
    if lang_state in ("wrong", "unsure"):
        # wrong answer language = failed quality gate: ONE retry on the same model with an explicit reminder, then
        # another model of the chain (the primary is excluded); the best-checking reply wins, else the first stays.
        reminder = {"role": "user", "content": f"Write the answer in {lang_name(lang)}. Your previous reply was not in "
                    f"{lang_name(lang)}. Reply again with ONLY the same JSON object, with \"answer\" (and every "
                    f"\"quote_translation\") written in {lang_name(lang)}."}
        unsure = lang_state == "unsure"        # weak signals only: ONE cheap retry, no fallback model, the first reply may stay
        lang_state = "unsure" if unsure else "failed"
        for stage, name in ((0, "retried"), (1, "fallback")):
            if unsure and stage:
                break
            try:
                if stage == 1:
                    excluded.append(r.model)
                r3 = call([reminder], False)
            except Exception:  # noqa: BLE001  (limit / transport / no other model: keep what we have)
                continue
            pt, ct, lat = pt + r3.prompt_tokens, ct + r3.completion_tokens, lat + r3.latency_s
            p3 = parse_answer(r3.text)
            f3, t3 = _digest(r3, p3)
            if f3 or langcheck.check(t3, lang, _term_originals(r3.text)) not in ("ok", "skip"):
                continue
            r, parsed, failed, text, cits = r3, p3, f3, t3, check_citations(p3.citations, used)
            lang_state = name
            break
    orig_info = None
    if not failed and not parsed.refusal:
        sources = [_get(c, "text") or "" for c in used] + [c.quote for c in cits]
        rep, again = origterms.process(text, sources, known_terms)
        if rep.unsupported:
            orig_info = rep.to_dict("stripped")
            if again:                    # a big part of the answer was invented originals: ONE regeneration
                hint = {"role": "user", "content": "Your previous reply put terms in parentheses that do not occur in the "
                        "excerpts. Reply again with ONLY the same JSON object, using the terms exactly as the excerpts "
                        "write them and NO terms or originals in parentheses that are not in the excerpts; \"terms\": []."}
                try:
                    r5 = call([hint], False)
                except Exception:  # noqa: BLE001
                    r5 = None
                if r5 is not None:
                    pt, ct, lat = pt + r5.prompt_tokens, ct + r5.completion_tokens, lat + r5.latency_s
                    p5 = parse_answer(r5.text)
                    f5, t5 = _digest(r5, p5)
                    c5 = [] if f5 else check_citations(p5.citations, used)
                    rep5, _ = origterms.process(t5, [_get(c, "text") or "" for c in used] + [c.quote for c in c5], known_terms)
                    if (not f5 and not p5.refusal and not truncation.signals(t5, r5.finish_reason)
                            and langcheck.check(t5, lang, _term_originals(r5.text)) in ("ok", "skip")
                            and len(rep5.unsupported) < len(rep.unsupported)
                            and sum(1 for x in c5 if x.verified) >= sum(1 for x in cits if x.verified)):
                        first = rep.unsupported
                        r, parsed, cits, rep = r5, p5, c5, rep5
                        orig_info = {**rep.to_dict("retried"), "first_unsupported": first}
            text = rep.text
    foreign_info = None
    if not failed and not parsed.refusal:
        fsrc = [_get(c, "text") or "" for c in used] + [c.quote for c in cits]
        frep = foreign.check(text, fsrc, known_terms, trusted=[question, game_title or ""])
        if frep.leaks:
            # Latin-script fragments in running text of a non-Latin answer that are not names from the excerpts: ONE targeted
            # retry on the same model that lists them; the retry replaces the answer only if it is cleaner and loses nothing.
            foreign_info = frep.to_dict("none")
            msgs = list(state["msgs"]) + [{"role": "assistant", "content": r.text},
                                          {"role": "user", "content": foreign.retry_instruction(frep.leaks, lang_name(lang))}]
            mcap = budget.model_cap(router, r.model)
            comp = min(budget.answer_completion(mcap), mcap - estimate_tokens(msgs) - REQUEST_SAFETY)
            if comp >= max(REPAIR_MIN_COMPLETION, int(r.completion_tokens * 1.3)):
                try:
                    r6 = router.complete(r.model, msgs, comp, OPERATION, temperature=0, response_format=JSON_MODE,
                                         use_cache=False, allow_fallback=False, use_model_params=True)
                except Exception:  # noqa: BLE001  (limit, transport, too large: keep the first answer)
                    r6 = None
                if r6 is not None:
                    pt, ct, lat = pt + r6.prompt_tokens, ct + r6.completion_tokens, lat + r6.latency_s
                    p6 = parse_answer(r6.text)
                    f6, t6 = _digest(r6, p6)
                    t6 = strip_internal_refs(t6)
                    c6 = [] if f6 else check_citations(p6.citations, used)
                    ok = not f6 and not p6.refusal and not truncation.signals(t6, r6.finish_reason)
                    if ok:
                        f6rep = foreign.check(t6, fsrc + [c.quote for c in c6], known_terms, trusted=[question, game_title or ""])
                        ok = (len(f6rep.leaks) < len(frep.leaks)
                              and langcheck.check(t6, lang, _term_originals(r6.text)) in ("ok", "skip")
                              and cov.nums(text) <= cov.nums(t6) and len(t6) >= 0.7 * len(text)
                              and sum(1 for x in c6 if x.verified) >= sum(1 for x in cits if x.verified)
                              and sum(1 for x in c6 if x.verified is False) <= sum(1 for x in cits if x.verified is False))
                    if ok:
                        rep6, _ = origterms.process(t6, fsrc + [c.quote for c in c6], known_terms)
                        r, parsed, cits, text = r6, p6, c6, rep6.text
                        if lang_state == "unsure":      # the weak language signal was these very fragments
                            lang_state = "retried"
                        foreign_info = {"leaks": f6rep.leaks, "first_leaks": frep.leaks, "action": "retried"}
                    else:
                        foreign_info["action"] = "rejected"
    if not failed and not parsed.refusal:
        text = dedup_answer(strip_internal_refs(text), embed, cov_info)
    extra: list[CitationResult] = []
    if pending and cov_info is not None and not failed and not parsed.refusal:
        before = text
        text, extra = _append_missing(pending, text, used, same, embed, cov_info, lang)
        if extra:
            text, extra = _finish_appended(router, before, text, extra, cov_info, embed, no_translate_docs, known_terms, lang)
    if cits:
        attach_translations(cits, r.text, no_translate_docs, known_terms)
    if extra:
        cits = cits + extra
    if cits:
        cits = ordering.sort_citations(cits, used, doc_rank)     # document order, not the order the model wrote them
    version = {"term": TERM_PROMPT_VERSION, "terms": TERMS_PROMPT_VERSION,
               "dispute": DISPUTE_PROMPT_VERSION}.get(mode, PROMPT_VERSION)
    if has_inv:
        version += COVERAGE_NARROW_VERSION if narrow else COVERAGE_VERSION
    if not same and term_notes_on():
        version += "+" + TERM_NOTES_VERSION
    if critic:
        version += "+" + CRITIC_VERSION
    if reasoning:
        version += f"+think-{reasoning}"
    plan_text = None
    if hrag is not None:
        version += f"+hrag-{hrag.name}.{HRAG_RULES_REV}"
        if hrag.plan:
            try:
                pv = loads_lenient(r.text).get("plan")
                plan_text = pv if isinstance(pv, str) else None
            except Exception:  # noqa: BLE001
                plan_text = None
    return AnswerResult(
        answer=text, refusal=parsed.refusal, lang=lang,
        citations=cits,
        model=r.model, provider=r.provider, fallback_used=r.fallback_from is not None, latency_s=lat,
        prompt_tokens=pt, completion_tokens=ct, parse_failed=failed, retried=retried,
        used_chunk_ids=[_get(c, "id") for c in used], terms=[] if failed else extract_terms(r.text, used),
        prompt_version=version, coverage=cov_info, inventory=inventory, lang_check=lang_state, origterms=orig_info, foreign=foreign_info,
        truncation=trunc_state, truncation_signals=trunc_sig, plan=plan_text, critic=critic_info,
        dispute=parse_dispute(r.text) if mode == "dispute" and not failed else None)


def parse_dispute(raw: str | None) -> dict | None:
    """The `dispute` field of a dispute-mode reply, validated: positions with non-empty who/claim and a known verdict
    (case-insensitive); anything else is dropped. None when the field is missing or holds no valid position."""
    try:
        d = loads_lenient(raw or "").get("dispute")
    except Exception:  # noqa: BLE001
        return None
    ps = d.get("positions") if isinstance(d, dict) else d if isinstance(d, list) else None
    out = []
    for p in ps or []:
        if not isinstance(p, dict):
            continue
        who, claim = str(p.get("who") or "").strip(), str(p.get("claim") or "").strip()
        v = str(p.get("verdict") or "").strip().lower()
        if who and claim and v in DISPUTE_VERDICTS:
            out.append({"who": who[:60], "claim": claim[:200], "verdict": v})
    return {"positions": out[:4]} if out else None
