# Foreign words (Latin-script leaks) in Ukrainian answers and cards

Date 2026-10-22. Code: `app/backend/rulesapp/qa/foreign.py`. Analysis: `scripts/system_foreign_words.py` (no LLM, DB read-only). Validation: `scripts/system_foreign_validate.py`, outputs in `runs/2026-10-22_foreign_validation/` and `runs/2026-10-22_demo_foreign_val/`.

## 1. What the data show

The heuristic (d) of `scripts/system_v12_anomalies.py` ("Latin word between two Cyrillic tokens") flagged 2 answers in v12b and 5 in v14b. All of them are legitimate names, not leaks: Carcassonne, Wingspan (x3), Dominion and Militia are game or card names written by the user in the question (or present in the excerpts). The heuristic cannot tell a name from a stray word, so the count was misleading.

Classification with the rule of section 2 (answers: corpus = chunks in `context_chunk_ids` + citation quotes, question and game title count as given by the user; cards: corpus = all chunks of the game's documents):

| source | texts | flagged by old heuristic (d) | real leaks (new rule) | homoglyph words (other check) | legitimate runs |
|---|---|---|---|---|---|
| answers v12b | 36 | 2 | 0 | 1 (`кубиk`, qd_pandemic_03) | 6 |
| answers v14b | 36 | 5 | 0 | 0 | 8 |
| stored cards, lang uk | 228 | n/a | 4 cards, 11 runs | 7 cards (`гекc`, `Меti` ...) | 132 |

Per game (leaks only): Ark Nova 2 cards (5 runs), Catan 1 card (3), The Witcher: Old World 1 card (3); answers: none.

All 24 earlier demo result files (2026-10-19 .. 2026-10-22, about 290 answers) contain 2 more genuine leak answers: `qd_arknova_01` in `2026-10-20_demo_final_v12` (`перетинають одне the інше`) and `qx_catan_start` in `2026-10-20_demo_langfix_b` (6 English sentences copied from the rules, 14 fragments). v10, v12_full, v12b, v14_full and v14b have none. So in answers the problem is rare (2 of about 290); the larger share is in cards (4 of 228 Ukrainian cards).

Leaks found:

| source | id | game | leaked fragment | context |
|---|---|---|---|---|
| answer, v12 | qd_arknova_01 | Ark Nova | `the` | ...або перетинають одне the інше. |
| answer, langfix_b | qx_catan_start | Catan | `Third, place the circular number tokens ...`, `Finally`, `Take the appropriate resource cards ...` (14 fragments) | copied English sentences between Ukrainian ones |
| card checklist#91 | | Ark Nova | `Build`, `Cards`, `Animals`, `Map` | ...набір карт дій (Action cards) - Build, Cards, Animals, Association, Sponsors... |
| card checklist#221 | | Ark Nova | `Zoo` | Перетасуйте карти Zoo і створіть колоду... |
| card checklist#187 | | The Witcher: Old World | `Check in the rules`, `the layout depends on If playing a`, `If playing a` | - Check in the rules: the layout depends on If playing a 2/3-Player game |
| card checklist#207 | | Catan | `Check in the rules`, `the layout depends on if you are playing a`, `player game` | - Check in the rules: the layout depends on if you are playing a 3-player game. |

Cards #91 and #221 are borderline: the words are written so in the rules, but they are ordinary English words (see 2.1).

Legitimate runs in answers: Ark Nova (2), Carcassonne (2), Dominion (4), Intrigue (2), Militia (1), Wingspan (3), all given by the user in the question. Legitimate runs in cards (132): game names from the title (Ark Nova, Catan, Carcassonne, Scythe, Terraforming Mars ...), capital labels and numerals (A, X, M, F, II, III, TR, VP, UNO) and names found capitalised in the excerpts (Wild Draw Four, Large Bird Aviary, Reptile House, Corporate Era, Limited, Renown, Sponsors, DRAWpile ...). The full list is the output of `python scripts/system_foreign_words.py`.

## 2. The rule

`foreign.check(text, sources, memory, trusted)` judges a text only if its own script (letters outside `(...)`, `[...]`, quotes, backticks, with bold markers removed) is not Latin. Latin runs (words separated by blanks) that touch a Cyrillic letter are skipped (mixed-script words belong to `langcheck.mixed_script_words`). Parentheses stay with `origterms.py`. A run is legitimate if:

1. every token is a capital-letter token of up to 6 letters: abbreviation, label, numeral (VP, X, II, UNO); or
2. its normalised form occurs in the user's question or the game title (`trusted`); or
3. it occurs in the excerpts / quotes / known-term memory AND is written like a name there: a multi-word run needs an occurrence in which every word starts with a capital (lower-case joiners of up to 3 letters between capitalised words are allowed, `Game of Thrones`); a single word must be capitalised in at least half of its occurrences in the middle of a sentence (not after `.!?`).

Everything else is a leak: stray function words (`the`, `The`), phrases and whole sentences (also when copied verbatim from the excerpts), names that are not in the excerpts. No word lists.

### 2.1 Data basis of the single-word threshold

Share of capitalised mid-sentence occurrences in the game's rules text (computed over the card runs, section 1):

| class | words (share) |
|---|---|
| legitimate | Limited 0.89, DISCARD / DRAWpile / DrawTwo / Wild 1.00, Action 0.88, Discard 0.51, Break 0.59, Association 0.57, Sponsors 0.75, X-token 1.00, Renown 0.80 |
| borderline leak | Build 0.38, Animals 0.25, Zoo 0.18, Cards 0.12, Map 0.12 (all Ark Nova) |

The limit 0.5 lies in the empty gap between 0.38 and 0.51. It comes from these 15 words, it is not tuned on answers; `Discard` (0.51) is close to the limit.

### 2.2 Limits

* There are few real leaks (answers 2 in about 290, cards 4), so the rule is shown on these cases and on unit tests, not on a large sample. In v12b and v14b nothing was left to catch, so no recall number exists for them.
* Capitalised names that are also common English words (Build, Animals, Map) count as leaks. The retry asks to translate or remove them; `Будівництво (Build)` is the intended form (first mention translated, original in parentheses).
* A word that occurs in the excerpts only at the start of a sentence is never a name, even if it is one.
* `trusted` is the (standalone) question and the game title. Names the user did not write, which the excerpts print in lower case, are leaks.
* Answers dominated by Latin letters (an answer wholly in English or half copied) are not judged here; `langcheck` handles them.
* Quote translations and parentheses are not inspected.
* Stored cards are not re-checked (`quality.assess` without corpus), so no regeneration loop starts; only newly generated cards pass the check.

## 3. Action

Answers (`qa/generation.py`, after the origterms step): on a leak, ONE retry on the same model (no fallback) that sends the first reply and the instruction to translate the listed fragments or remove them, keeping every fact, number and citation. The retry replaces the answer only if it parses, is not truncated or a refusal, has fewer leaks, passes `langcheck`, keeps every number of the first answer, is at least 70% as long, and keeps the verified citations. The result is stored in `answer_json["foreign"] = {leaks, action: none|retried|rejected, first_leaks}` and in `AnswerResult.foreign`; `scripts/system_demo_run.py` writes it to results.jsonl. If an "unsure" language verdict was caused by these fragments and the retry fixes them, `lang_check` becomes `retried`.

Cards (`content/quality.py`): `text_problems` returns `problems["foreign"]` (up to 10 fragments) for the visible text (texts, headings, quiz explanations) against the chunks of the card's scope. The gate treats it like a language problem: one retry on the other model, the better result by (complete, sections) is kept. `content/service.run_generation` passes the corpus loader and the game title. Keep-previous-complete-row protection is unchanged.

## 4. Validation (real model gemini-3.5-flash-lite, no cache, about 7 calls)

The v14b run has no real leak, so by the new rule there was nothing to rerun. To exercise the retry on real model output I used two stored leaky answers (first reply injected from the stored text, the retry is a real call) and two flagged-but-legitimate v14b questions:

| case | real calls | result |
|---|---|---|
| `qd_arknova_01` (v12 stored answer) | 1 | `foreign` = retried, leaks [`the`] -> []; 4 citations before and after, 4 verified |
| `qx_catan_start` (langfix_b stored answer) | 1 | the language check fired first (mostly copied English); its retry gave a clean Ukrainian answer, no foreign leaks, 6 citations verified |
| v14b `qd_wingspan_02`, `qd_dominion_04` rerun in full (`runs/2026-10-22_demo_foreign_val`) | 4 (with the coverage step) | `foreign` = null for both: no false positive, no extra retry; lang_check ok |
| fresh Catan checklist (`runs/2026-10-22_foreign_validation/card.json`) | 1 | 9 items, `text_problems` empty |

Before / after of the leaking sentence (qd_arknova_01):
* before: `... опиняються в одній зоні підрахунку (scoring area) або перетинають одне the інше.`
* after: `... опиняються в одній зоні підрахунку (scoring area) або перетинають одне одного.`

`qx_catan_start` (language retry): the six copied English sentences (`Third, place the circular number tokens on top of ...`) are replaced by Ukrainian text with first-mention originals in parentheses (`круглі жетони з номерами (number tokens)`). The retried answer is a rewrite, shorter and organised differently from the first reply, not a sentence-level fix.

## 5. Tests

`app/backend/tests/test_foreign.py`, 15 tests: stray `the` / `The`, names present in the excerpts, name from the question or title, abbreviations and labels, English sentence (also verbatim from the excerpts), capitalised name not in the excerpts, masked places and scripts (bold, brackets, quotes, code, parentheses, Latin answer, mixed-script word), join words, retry accepted, rejected (not cleaner, lost citation, lost number, unparsable), clean and English answers untouched, card problems with and without corpus, card gate retry on the other model, recorded problem when the retry is no better. Two existing tests were adapted: `test_langcheck::test_unsure_answer_gets_one_cheap_retry_without_fallback` (leaked words now get one targeted retry) and the `checks_on` fixture in `test_content_support.py` (Ukrainian headings; English headings in a Ukrainian card are now a leak).
