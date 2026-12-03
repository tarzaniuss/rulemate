# Quality regeneration of overview v8 / checklist v9 cards with the preferred model

Script scripts/system_card_quality_regen.py, progress file `runs/2026-10-22_card_quality_regen/progress.json`. Facts from the run only. Real HTTP calls so far: 10 (invocations: 1). 503 = HTTP 503 'high demand' counted by the wrapper.

| game | kind | model generated | model stored after | status | attempts (calls / 503) | gate (new card) | support (new card) | items before > after | replaced |
|---|---|---|---|---|---|---|---|---|---|
| game (Munchkin) | overview | gemini-3.6-flash | gemini-3.6-flash | replaced | 2 / 1 | complete=True, sections=7, retried=False | sentences 12; below threshold before 0 (0.0%); repaired 0 retrieval + 0 rewrite; dropped 0 | 5 > 7 | yes |
| game (Munchkin) | checklist | gemini-3.6-flash | gemini-3.6-flash | replaced | 1 / 0 | complete=True, sections=8, retried=False | sentences 8; below threshold before 0 (0.0%); repaired 0 retrieval + 0 rewrite; dropped 0 | 8 > 8 | yes |
| wingspan | overview | gemini-3.6-flash | gemini-3.5-flash-lite | kept | 2 / 1 | complete=True, sections=5, retried=False | sentences 8; below threshold before 0 (0.0%); repaired 0 retrieval + 0 rewrite; dropped 0 | 6 > 6 | no (kept previous) |

Not reached (quota / call cap): wingspan:checklist, catan:overview, catan:checklist, ark-nova:overview, ark-nova:checklist, dominion:overview, dominion:checklist, pandemic:overview, pandemic:checklist, carcassonne:overview, carcassonne:checklist, the-witcher-old-world:overview, the-witcher-old-world:checklist, game-of-thrones-hbo:overview, game-of-thrones-hbo:checklist, rules-uno-colors-rule-mattel:overview, rules-uno-colors-rule-mattel:checklist, scythe:overview, scythe:checklist, terraforming-mars:overview, terraforming-mars:checklist

## game (Munchkin) overview after the run (row 313, model gemini-3.6-flash, prompt app-overview-v8)

```
players: від трьох до шести осіб
1. [Мета гри] Гравці занурюються у пригоди в підземеллі, де вони борються з потворами та здобувають скарби.  (p.1; extra quotes: 0)
2. [Як виграти] Переможцем стає той гравець, який першим здобуде 10-й рівень. Отримати його зазвичай можна лише вбивши потвору.  (p.2; extra quotes: 0)
3. [Структура ходу] Учасники ходять послідовно по черзі, а кожен хід складається з кількох фаз. Після завершення ходу одного гравця хід робить його сусід ліворуч.  (p.2; extra quotes: 0)
4. [Виламування дверей] Під час першої фази ходу гравець відкриває верхню карту з колоди дверей. Якщо там виявиться потвора, з нею доведеться негайно битися.  (p.2; extra quotes: 0)
5. [Перемога в бою] Якщо бойова сила гравця перевищує силу потвори, гравець вбиває її. За це він отримує рівень і бере відповідну кількість скарбів.  (p.3; extra quotes: 0)
6. [Втеча від потвори] Коли здолати потвору не вдається, гравець мусить тікати й кидати шестигранний кубик. Вдало накивати п'ятами виходить, якщо на кубику випаде 5 або більше.  (p.4; extra quotes: 0)
7. [Склад комплекту] До ігрового комплекту входять 168 карт, один шестигранний кубик та правила.  (p.1; extra quotes: 0)
```

## game (Munchkin) checklist after the run (row 312, model gemini-3.6-flash, prompt app-checklist-v9)

```
1. Підготуйте по 10 фішок або жетонів для кожного гравця, щоб відраховувати рівні впродовж гри.  (p.2; extra quotes: 0)
2. Розділіть усі карти на дві окремі колоди: двері та скарби.  (p.2; extra quotes: 0)
3. Ретельно перемішайте кожну з двох утворених колод окремо.  (p.2; extra quotes: 0)
4. Роздайте кожному учаснику по чотири карти з колоди дверей та по чотири з колоди скарбів.  (p.2; extra quotes: 0)
5. Розпочніть гру як людина 1-го рівня без жодного класу.  (p.2; extra quotes: 0)
6. Визначте початкову стать вашого персонажа — вона має відповідати вашій власній статі.  (p.4; extra quotes: 0)
7. Перевірте свої вісім стартових карт і за бажанням викладіть перед собою по одній карті раси, класу та наявні манатки.  (p.2; extra quotes: 0)
8. Визначте першого гравця: киньте шестигранний кубик і посперечайтеся щодо отриманого результату.  (p.2; extra quotes: 0)
```

## wingspan checklist after the run (row 288, model gemini-3.5-flash-lite, prompt app-checklist-v9)

```
1. Перемішайте карти птахів (bird cards) в одну колоду, покладіть її біля лотка для птахів (bird tray) та викладіть у лоток 3 відкриті карти птахів.  (p.2; extra quotes: 0)
2. Покладіть усі жетони їжі (food tokens) та яєць (egg miniatures) у запас (supply), де до них матимуть доступ усі гравці.  (p.2; extra quotes: 0)
3. Киньте кубики їжі (food dice) у годівницю для птахів — вежу для кубиків (birdfeeder dice tower).  (p.2; extra quotes: 0)
4. Оберіть сторону для ігрового поля цілей (goal board) та розмістіть його на столі обличчям догори.  (p.2; extra quotes: 0)
5. Перемішайте плитки цілей (goal tiles) наосліп і викладіть по одній випадковою стороною на кожне з чотирьох порожніх місць на планшеті цілей, а зайві поверніть у коробку.  (p.2; extra quotes: 0)
6. Перемішайте бонусні карти (bonus cards) в колоду та покладіть її на стіл.  (p.2; extra quotes: 0)
7. Роздайте кожному гравцю планшет гравця (player mat), 8 жетонів дій (action cubes) одного кольору, 2 випадкові бонусні карти, 5 випадкових карт птахів та по 1 жетону кожного з 5 видів їжі.  (p.2; extra quotes: 0)
8. Залиште собі до 5 карт птахів, скинувши решту, і за кожну залишену карту птаха скиньте по 1 жетону їжі.  (p.2; extra quotes: 0)
9. Виберіть 1 бонусну карту, яку залишите, та скиньте іншу.  (p.2; extra quotes: 0)
10. Випадково оберіть першого гравця та передайте йому жетон першого гравця (first player token).  (p.2; extra quotes: 0)
```

## Notes (written by hand after the run)

- Run 2026-10-22, 10 real HTTP calls (ledger `runs/2026-10-22_card_quality_regen/ledger.jsonl`): 3 rows done, 1 row (wingspan:checklist) hit HTTP 429 after 4 consecutive 503 (15/30/60/120 s backoff). The 429 text: "Quota exceeded for metric generate_content_free_tier_requests, limit: 20, model: gemini-3.6-flash; retry in 11h9m". So the 20 requests/day limit is confirmed (503 and the 12 calls of the earlier compare run count against it). The run stopped cleanly; 21 rows were not reached.
- Gate finding (task 1): the Munchkin 3.6 overview (6 sections, no language/truncation/support problems) was rejected only by the "end of game" heading check in quality.assess: no heading+first 90 characters matched `_END`: "Як виграти" did not match "виграш", and "Переможцем стає..." did not match "перемог". The `_TURN` check passed ("Структура ходу"). Fix: `_END` now has stems `перемо[гж]`, `вигра`, `програ` (superset of the old regex). Check on all 90 stored overview rows: 3 flip False to True (rows 73, 123, 181, old prompt versions), none flips True to False; the 3.6 card is now (True, 6). Not a defect of the card.
- Resume: `python scripts/system_card_quality_regen.py --prefer-model gemini-3.6-flash --patient` (after ~11 h; done rows are skipped by progress.json; failed or fallback rows are retried).
