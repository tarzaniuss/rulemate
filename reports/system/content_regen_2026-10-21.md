# Content regeneration, 2026-10-21

Run: `scripts/system_regen_content.py --games all --kinds overview,checklist,quiz --lang uk --incomplete-only --wait`
(log `runs/2026-10-21_content_regen/log.txt`, row in `reports/RUNS.md`). Current prompt versions: overview `app-overview-v7`, checklist `app-checklist-v8`, quiz `app-quiz-v6`.

## Dry run (before the real run)
- Dry run over 11 ready games x 3 kinds with `--incomplete-only`: 5 rows already complete for the current version (catan overview, wingspan overview, rules-uno overview/checklist/quiz) were skipped; 28 rows were listed as "would queue" (no row for the current version, or incomplete).
- The real run found ark-nova overview and checklist already complete for the current version (ids 259 and 260, created between the dry run and the real run; not by this script), so 26 jobs were queued.
- Known incomplete rows before the run: Game of Thrones checklist (`app-checklist-v7`, 3 items, `complete=False`), Scythe overview (`app-overview-v6`, 5 sections, `complete=False`), Ark-Nova overview (`app-overview-v5`, 1 section), Rules UNO checklist (`app-checklist-v6`, 5 items), Pandemic overview (`app-overview-v5`, 6 sections, `complete=False`).

## Per-row result (from DB, `content.id` > 260 = rows written by this run)

| game | kind | before (version, items) | after (id, version, items) | gate | model / provider | notes |
|---|---|---|---|---|---|---|
| catan | checklist | none for v8 (v7, 10) | 261, v8, 8 | ok | gemini-3.5-flash-lite / gemini | |
| catan | quiz | v5, 7 | 262, v6, 8 | ok | gemini-3.5-flash-lite / gemini | |
| dominion | overview | v6, 5 sections (complete) | 263, v7, 2 sections | **FAIL** (retried=True, complete=False) | gemini-3.5-flash-lite / gemini | row saved as incomplete |
| dominion | checklist | v7, 6 | 265, v8, 6 | ok | gemini-3.5-flash-lite / gemini | |
| dominion | quiz | v5, 8 | 264, v6, 9 | ok | gemini-3.5-flash-lite / gemini | |
| pandemic | overview | v6, 5 | 268, v7, 5 | ok | gemini-3.5-flash-lite / gemini | |
| pandemic | checklist | v7, 15 | 266, v8, 8 | ok | gemini-3.5-flash-lite / gemini | |
| pandemic | quiz | v5, 8 (groq) | 267, v6, 8 | ok | gemini-3.5-flash-lite / gemini | |
| carcassonne | overview | v6, 5 | 269, v7, 5 | ok | gemini-3.1-flash-lite / gemini | |
| carcassonne | checklist | v7, 7 | 270, v8, 7 | ok | gemini-3.5-flash-lite / gemini | |
| carcassonne | quiz | v5, 8 (qwen3:8b ollama) | 274, v6, 2 questions | **FAIL** (retried=True, complete=False) | gemini-3.5-flash-lite / gemini | row saved as incomplete |
| wingspan | checklist | v7, 8 | 271, v8, 10 | ok | gemini-3.5-flash-lite / gemini | |
| wingspan | quiz | v5, 8 | 272, v6, 8 | ok | gemini-3.5-flash-lite / gemini | |
| the-witcher-old-world | overview | v6, 5 | 273, v7, 5 | ok | gemini-3.1-flash-lite / gemini | |
| the-witcher-old-world | checklist | v7, 11 | 275, v8, 8 | ok (retried=True) | gemini-3.5-flash-lite / gemini | |
| the-witcher-old-world | quiz | v5, 9 (qwen3:8b ollama) | none (job failed) | **FAIL**: invalid JSON twice | - | old v5 row kept |
| game-of-thrones-hbo | overview | v6, 5 | 276, v7, 4 | ok | gemini-3.1-flash-lite / gemini | 4 sections, at the minimum |
| game-of-thrones-hbo | checklist | v7, **3 (incomplete)** | 277, v8, 8 | ok | gemini-3.5-flash-lite / gemini | fixed |
| game-of-thrones-hbo | quiz | none | 278, v6, 8 | ok | gemini-3.5-flash-lite / gemini | |
| scythe | overview | v6, 5 (**incomplete**) | 279, v7, 6 | ok | gemini-3.5-flash-lite / gemini | fixed |
| scythe | checklist | v7, 11 | 280, v8, 11 | ok (retried=True) | gemini-3.5-flash-lite / gemini | |
| scythe | quiz | v5, 8 | 281, v6, 8 | ok | gemini-3.5-flash-lite / gemini | |
| terraforming-mars | overview | v6, 5 | 282, v7, 6 | ok | gemini-3.5-flash-lite / gemini | |
| terraforming-mars | checklist | v7, 8 | 283, v8, 11 | ok | gemini-3.5-flash-lite / gemini | |
| terraforming-mars | quiz | v5, 8 | none (job failed) | **FAIL**: invalid JSON twice | - | old v5 row kept |
| ark-nova | quiz | v5, 8 | none (job failed) | **FAIL**: invalid JSON twice | - | old v5 row kept |

Skipped (already complete for current version): catan overview (v7, 5), wingspan overview (v7, 5), rules-uno-colors-rule-mattel overview/checklist/quiz (v7/v8/v6), ark-nova overview (v7, 7) and checklist (v8, 12).

Job states for this run's 26 jobs: 23 done, 3 failed. Failed jobs error: `ContentGenerationError: model returned invalid JSON twice` (the-witcher quiz, terraforming-mars quiz, ark-nova quiz).

## Checks
- Language: every stored item in the 23 new rows contains Cyrillic text (Ukrainian). This is a character-class check, not a language detector.
- Items in the new rows: checklists 6 to 11 items (all >= 6 minimum); quizzes 8 to 9 questions (>= 5 minimum), except carcassonne quiz with 2 questions; overviews 4 to 6 sections, except dominion overview with 2 sections.
- Odd items seen in the snippets:
  - scythe overview heading `Меta гри` and terraforming-mars overview heading `Меeta гри` (Latin letters inside a Ukrainian word).
  - Several checklist/quiz items end without final punctuation. A heuristic flagged them, but I did not check them manually for truncation, so this is not confirmed truncation.
- Models: gemini-3.5-flash-lite (provider gemini) for 20 new rows, gemini-3.1-flash-lite (provider gemini) for 3 new rows (carcassonne overview, the-witcher overview, game-of-thrones overview). No groq/ollama rows were produced by this run.
- HTTP 503 and fallback counts: not present in the run log (only queue status lines). Not counted.
- Unrelated: a job `8411b6db` (ark-nova) failed with `TransportError ... ConnectError [WinError 10061]`. It is not one of the 26 jobs of this run.

## Open problems
1. dominion overview: 2 sections, `complete=False` after 2 attempts. Previous v6 row (5 sections) was complete. Still needs regeneration.
2. carcassonne quiz: 2 questions, `complete=False`. Previous v5 row (8 questions) was complete.
3. Three quiz rows (the-witcher-old-world, terraforming-mars, ark-nova) have no v6 row. Their older v5 rows remain.
4. Not related to the content data: `app/backend/rulesapp/content/overview.py` had a syntax error at line 63 (unterminated string) when imported during this check. The file is modified in the working tree and was not touched by this run. It needs a look before the backend restarts.
