# Final v14b full run (36 questions) vs v12b

Run: `runs/2026-10-22_demo_final_v14b/` (label final_v14b, model gemini-3.5-flash-lite, --no-cache, prompt app-answer-v14). Previous: `runs/2026-10-21_demo_final_v12b/` (prompt app-answer-v12 / v12+cov1). The interrupted attempt `runs/2026-10-22_demo_final_v14_full/` (12 rows, no config/summary) was left untouched. Result: 36 rows, 0 errors, all done in one pass, no quota stop.

Caveat on the anomaly script: `scripts/system_v12_anomalies.py` hard-codes its column names; in its output the column labelled "v12" is the NEW run (v14b) and the column labelled "v10" is the OLD run (v12b). Source numbers below are re-labelled accordingly. Its report was written to scratchpad, not to reports/.

## 1. Anomaly counts (script output, relabelled)

## Totals by anomaly type

| type | meaning | type | meaning | v14b flagged answers | v14b flag items | v12b flagged answers | v12b flag items |
|---|---|---|---|---|---|
| (a) | language: lang_check != ok or a non-Ukrainian sentence of >=5 words | 7 | 7 | 7 | 7 |
| (b) | fixed-template bold lead not asked by the question | 0 | 0 | 0 | 0 |
| (c) | truncation: no terminal punctuation, unfinished numbered item, cut word, unbalanced ( ) or ** | 0 | 0 | 0 | 0 |
| (d) | stray foreign word inside Ukrainian text | 5 | 5 | 2 | 2 |
| (e) | citation with verified = false (quote not found) | 0 | 0 | 0 | 0 |
| (f) | factual sentence (>=5 words) without a citation span | 15 | 26 | 11 | 20 |
| (g) | run error or empty answer | 0 | 0 | 0 | 0 |
| any | answers with at least one flag | 24 | 38 | 19 | 29 |

## Totals: refusals, citations, cost, model

- Refusals v12: 2 (qd_pandemic_01, qd_arknova_06); v10: 2.
- Citations v12: 107 total, verified 107, unverified 0; v10: 92 total, verified 92.
- Latency v12 (s): mean 10.4, median 6.1, max 51.9; v10 mean 4.2.
- Tokens v12: prompt 441082, completion 37143; v10: prompt 458162, completion 34206.
- Model actually used v12: {'gemini-3.5-flash-lite': 36}; fallback used: 0.
- cov1 (coverage step ran) v12: 7 answers, repaired 6; v10: 7, repaired 8.
- lang_check values v12: {'ok': 36}.
- Mean answer length (chars): v12 502, v10 385.


Refusals: v14b 2 (qd_pandemic_01, qd_arknova_06); v12b 2 (same ids). Citations: v14b 107 (all verified = true), v12b 92 (all verified).

## 2. Pipeline fields (from results.jsonl)

| field | v12b | v14b |
|---|---|---|
| lang_check | ok 36 | ok 36 |
| truncation | ok 36 | ok 36 |
| parse_failed / fallback_used | False 36 / False 36 | False 36 / False 36 |
| refusal | True 2, False 34 | True 2, False 34 |
| lang (question) | uk 29, en 7 | uk 29, en 7 |
| origterms | not stored in results.jsonl | not stored in results.jsonl |
| prompt_version | app-answer-v12 16, +cov1 16, term 4 | app-answer-v14 16, +cov1 16, term 4 |
| numbers_not_in_sources non-empty | 1 | 1 |

## 3. Per-question and scope tables

## Per question

| id | v12b len | v14b len | ratio | v12b cit | v14b cit | v12b sent/items | v14b sent/items | v12b cited-sent share | v14b cited-sent share | v12b lat s | v14b lat s | v12b compl tok | v14b compl tok | refusal v12b/v14b | v12b out-of-gold cit share | v14b out-of-gold cit share |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| qd_catan_01 | 87 | 87 | 1.00 | 0 | 0 | 1/0 | 1/0 | 0.00 | 0.00 | 5.2 | 6.1 | 49 | 92 | yes/no | - | - |
| qd_catan_02 | 1487 | 1594 | 1.07 | 3 | 11 | 15/7 | 11/0 | 0.33 | 0.91 | 15.3 | 16.3 | 4677 | 4591 | no/no | 0.00 | 0.00 |
| qd_catan_03 | 214 | 234 | 1.09 | 1 | 1 | 1/0 | 1/0 | 1.00 | 1.00 | 2.4 | 6.1 | 254 | 253 | no/no | 0.00 | 0.00 |
| qd_catan_04 | 122 | 107 | 0.88 | 1 | 1 | 1/0 | 1/0 | 1.00 | 1.00 | 2.0 | 0.5 | 119 | 94 | no/no | 0.00 | 0.00 |
| qd_catan_05 | 238 | 329 | 1.38 | 1 | 1 | 2/0 | 3/0 | 0.50 | 0.33 | 1.9 | 51.9 | 312 | 340 | no/no | 0.00 | 0.00 |
| qd_catan_06 | 102 | 143 | 1.40 | 1 | 2 | 1/0 | 1/0 | 1.00 | 1.00 | 1.9 | 3.6 | 206 | 264 | no/no | 0.00 | 0.50 |
| qd_dominion_01 | 550 | 542 | 0.99 | 4 | 2 | 5/0 | 3/0 | 0.80 | 0.67 | 5.7 | 7.0 | 1468 | 741 | no/no | 0.50 | 0.50 |
| qd_dominion_02 | 393 | 1380 | 3.51 | 1 | 5 | 7/3 | 14/3 | 0.29 | 0.50 | 4.2 | 13.7 | 1073 | 3328 | no/no | 0.00 | 0.60 |
| qd_dominion_03 | 151 | 228 | 1.51 | 1 | 1 | 2/0 | 2/0 | 0.50 | 0.50 | 1.1 | 1.1 | 148 | 153 | no/no | 0.00 | 0.00 |
| qd_dominion_04 | 41 | 135 | 3.29 | 1 | 1 | 1/0 | 1/0 | 1.00 | 1.00 | 1.4 | 1.9 | 178 | 208 | no/no | 0.00 | 0.00 |
| qd_dominion_05 | 177 | 286 | 1.62 | 1 | 2 | 2/0 | 2/0 | 0.00 | 0.50 | 2.8 | 3.6 | 507 | 792 | no/no | 0.00 | 0.50 |
| qd_dominion_06 | 262 | 739 | 2.82 | 1 | 5 | 2/0 | 8/0 | 1.00 | 0.75 | 5.9 | 9.6 | 1587 | 1730 | no/no | 0.00 | 0.80 |
| qd_pandemic_01 | 83 | 80 | 0.96 | 0 | 0 | 1/0 | 1/0 | 0.00 | 0.00 | 6.4 | 28.1 | 49 | 49 | no/yes | - | - |
| qd_pandemic_02 | 1624 | 1732 | 1.07 | 7 | 6 | 17/6 | 19/6 | 0.47 | 0.47 | 17.4 | 18.4 | 4948 | 5434 | no/no | 0.00 | 0.00 |
| qd_pandemic_03 | 706 | 847 | 1.20 | 2 | 2 | 2/0 | 4/0 | 1.00 | 0.75 | 6.5 | 4.7 | 884 | 1027 | no/no | 0.50 | 0.50 |
| qd_pandemic_04 | 190 | 216 | 1.14 | 1 | 1 | 2/0 | 2/0 | 1.00 | 1.00 | 1.6 | 12.2 | 384 | 196 | no/no | 0.00 | 0.00 |
| qd_pandemic_05 | 626 | 736 | 1.18 | 4 | 4 | 12/3 | 9/4 | 0.50 | 0.44 | 5.6 | 32.5 | 1249 | 1256 | no/no | 0.00 | 0.00 |
| qd_pandemic_06 | 200 | 211 | 1.05 | 4 | 1 | 2/0 | 1/0 | 1.00 | 1.00 | 2.8 | 4.1 | 581 | 518 | no/no | 0.00 | 0.00 |
| qd_carcassonne_01 | 172 | 258 | 1.50 | 3 | 3 | 2/0 | 3/0 | 1.00 | 1.00 | 1.4 | 7.6 | 437 | 579 | no/no | 0.00 | 0.00 |
| qd_carcassonne_02 | 1019 | 1046 | 1.03 | 9 | 11 | 12/3 | 8/0 | 0.75 | 1.00 | 9.2 | 38.1 | 3031 | 3543 | no/no | 0.00 | 0.09 |
| qd_carcassonne_03 | 133 | 149 | 1.12 | 2 | 2 | 1/0 | 1/0 | 1.00 | 1.00 | 0.8 | 3.8 | 232 | 239 | no/no | 0.00 | 0.00 |
| qd_carcassonne_04 | 165 | 172 | 1.04 | 1 | 1 | 1/0 | 1/0 | 1.00 | 1.00 | 1.5 | 3.6 | 160 | 175 | no/no | 0.00 | 0.00 |
| qd_carcassonne_05 | 370 | 333 | 0.90 | 2 | 3 | 4/0 | 3/0 | 0.50 | 0.67 | 0.4 | 2.6 | 342 | 546 | no/no | 0.50 | 0.33 |
| qd_carcassonne_06 | 138 | 123 | 0.89 | 1 | 1 | 2/0 | 1/0 | 0.50 | 1.00 | 0.4 | 9.2 | 181 | 178 | no/no | 0.00 | 0.00 |
| qd_wingspan_01 | 116 | 236 | 2.03 | 3 | 3 | 2/0 | 2/0 | 1.00 | 1.00 | 2.1 | 2.3 | 348 | 391 | no/no | 0.00 | 0.00 |
| qd_wingspan_02 | 1304 | 1458 | 1.12 | 10 | 10 | 16/6 | 19/10 | 0.56 | 0.53 | 9.8 | 25.5 | 3281 | 3518 | no/no | 0.00 | 0.00 |
| qd_wingspan_03 | 177 | 202 | 1.14 | 1 | 1 | 2/0 | 2/0 | 1.00 | 1.00 | 3.1 | 5.2 | 275 | 290 | no/no | 0.00 | 0.00 |
| qd_wingspan_04 | 165 | 155 | 0.94 | 1 | 1 | 1/0 | 1/0 | 1.00 | 1.00 | 0.5 | 4.2 | 133 | 132 | no/no | 0.00 | 0.00 |
| qd_wingspan_05 | 202 | 260 | 1.29 | 2 | 2 | 2/0 | 2/0 | 1.00 | 0.50 | 1.9 | 5.3 | 378 | 410 | no/no | 0.00 | 0.00 |
| qd_wingspan_06 | 158 | 267 | 1.69 | 2 | 2 | 2/0 | 2/0 | 1.00 | 1.00 | 0.6 | 10.6 | 157 | 180 | no/no | 0.50 | 0.50 |
| qd_arknova_01 | 641 | 1314 | 2.05 | 2 | 3 | 4/0 | 7/0 | 0.50 | 0.71 | 12.7 | 7.7 | 2100 | 1885 | no/no | 0.00 | 0.00 |
| qd_arknova_02 | 1015 | 1123 | 1.11 | 11 | 10 | 18/8 | 20/10 | 0.56 | 0.50 | 8.6 | 11.3 | 2711 | 2572 | no/no | 0.00 | 0.00 |
| qd_arknova_03 | 218 | 341 | 1.56 | 2 | 2 | 2/0 | 2/0 | 1.00 | 1.00 | 0.5 | 3.3 | 214 | 261 | no/no | 0.00 | 0.00 |
| qd_arknova_04 | 234 | 220 | 0.94 | 2 | 2 | 2/0 | 2/0 | 1.00 | 1.00 | 2.0 | 4.3 | 357 | 390 | no/no | 0.00 | 0.00 |
| qd_arknova_05 | 294 | 706 | 2.40 | 4 | 4 | 2/0 | 4/0 | 1.00 | 0.75 | 4.2 | 4.7 | 1146 | 741 | no/no | 0.25 | 0.00 |
| qd_arknova_06 | 89 | 85 | 0.96 | 0 | 0 | 1/0 | 1/0 | 0.00 | 0.00 | 1.3 | 3.5 | 50 | 47 | yes/yes | - | - |

## Totals and means

| metric | v12b | v14b |
|---|---|---|
| total answer chars | 13863 | 18074 |
| mean answer chars | 385.1 | 502.1 |
| total citations | 92 | 107 |
| mean citations per answer | 2.56 | 2.97 |
| mean sentences per answer | 4.22 | 4.58 |
| mean list items per answer | 1 | 0.92 |
| mean cited-sentence share | 0.715 | 0.736 |
| mean latency s | 4.19 | 10.4 |
| total latency s | 151.0 | 374.2 |
| total completion tokens | 34206 | 37143 |
| refusals | 2 | 2 |
| answers with >=1 citation | 33 | 33 |
| mean out-of-gold citation share (gold questions with citations) | 0.068 | 0.131 |

Gold-evidence questions in quality_demo.jsonl: 35 of 36 (all 36 have a record; scope proxy uses key_facts/related_evidence pages).
Out-of-gold citation share, pooled: v12b 0.065, v14b 0.131.
Mean length ratio v14b/v12b (per question): 1.413; median 1.129; ratio of totals 1.304.

## Eight most-expanded questions (v14b longer than v12b)

| rank | id | ratio | v12b chars | v14b chars | abs diff | question |
|---|---|---|---|---|---|---|
| 1 | qd_dominion_02 | 3.51 | 393 | 1380 | +987 | Що робити у свій хід у Dominion і в якому порядку? |
| 2 | qd_dominion_04 | 3.29 | 41 | 135 | +94 | Я граю Militia, а в опонента в руці лише 3 карти. Що йому треба скинути? |
| 3 | qd_dominion_06 | 2.82 | 262 | 739 | +477 | Чи можна грати Dominion: Intrigue окремо від базової гри, чи змішувати з нею, і на скількох гравців? |
| 4 | qd_arknova_05 | 2.40 | 294 | 706 | +412 | Скільки грошей коштує стандартний вольєр на 4 клітинки? А кіоск? Чи можу я збудувати обидва за одну дію Build? |
| 5 | qd_arknova_01 | 2.05 | 641 | 1314 | +673 | Як виграти в Ark Nova і коли гра закінчується? |
| 6 | qd_wingspan_01 | 2.03 | 116 | 236 | +120 | Для скількох гравців Wingspan, скільки триває партія і як перемогти? |
| 7 | qd_wingspan_06 | 1.69 | 158 | 267 | +109 | Can I shuffle the European Expansion birds into my regular Wingspan deck, and which side of the goal board is recommended with it? |
| 8 | qd_dominion_05 | 1.62 | 177 | 286 | +109 | Я граю Remodel і викидаю з руки Estate. Карту якої максимальної вартості я можу взяти? А якщо в мене ще є 3 Gold в руці, можу доплатити й узяти дорожчу карту? |

### 1. qd_dominion_02: Що робити у свій хід у Dominion і в якому порядку?

v12b first 300 chars:

> Кожен хід складається з трьох фаз, які виконуються чітко по черзі одна за одною. /  / 1. Фаза дії (Action phase) — гравець може зіграти картку дії (Action card). / 2. Фаза купівлі (Buy phase) — гравець може купити картку, сплативши її вартість. / 3. Фаза прибирання (Clean-up phase) — гравець повинен скинути

v14b first 300 chars:

> Кожен ваш хід складається з трьох послідовних фаз, які потрібно виконувати в такому порядку: /  / 1. **Фаза дії** (Action phase): у цей час ви можете зіграти одну картку дії (Action card) зі своєї руки, поклавши її обличчям догори в ігрову зону та виконавши її інструкції. Зіграні дії дозволяють робити д

### 2. qd_dominion_04: Я граю Militia, а в опонента в руці лише 3 карти. Що йому треба скинути?

v12b first 300 chars:

> Опоненту не потрібно скидати жодних карт.

v14b first 300 chars:

> Опонент не повинен скидати жодної карти, оскільки умова карти Militia вимагає скидати карти лише тим гравцям, у яких їх більше ніж три.

### 3. qd_dominion_06: Чи можна грати Dominion: Intrigue окремо від базової гри, чи змішувати з нею, і на скількох гравців?

v12b first 300 chars:

> Так, доповнення Dominion: Intrigue можна грати як окремо, так і змішуючи з базовою грою. Правила розраховані на гру кількістю до шести гравців, при цьому завдяки поєднанню карт грошей та перемоги з базової гри вистачить на більшу кількість учасників, ніж чотири.

v14b first 300 chars:

> Доповнення Dominion: Intrigue додає 25 нових карт королівства (Kingdom cards) до Dominion. Ці карти можна грати разом із картами з базової гри або окремо. Правила включають те, як грати в гру з кількістю гравців до 6. Поєднуючи карти грошей та перемоги з тими, що є в базовій грі, гравці матимуть дос

### 4. qd_arknova_05: Скільки грошей коштує стандартний вольєр на 4 клітинки? А кіоск? Чи можу я збудувати обидва за одну дію Build?

v12b first 300 chars:

> Будівництво стандартного вольєра на 4 клітинки коштує 8 грошей, а кіоск (який займає 1 клітинку) коштує 2 гроші. Ви можете збудувати їх за одну дію будівництва (Build) за умови, що загальна кількість клітинок цих будівель не перевищує силу вашої карти дій, і ви не будуєте дві однакові будівлі.

v14b first 300 chars:

> Вартість будівництва стандартного вольєра (standard enclosure) або будь-якої іншої будівлі обчислюється множенням його розміру на 2 гроші. Оскільки стандартний вольєр на 4 клітинки має розмір 4, він коштує 8 грошей, а кіоск (kiosk), який має розмір 1, коштує 2 гроші. Ви можете збудувати кілька будів

### 5. qd_arknova_01: Як виграти в Ark Nova і коли гра закінчується?

v12b first 300 chars:

> Щоб виграти в Ark Nova, потрібно набрати найбільшу кількість переможних очок, які визначаються через підсумкові очки — це різниця між значенням привабливості та цільовим числом у кінці гри. У разі нічиєї перемагає гравець, який підтримав найбільше проєктів охорони природи (conservation projects). /  / Г

v14b first 300 chars:

> Мета гри в Ark Nova полягає в тому, щоб побудувати найуспішніший зоопарк, досягнувши найкращої комбінації привабливості та охорони природи. Трек привабливості (Appeal track) і трек охорони природи (Conservation track) просуваються в протилежних напрямках. /  / Кінець гри настає, коли лічильник охорони п

### 6. qd_wingspan_01: Для скількох гравців Wingspan, скільки триває партія і як перемогти?

v12b first 300 chars:

> Гра Wingspan розрахована на 1-5 гравців і триває 4 раунди. /  / Перемагає гравець, який набере найбільшу кількість очок.

v14b first 300 chars:

> Настільна гра Wingspan розрахована на 1–5 гравців і триває протягом 4 раундів. Переможцем стає гравець із найбільшою кількістю очок, які нараховуються за птахів, бонусні карти, цілі кінця раунду, яйця, кешовану їжу та загорнених птахів.

### 7. qd_wingspan_06: Can I shuffle the European Expansion birds into my regular Wingspan deck, and which side of the goal board is recommended with it?

v12b first 300 chars:

> Yes, you can shuffle the European Expansion birds in with all other bird cards. It is recommended to use the green side of the goal board with this expansion.

v14b first 300 chars:

> Yes, you can shuffle the European Expansion bird cards directly into your regular deck of bird cards. When playing with this expansion, it is recommended to use the green side of the goal mat (board), because some of the new goals do not work well with the blue side.

### 8. qd_dominion_05: Я граю Remodel і викидаю з руки Estate. Карту якої максимальної вартості я можу взяти? А якщо в мене ще є 3 Gold в руці, можу доплатити й узяти дорожчу карту?

v12b first 300 chars:

> Ви можете взяти карту вартістю, що дорівнює вартості естейту (Estate) або будь-якій меншій сумі. Додавати монети з рукаву чи інших карток дій, щоб взяти дорожчу карту, не можна.

v14b first 300 chars:

> Коли ви граєте картку Ремодел (Remodel) і викидаєте у смітник естейт (Estate) вартістю 2 монети, ви можете отримати картку вартістю до 4 монет включно. Доплачувати золотом (Gold) з руки не можна: правила забороняють додавати монети від скарбів чи інших дій, щоб отримати дорожчу картку.

## Scope proxy definition

Gold pages = set of (document_id, page) from key_facts and related_evidence in annotations/questions/quality_demo.jsonl (all 36 questions have gold pages). Out-of-gold citation share = citations whose (document_id, page) is not in the gold set, divided by the answer's citations. It is a page-level proxy only; it does not check quotes or relevance.
