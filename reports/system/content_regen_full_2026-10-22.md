# Content regeneration, full run (2026-10-22)

Command: python scripts/system_regen_content.py --games all --kinds overview,checklist,quiz --lang uk --incomplete-only --wait
Backend on :8000 runs the current code; routing via limits_system.yaml (content role gemini-3.1-flash-lite with fallbacks).
Log: runs/dev/regen_full_2026-10-22.log. Per-row facts read from the DB: runs/dev/rows_after_2026-10-22.json (not committed).

## Dry run

- 12 ready games x 3 kinds = 36 keys. Queued 25 jobs: 20 keys with no row for the current prompt version, 3 quiz keys with no current row, 1 incomplete quiz (carcassonne) and 1 stale quiz (ark-nova, v5).
- Skipped as already current and complete: catan/quiz, dominion/quiz, pandemic/quiz, wingspan/checklist, wingspan/quiz, game-of-thrones-hbo/quiz, rules-uno/quiz, scythe/quiz, ark-nova/overview, game/quiz.

## Job outcome

- 25 jobs queued; all 25 finished in state done; 0 failed at job level in this run.
- The three failed quiz jobs in the DB (ark-nova, terraforming-mars, the-witcher-old-world; invalid JSON twice) are from the 2026-10-21 run, not this one.
- Gate outcomes inside the done jobs: 20 new current-version rows stored; 4 jobs kept the previous complete row; 1 job (carcassonne quiz) failed the gate and the old incomplete row stayed.
- Models on rows written today: gemini-3.5-flash-lite (most) and gemini-3.1-flash-lite. 503 and fallback counts are not in the stored data and were not counted from the backend log.

## Rows still stale or weak

| row | state | reason |
|---|---|---|
| carcassonne:quiz | INCOMPLETE, 2 items, app-quiz-v6, attempts 2 | regeneration failed the quiz gate; no previous complete row, so the incomplete row stays |
| ark-nova:quiz | kept_previous, app-quiz-v5 (stale) | new generation failed the gate; complete v5 row served under the current key |
| dominion:checklist | kept_previous, app-checklist-v8 (stale) | new generation failed the gate; complete v8 row kept |
| rules-uno-colors-rule-mattel:checklist | kept_previous, app-checklist-v8 (stale) | same |
| terraforming-mars:checklist | kept_previous, app-checklist-v8 (stale) | same |

Keep-previous behaviour checked in the DB: the four kept rows are complete, have quality.kept_previous = true, and keep the prompt_version of the row they copy.

## Support check (no LLM, bge-m3, threshold 0.6)

- Before (reports/system/card_support_check_before_full.md): 200 judged sentences, 11 below threshold = 5.5%; 12 unchecked.
- After (reports/system/card_support_check_after_full.md): 215 judged sentences, 0 below threshold = 0.0%; 6 unchecked.
- Stored support summary of the rows written today: 8 unsupported sentences before repair, 8 repaired by retrieval, 0 by rewrite, 0 dropped.
- Margin is small: after the run, share below rises to 4.2% at threshold 0.65 and 12.6% at 0.70.

## Quality flags

- Overview and checklist rows: text_problems (language, truncation, homoglyphs) empty on all 24 rows; no mixed Latin/Cyrillic tokens; quality.problems empty on all rows; no truncated item found.
- Quiz rows: no mixed-script tokens in a raw-text check. The quiz language/truncation helper could not run on stored quiz JSON (AttributeError: dict has no attribute questions), so quiz language and truncation were not verified by the gate helper.

## Per-row facts (after)

Items: overview = sections, checklist = items, quiz = questions. "new" = row created 2026-10-22 by this run.

| row | prompt | model | items | complete | kept_prev | row |
|---|---|---|--:|---|---|---|
| ark-nova:overview | app-overview-v8 | 3.5-flash-lite | 6 | yes | no | 10-21 |
| ark-nova:checklist | app-checklist-v9 | 3.5-flash-lite | 10 | yes | no | new |
| ark-nova:quiz | app-quiz-v5 | 3.5-flash-lite | 8 | yes | yes | kept (stale) |
| carcassonne:overview | app-overview-v8 | 3.5-flash-lite | 5 | yes | no | new |
| carcassonne:checklist | app-checklist-v9 | 3.5-flash-lite | 7 | yes | no | new |
| carcassonne:quiz | app-quiz-v6 | 3.5-flash-lite | 2 | NO | no | 10-21 (failed gate) |
| catan:overview | app-overview-v8 | 3.5-flash-lite | 6 | yes | no | 10-21 |
| catan:checklist | app-checklist-v9 | 3.5-flash-lite | 10 | yes | no | new |
| catan:quiz | app-quiz-v6 | 3.5-flash-lite | 8 | yes | no | 10-21 |
| dominion:overview | app-overview-v8 | 3.5-flash-lite | 7 | yes | no | new |
| dominion:checklist | app-checklist-v8 | 3.5-flash-lite | 6 | yes | yes | kept (stale) |
| dominion:quiz | app-quiz-v6 | 3.5-flash-lite | 9 | yes | no | 10-21 |
| game (Munchkin):overview | app-overview-v8 | 3.1-flash-lite | 5 | yes | no | new |
| game (Munchkin):checklist | app-checklist-v9 | 3.5-flash-lite | 8 | yes | no | new |
| game (Munchkin):quiz | app-quiz-v6 | 3.5-flash-lite | 8 | yes | no | 10-21 |
| game-of-thrones-hbo:overview | app-overview-v8 | 3.1-flash-lite | 6 | yes | no | new |
| game-of-thrones-hbo:checklist | app-checklist-v9 | 3.5-flash-lite | 12 | yes | no | new |
| game-of-thrones-hbo:quiz | app-quiz-v6 | 3.5-flash-lite | 8 | yes | no | 10-21 |
| pandemic:overview | app-overview-v8 | 3.5-flash-lite | 6 | yes | no | new |
| pandemic:checklist | app-checklist-v9 | 3.1-flash-lite | 10 | yes | no | new |
| pandemic:quiz | app-quiz-v6 | 3.5-flash-lite | 8 | yes | no | 10-21 |
| rules-uno-colors-rule-mattel:overview | app-overview-v8 | 3.1-flash-lite | 5 | yes | no | new |
| rules-uno-colors-rule-mattel:checklist | app-checklist-v8 | 3.1-flash-lite | 9 | yes | yes | kept (stale) |
| rules-uno-colors-rule-mattel:quiz | app-quiz-v6 | 3.1-flash-lite | 9 | yes | no | 10-20 |
| scythe:overview | app-overview-v8 | 3.5-flash-lite | 6 | yes | no | new |
| scythe:checklist | app-checklist-v9 | 3.5-flash-lite | 12 | yes | no | new |
| scythe:quiz | app-quiz-v6 | 3.5-flash-lite | 8 | yes | no | 10-21 |
| terraforming-mars:overview | app-overview-v8 | 3.1-flash-lite | 5 | yes | no | new |
| terraforming-mars:checklist | app-checklist-v8 | 3.5-flash-lite | 11 | yes | yes | kept (stale) |
| terraforming-mars:quiz | app-quiz-v6 | 3.5-flash-lite | 8 | yes | no | new |
| the-witcher-old-world:overview | app-overview-v8 | 3.5-flash-lite | 7 | yes | no | new |
| the-witcher-old-world:checklist | app-checklist-v9 | 3.5-flash-lite | 13 | yes | no | new |
| the-witcher-old-world:quiz | app-quiz-v6 | 3.5-flash-lite | 8 | yes | no | new |
| wingspan:overview | app-overview-v8 | 3.5-flash-lite | 6 | yes | no | new |
| wingspan:checklist | app-checklist-v9 | 3.5-flash-lite | 10 | yes | no | 10-21 |
| wingspan:quiz | app-quiz-v6 | 3.5-flash-lite | 8 | yes | no | 10-21 |

Counts: 20 new current-version rows, 4 kept-previous rows, 1 incomplete row, 0 failed jobs. Stored quality.problems is empty on every row.

## Ark Nova: section like "Вольєри та споруди"

The Ark Nova overview (id 287, app-overview-v8) has no section with that heading. The closest is "Дія будівництва" (Build action): "Дія будівництва (Build) дозволяє зводити стандартні вольєри для тварин усіх категорій, спеціальні вольєри, кіоски та павільйони на вільних ділянках вашої карти зоопарку."

## Munchkin (game id 13, slug game), full text

Overview (id 313, app-overview-v8, gemini-3.1-flash-lite):
- Мета гри: МАНЧКІН (Munchkin) дозволяє вам поринути у захопливі пригоди в підземеллях, не відволікаючись на складні рольові правила. Ваша мета — перемагати потвор (monsters), збирати скарби (treasures) та ошукувати друзів.
- Як перемогти: Перемагає той, хто першим досягне 10-го рівня (level). Зазвичай для цього необхідно вбити потвору, хоча іноді існують виключні карти, що дозволяють виграти іншим чином.
- Структура ходу: Гравці ходять по черзі, і кожен хід має декілька фаз. Коли перший гравець закінчує хід, наступним ходить гравець зліва від нього.
- Що в коробці: Комплект гри містить 168 карт, розділених на колоди дверей (door cards) та скарбів, а також один шестигранний кубик (six-sided die).
- Створення персонажа: Кожен гравець починає гру людиною 1-го рівня без класу (class).

Checklist (id 312, app-checklist-v9, gemini-3.5-flash-lite):
1. Кожному гравцеві знадобляться десять фішок (монет, жетонів чи ще яких однакових предметів) для підрахунку рівнів.
2. Розділи карти на дві колоди – дверей та скарбів.
3. Перемішай кожну з колод окремо.
4. Роздай гравцям по чотири карти з кожної колоди.
5. Кожен починає гру людиною першого рівня без класу.
6. Подивись на вісім карт, отриманих при роздачі, та за бажанням зіграй расу, клас чи манатки, виклавши їх перед собою.
7. Визначте, хто ходитиме першим: киньте кубик.
8. Перевірте в правилах: грати можуть від трьох до шести осіб.

## Files

- Before: reports/system/card_support_check_before_full.md (+ card_support_check_before_full.json)
- After: reports/system/card_support_check_after_full.md (+ card_support_check_after_full.json)
- This report: reports/system/content_regen_full_2026-10-22.md
- Log: runs/dev/regen_full_2026-10-22.log
