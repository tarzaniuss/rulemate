# Quote translation smoke (real Gemini, gemini-3.5-flash-lite)

Date 2026-10-18. Direct call of `qa.service.ask` (answer prompt app-answer-v4), 5 questions, each request about 3.5k prompt + 0.15-0.35k completion tokens (< 6000).
Assessment of the translations is by the executor (not a human reviewer). Numbers in the table are from the run printout.

| # | Game / question language | Result of the code check | Executor assessment of the translation |
|---|---|---|---|
| 1 | Catan, uk: "Скільки карт скидати при сімці (9 карт)?" | passed (true), 1 citation | Faithful: 7, 8, 9, 4 kept; "round down" and "supply stacks" correct. Good. |
| 2 | Carcassonne, uk: "Скільки очок дає завершене місто?" | passed (true) | Faithful, numbers 2 and 2 kept. The tile is rendered as "тайл" (common community word, not an official term); line break lost. Good. |
| 3 | Ark Nova, uk: "Скільки карт у руці наприкінці ходу?" | REJECTED (false), translation null | Rejected wrongly (false negative). The translation was correct (numbers 3, 5, 18 matched), but the game term "Break" was translated as "Перерва", and the name check wants a capitalised word of the original to appear in the translation or in the term memory. |
| 4 | Catan, uk: "Що таке найдовша дорога?" | first run: rejected (false); second run: passed (true), 2 citations | Both translations faithful. The first run failed on the card name "Longest Road" translated as "Найдовша дорога"; after the first answer stored the term in the memory, the same check passed. The OCR noise "Y" in the original was dropped in the translation (acceptable). |
| 5 | Catan, en: "How many victory points do I need to win?" | no translation (null / null) | As intended: answer language = document language. |

## Problems found
- False negatives of the name check: rule terms written with a capital letter in the middle of a sentence (Break, Longest Road) are correctly translated but rejected until the term is in the memory. Result: the user sees only the original (safe side), `translation_checked=false`. Option: relax to proper names only inside quotes marks, or accept after the term shows up in `terms` of the same answer (not done; spec says memory only).
- Not a translation issue, but visible in test 5: the English question got "10 переможні очки (victory points)" in the answer text, because the game's term memory (`known_terms`) is not keyed by language and was filled by earlier Ukrainian answers. Needs a separate fix (memory per answer language or pass the memory only if the answer language differs from the document language).
- The test run added about 7 conversations/messages to the real DB of games 1, 4, 12 (service.ask commits) and their terms to the term memory.
- No wrong translation (changed meaning) was found in the 6 translations that were accepted. Sample is small.
