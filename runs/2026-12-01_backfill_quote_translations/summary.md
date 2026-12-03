# Backfill of quote translations (2026-12-01)

Script: `scripts/system_backfill_quote_translations.py`; full log (git-ignored): `log.jsonl` here.

| run | messages | citations | translated | rejected | failed | cleared | calls | prompt tok | completion tok |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 97 | 190 | 183 | 7 | 0 | – | 33 | 10 293 | 6 255 |
| 2 (fix) | 42 | 82 | 81 | 1 | 0 | 14 | 12 | 4 617 | 2 918 |

Run 1 copied the English quote as the "translation" for answers stored with `lang='unknown'` (71) and translated 14
citations whose document was in the answer language. Run 2 (answer language via `terms.guess_lang`, copies treated as
missing, same-language citations cleared) repaired them. Dry run afterwards: 0 left.
