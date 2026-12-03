# Answer fact recall (no LLM)

Script: `scripts/system_answer_fact_recall.py`. Gold: `key_facts` of `annotations/questions/quality_demo.jsonl` (each: fact text in Ukrainian, English quote, page). A fact counts as RECALLED when (a) the best 1-2 sentence window of the answer has cosine >= threshold (bge-m3, max over fact text and English quote) and (b) the answer is not a refusal. Headline = this semantic recall. STRICT recall additionally requires every digit number of the fact text (except 0 and 1) to occur as a digit in the answer; because numbers written in words fail this, strict is a lower bound and the semantic-hit/number-differs cases are listed for human reading.

## Threshold from data

Pairs: 199 verified citations of answers of both runs. Positive = citation quote (translation or original) vs the best window of its own answer; negative = same quote vs the best window of another answer of the same game. Chosen threshold **0.66** (best balanced accuracy 0.932; TPR 0.955, FPR 0.09).

- positive percentiles: {1: 0.616, 5: 0.661, 10: 0.702, 25: 0.801, 50: 0.851}
- negative percentiles: {50: 0.528, 75: 0.6, 90: 0.655, 95: 0.706, 99: 0.941}

## Overall recall

| run | facts | recalled (semantic) | strict (+digits) | missed RETRIEVAL | missed GENERATION | missed REFUSAL |
|---|---|---|---|---|---|---|
| 2026-10-22_v14b | 100 | 79/100 (79%) | 66/100 (66%) | 3 | 18 | 0 |
| 2026-10-21_v12b | 100 | 83/100 (83%) | 69/100 (69%) | 2 | 15 | 0 |

## Per game

| game | 2026-10-22_v14b | 2026-10-21_v12b |
|---|---|---|
| Ark Nova | 16/17 (94%) | 16/17 (94%) |
| Carcassonne | 10/14 (71%) | 12/14 (86%) |
| Catan | 10/14 (71%) | 12/14 (86%) |
| Dominion | 16/20 (80%) | 15/20 (75%) |
| Pandemic | 13/17 (76%) | 14/17 (82%) |
| Wingspan | 14/18 (78%) | 14/18 (78%) |

## Per answer type

| answer_type | 2026-10-22_v14b | 2026-10-21_v12b |
|---|---|---|
| compat | 6/15 (40%) | 10/15 (67%) |
| edge_case | 12/15 (80%) | 13/15 (87%) |
| numeric | 15/17 (88%) | 14/17 (82%) |
| overview | 14/14 (100%) | 14/14 (100%) |
| setup_sequence | 22/24 (92%) | 23/24 (96%) |
| term | 10/15 (67%) | 9/15 (60%) |

## Per question (recalled/facts; miss classes R=retrieval, G=generation, F=refusal)

| id | game | type | 2026-10-22_v14b | 2026-10-21_v12b |
|---|---|---|---|---|
| qd_catan_02 | Catan | setup_sequence | 4/4 | 4/4 |
| qd_catan_03 | Catan | term | 1/2 (G) | 1/2 (G) |
| qd_catan_04 | Catan | edge_case | 2/3 (G) | 2/3 (G) |
| qd_catan_05 | Catan | numeric | 3/3 | 3/3 |
| qd_catan_06 | Catan | compat | 0/2 (G) | 2/2 |
| qd_dominion_01 | Dominion | overview | 4/4 | 4/4 |
| qd_dominion_02 | Dominion | setup_sequence | 3/4 (G) | 3/4 (G) |
| qd_dominion_03 | Dominion | term | 3/3 | 3/3 |
| qd_dominion_04 | Dominion | edge_case | 1/2 (G) | 1/2 (G) |
| qd_dominion_05 | Dominion | numeric | 2/3 (G) | 1/3 (G) |
| qd_dominion_06 | Dominion | compat | 3/4 (G) | 3/4 (G) |
| qd_pandemic_02 | Pandemic | setup_sequence | 4/4 | 4/4 |
| qd_pandemic_03 | Pandemic | term | 2/4 (G) | 2/4 (G) |
| qd_pandemic_04 | Pandemic | edge_case | 3/3 | 3/3 |
| qd_pandemic_05 | Pandemic | numeric | 3/3 | 3/3 |
| qd_pandemic_06 | Pandemic | compat | 1/3 (G) | 2/3 (G) |
| qd_carcassonne_01 | Carcassonne | overview | 3/3 | 3/3 |
| qd_carcassonne_02 | Carcassonne | setup_sequence | 3/4 (G) | 4/4 |
| qd_carcassonne_04 | Carcassonne | edge_case | 2/2 | 2/2 |
| qd_carcassonne_05 | Carcassonne | numeric | 2/2 | 2/2 |
| qd_carcassonne_06 | Carcassonne | compat | 0/3 (R) | 1/3 (R) |
| qd_wingspan_01 | Wingspan | overview | 3/3 | 3/3 |
| qd_wingspan_02 | Wingspan | setup_sequence | 4/4 | 4/4 |
| qd_wingspan_03 | Wingspan | term | 2/3 (G) | 1/3 (G) |
| qd_wingspan_04 | Wingspan | edge_case | 1/2 (G) | 2/2 |
| qd_wingspan_05 | Wingspan | numeric | 2/3 (G) | 2/3 (G) |
| qd_wingspan_06 | Wingspan | compat | 2/3 (G) | 2/3 (G) |
| qd_arknova_01 | Ark Nova | overview | 4/4 | 4/4 |
| qd_arknova_02 | Ark Nova | setup_sequence | 4/4 | 4/4 |
| qd_arknova_03 | Ark Nova | term | 2/3 (G) | 2/3 (G) |
| qd_arknova_04 | Ark Nova | edge_case | 3/3 | 3/3 |
| qd_arknova_05 | Ark Nova | numeric | 3/3 | 3/3 |

## Misses of 2026-10-22_v14b

### RETRIEVAL (3)

- qd_carcassonne_06: Так, потрібна копія базової Carcassonne. (p.1; cos 0.652; semantic=False)
- qd_carcassonne_06: Доповнення можна додати повністю або частково (також комбінувати з іншими). (p.1; cos 0.644; semantic=False)
- qd_carcassonne_06: Нові плитки замішуються з плитками базової гри; дракона й фею кладуть осторонь. (p.1; cos 0.514; semantic=False)

### GENERATION (18)

- qd_catan_03: Крім того, нове поселення має з'єднуватися хоча б з однією вашою дорогою. (p.5; cos 0.55; semantic=False)
- qd_catan_04: Розірвати дорогу суперника можна, поставивши поселення на вільний перетин уздовж неї. (p.9; cos 0.47; semantic=False)
- qd_catan_06: Для сценаріїв Seafarers потрібні компоненти базової гри (The Settlers of Catan); сама коробка Seafarers недостатня. (p.2; cos 0.598; semantic=False)
- qd_catan_06: Правила Seafarers ті самі, що й у базовій грі, окрім зазначених доповнень (кораблі, спеціальні жетони перемоги, пірати). (p.2; cos 0.591; semantic=False)
- qd_dominion_02: У перші 2 ходи Action зіграти нема чим: у стартовій колоді з 10 карт їх немає. (p.6; cos 0.657; numbers missing: ['10']; semantic=False)
- qd_dominion_04: Атаковані гравці скидають карти, доки в руці не залишиться лише 3. (p.14; cos 0.65; numbers missing: ['3']; semantic=False)
- qd_dominion_05: Вартість не мусить бути рівно +2: можна й дешевшу. (p.15; cos 0.616; semantic=False)
- qd_dominion_06: Новачкам радять починати з базової гри. (p.1; cos 0.633; semantic=False)
- qd_pandemic_03: У місто, де вже був спалах під час цієї карти зараження, кубик не додається. (p.7; cos 0.617; semantic=False)
- qd_pandemic_03: Якщо маркер дійшов до останньої клітинки треку спалахів, команда програла. (p.7; cos 0.606; semantic=False)
- qd_pandemic_06: З ним можна грати вп'ятьох: 5-му гравцю роль, а початкова рука 2 карти (як для 4 гравців). (p.2; cos 0.58; numbers missing: ['2', '4', '5']; semantic=False)
- qd_pandemic_06: Є рівень Legendary: 7 карт Epidemic. (p.2; cos 0.565; numbers missing: ['7']; semantic=False)
- qd_carcassonne_02: Крок 3: підрахувати кожен об'єкт, який завершила покладена плитка. (p.3; cos 0.613; numbers missing: ['3']; semantic=False)
- qd_wingspan_03: Платити за птахів можна лише їжею поруч із матом, а не кешованою на картах. (p.6; cos 0.648; semantic=False)
- qd_wingspan_04: Лише 'WHEN PLAYED' здібність нового птаха може спрацювати; коричневі й рожеві не використовуються. (p.6; cos 0.622; semantic=False)
- qd_wingspan_05: У першому стовпчику яєць платити не треба. (p.6; cos 0.529; semantic=False)
- qd_wingspan_06: Нове: здібності кінця раунду (бірюзові) спрацьовують після всіх ходів раунду, перед підрахунком цілі. (p.2; cos 0.521; semantic=False)
- qd_arknova_03: Дисплей поповнюють лише в кінці ходу, а не одразу після взяття карти. (p.8; cos 0.575; semantic=False)

### REFUSAL (0)


### Semantic hit but a digit number of the fact is absent from the answer (13; check by eye)

- qd_catan_05: Скидає лише той, у кого більше 7 карт (8 і більше): половину своїх карт. missing ['8']; best sentence: Коли на кубиках випадає сімка, гравці, які мають на руках більше ніж 7 карт ресурсів, повинні скинути рівно половину (з округленням вниз).
- qd_dominion_01: Гра закінчується в кінці ходу, коли порожня купка Province АБО порожні будь-які 3 купки Supply. missing ['3']; best sentence: Партія завершується наприкінці ходу будь-якого гравця, якщо стопка карт провінцій (Provinces) у запасі порожня або ж порожні будь-які три стопки в запасі.
- qd_dominion_02: C) Clean-up: скинути і зіграні, і незіграні карти та добрати 5 нових. missing ['5']; best sentence: **Фаза прибирання** (Clean-up phase): ви повинні скинути всі картки, що залишилися у вашій руці, а також усі картки дії та скарби, які ви зіграли цього ходу, до своєї стопки скидання (Discard pile). Після цього візьміть нову руку з п'яти карт із вашої колоди (Deck).
- qd_dominion_04: Гравці, які мали 3 або менше карт у руці, нічого не скидають. missing ['3']; best sentence: Опонент не повинен скидати жодної карти, оскільки умова карти Militia вимагає скидати карти лише тим гравцям, у яких їх більше ніж три.
- qd_pandemic_02: Зараження: 3 карти -> по 3 кубики, ще 3 карти -> по 2 кубики, ще 3 -> по 1 (усього 9 міст, 18 кубиків); маркер швидкості зараження на лівому '2'. missing ['18', '9']; best sentence: Перетасуйте картки інфекцій (Infection cards) і послідовно розкрийте дев'ять із них: спочатку для трьох карток викладіть по 3 кубики хвороби (disease cube) на названі міста, для наступних трьох — по 2 кубики, і для останніх трьох — по 1 кубику.
- qd_pandemic_03: Якщо в сусідньому місті вже 3 кубики цього кольору, 4-й не кладеться, а там стається ланцюговий спалах. missing ['4']; best sentence: Якщо в якомусь із сусідніх міст уже є 3 кубики цього кольору, четвертий кубик туди знову ж таки не ставиться, натомість після завершення поточного спалаху там виникає ланцюгова реакція спалаху (chain reaction outbreak).
- qd_pandemic_04: Ні: для перемоги досить вилікувати всі 4 хвороби, викорінювати не обов'язково. missing ['4']; best sentence: No, you do not have to eradicate all four diseases to win; discovering cures for all four is enough.
- qd_pandemic_04: Після відкриття 4-го ліків гра одразу закінчується перемогою, скільки б кубиків не лишилось на карті. missing ['4']; best sentence: The game is won as soon as all four disease cures are discovered, regardless of how many cubes remain on the board.
- qd_pandemic_06: Доповнення додає 5-го гравця, 6 ролей, 8 подій і 3 виклики (challenges). missing ['5']; best sentence: Доповнення розширює гру, дозволяючи грати вп'ятьох, а також додає 6 ролей, 8 подій і 3 виклики: «Мутація» (Mutation), «Штам із непередбачуваними властивостями» (Virulent Strain) та «Біотерорист» (Bio-Terrorist).
- qd_carcassonne_02: Крок 2: за бажанням поставити міплу зі свого запасу на щойно покладену плитку. missing ['2']; best sentence: Потім гравець може за бажанням виставити міпл зі свого запасу на щойно викладений тайл, якщо на цьому об'єкті ще немає інших міплів.
- qd_carcassonne_05: Завершене місто: 2 очки за плитку + 2 за герб: 5*2 + 2*2 = 14. missing ['5']; best sentence: Добудоване місто приносить по 2 очки за кожну плитку та ще по 2 очки за кожен герб (coat of arms).
- qd_carcassonne_05: Недобудоване наприкінці: 1 очко за плитку + 1 за герб: 5 + 2 = 7. missing ['5']; best sentence: Для міста з п’яти плиток і двома гербами це складе 14 очок. Якщо ж гра завершилася, а місто залишилося недобудованим, воно оцінюється вдвічі дешевше: по 1 очку за кожну плитку та по 1 очку за кожен герб, що в такому разі дасть 7 очок.
- qd_wingspan_05: Стовпчики 2 і 3: 1 яйце; стовпчики 4 і 5: 2 яйця. Отже 4-й: 2 яйця, 2-й: 1 яйце. missing ['3', '4', '5']; best sentence: Щоб зіграти птаха в четвертий стовпчик планшета гравця (player mat), вам потрібно скинути 2 яйця, а для другого стовпчика — 1 яйце. Ці яйця необхідно скидати з будь-яких птахів, які вже розміщені на вашому планшеті гравця, повертаючи їх до запасу (egg supply).

(context check by quote in the DB chunks vs `coverage` in the run record: 0 disagreements)

## Misses of 2026-10-21_v12b

### RETRIEVAL (2)

- qd_carcassonne_06: Так, потрібна копія базової Carcassonne. (p.1; cos 0.596; semantic=False)
- qd_carcassonne_06: Нові плитки замішуються з плитками базової гри; дракона й фею кладуть осторонь. (p.1; cos 0.609; semantic=False)

### GENERATION (15)

- qd_catan_03: Крім того, нове поселення має з'єднуватися хоча б з однією вашою дорогою. (p.5; cos 0.543; semantic=False)
- qd_catan_04: Розірвати дорогу суперника можна, поставивши поселення на вільний перетин уздовж неї. (p.9; cos 0.462; semantic=False)
- qd_dominion_02: У перші 2 ходи Action зіграти нема чим: у стартовій колоді з 10 карт їх немає. (p.6; cos 0.579; numbers missing: ['10']; semantic=False)
- qd_dominion_04: Атаковані гравці скидають карти, доки в руці не залишиться лише 3. (p.14; cos 0.591; numbers missing: ['3']; semantic=False)
- qd_dominion_05: Estate має вартість 2, тож Remodel дає карту вартістю до 4 монет (приклад з правил: Smithy); карта йде в Discard pile. (p.10; cos 0.635; numbers missing: ['2', '4']; semantic=False)
- qd_dominion_05: Вартість не мусить бути рівно +2: можна й дешевшу. (p.15; cos 0.651; numbers missing: ['2']; semantic=False)
- qd_dominion_06: Новачкам радять починати з базової гри. (p.1; cos 0.605; semantic=False)
- qd_pandemic_03: У місто, де вже був спалах під час цієї карти зараження, кубик не додається. (p.7; cos 0.578; semantic=False)
- qd_pandemic_03: Якщо маркер дійшов до останньої клітинки треку спалахів, команда програла. (p.7; cos 0.601; semantic=False)
- qd_pandemic_06: Є рівень Legendary: 7 карт Epidemic. (p.2; cos 0.598; numbers missing: ['7']; semantic=False)
- qd_wingspan_03: Якщо жетони їжі закінчилися, кешувати можна карти (скинуті). (p.10; cos 0.66; semantic=False)
- qd_wingspan_03: Платити за птахів можна лише їжею поруч із матом, а не кешованою на картах. (p.6; cos 0.643; semantic=False)
- qd_wingspan_05: У першому стовпчику яєць платити не треба. (p.6; cos 0.594; semantic=False)
- qd_wingspan_06: Нове: здібності кінця раунду (бірюзові) спрацьовують після всіх ходів раунду, перед підрахунком цілі. (p.2; cos 0.488; semantic=False)
- qd_arknova_03: Дисплей поповнюють лише в кінці ходу, а не одразу після взяття карти. (p.8; cos 0.587; semantic=False)

### REFUSAL (0)


### Semantic hit but a digit number of the fact is absent from the answer (14; check by eye)

- qd_catan_03: Поселення можна ставити на перетин, лише якщо всі 3 сусідні перетини вільні (без поселень і міст), навіть своїх. missing ['3']; best sentence: Правило відстані (Distance Rule) означає, що ви можете побудувати поселення (settlement) лише на вільній перетині (intersection), якщо всі три сусідні перетини є вільними і не зайняті іншими поселеннями чи містами.
- qd_catan_05: Скидає лише той, у кого більше 7 карт (8 і більше): половину своїх карт. missing ['8']; best sentence: Кожен гравець, який має понад 7 карт ресурсів, повинен вибрати й повернути в банк половину своїх карт (з округленням вниз).
- qd_catan_05: Непарне число округлюється вниз: з 13 карт скидається 6 (лишається 7). missing ['13']; best sentence: Якщо випало 7, ви повинні скинути 6 карт ресурсів, а ваш сусід не скидає жодної карти, оскільки має рівно 7 карт. Кожен гравець, який має понад 7 карт ресурсів, повинен вибрати й повернути в банк половину своїх карт (з округленням вниз).
- qd_dominion_01: Гра закінчується в кінці ходу, коли порожня купка Province АБО порожні будь-які 3 купки Supply. missing ['3']; best sentence: Гра закінчується в кінці ходу будь-якого гравця, коли стопка карт Провінції (Provinces) стає порожньою або коли будь-які три стопки в запасі (Supply) порожні.
- qd_dominion_02: C) Clean-up: скинути і зіграні, і незіграні карти та добрати 5 нових. missing ['5']; best sentence: Фаза прибирання (Clean-up phase) — гравець повинен скинути і зіграні, і незіграні картки в стопку скидання (Discard pile) та доіграти п'ять нових карт.
- qd_dominion_04: Гравці, які мали 3 або менше карт у руці, нічого не скидають. missing ['3']; best sentence: Опоненту не потрібно скидати жодних карт.
- qd_dominion_06: Правила Intrigue описують гру до 6 гравців. missing ['6']; best sentence: Правила розраховані на гру кількістю до шести гравців, при цьому завдяки поєднанню карт грошей та перемоги з базової гри вистачить на більшу кількість учасників, ніж чотири.
- qd_dominion_06: Для більш ніж 4 гравців гроші й переможні карти об'єднують із базовою грою. missing ['4']; best sentence: Правила розраховані на гру кількістю до шести гравців, при цьому завдяки поєднанню карт грошей та перемоги з базової гри вистачить на більшу кількість учасників, ніж чотири.
- qd_pandemic_02: Зараження: 3 карти -> по 3 кубики, ще 3 карти -> по 2 кубики, ще 3 -> по 1 (усього 9 міст, 18 кубиків); маркер швидкості зараження на лівому '2'. missing ['18']; best sentence: Покладіть маркер темпу зараження на крайню ліву позначку «2» треку темпу зараження, перемішайте картки зараження та розіграйте первинне зараження 9 міст, перевертаючи їх по черзі: спочатку для 3 міст викладіть по 3 кубики відповідного кольору, використовуючи кубики хвороб відповідних кольорів карток, потім для наступних 3 міст — по 2 кубики, і для останніх 3 міст — по 1 кубику.
- qd_pandemic_03: Якщо в сусідньому місті вже 3 кубики цього кольору, 4-й не кладеться, а там стається ланцюговий спалах. missing ['3', '4']; best sentence: Ланцюгова реакція спалаху (chain reaction outbreak) відбувається тоді, коли внаслідок звичайного спалаху кубик намагаються додати до сусіднього міста, яке вже має три кубики цього ж кольору: замість цього четвертий кубиk не ставиться, натомість маркер спалахів знову просувається на одну поділку вперед, і кубики розсіюються по міжузгоджених сусідніх містах цього нового спалаху.
- qd_pandemic_04: Ні: для перемоги досить вилікувати всі 4 хвороби, викорінювати не обов'язково. missing ['4']; best sentence: You do not need to eradicate all four diseases to win the game, you only need to discover cures for all of them.
- qd_pandemic_04: Після відкриття 4-го ліків гра одразу закінчується перемогою, скільки б кубиків не лишилось на карті. missing ['4']; best sentence: The game ends in an immediate victory as soon as all four diseases are cured.
- qd_pandemic_06: З ним можна грати вп'ятьох: 5-му гравцю роль, а початкова рука 2 карти (як для 4 гравців). missing ['2', '4']; best sentence: З цим доповненням у гру може грати до 5 гравців.
- qd_wingspan_05: Стовпчики 2 і 3: 1 яйце; стовпчики 4 і 5: 2 яйця. Отже 4-й: 2 яйця, 2-й: 1 яйце. missing ['3', '4', '5']; best sentence: Щоб зіграти птаха в четвертий стовпчик, потрібно скинути 2 яйця, а для другого стовпчика — 1 яйце.

(context check by quote in the DB chunks vs `coverage` in the run record: 0 disagreements)

## Suspicious answer sentences (2026-10-22_v14b, top 15 of 129 sentences)

Flag = a digit number (not 0/1) that is absent from all context chunks the model saw, or max cosine to any 1-3 sentence context window below 0.699 (10th percentile of the cited sentences). Ranked: numbers first, then lowest support. For human reading; many are legitimate (own explanation, example, count in words).

1. [qd_carcassonne_05] support 0.686, cited=False, numbers not in context: ['14']  
   Для міста з п’яти плиток і двома гербами це складе 14 очок.
2. [qd_carcassonne_06] support 0.581, cited=True, numbers not in context: -  
   Для гри з доповненням обов'язково потрібна базова гра Каркассон, а саме доповнення можна інтегрувати повністю або частково.
3. [qd_catan_01] support 0.618, cited=False, numbers not in context: -  
   Надані правила не містять інформації про те, скільки зазвичай триває одна партія в грі.
4. [qd_catan_06] support 0.619, cited=True, numbers not in context: -  
   Ні, для гри у це доповнення обов'язково потрібна базова гра, оскільки усі розширення потребують базової гри (all expansions require core game).
5. [qd_carcassonne_02] support 0.636, cited=True, numbers not in context: -  
   Планшет для підрахунку очок (scoreboard) розмістіть збоку.
6. [qd_catan_05] support 0.649, cited=False, numbers not in context: -  
   Ваш сусід, маючи рівно 7 карт, не скидає нічого, оскільки правило стосується лише тих, у кого на руках понад 7 карт.
7. [qd_carcassonne_02] support 0.655, cited=True, numbers not in context: -  
   Ходи передаються за годинниковою стрілкою.
8. [qd_carcassonne_03] support 0.659, cited=True, numbers not in context: -  
   Абати (abbots) — це додаткові фігурки, по 1 в кожному з п'яти кольорів, які рекомендується повертати назад у коробку для першої партії в базовій грі.
9. [qd_arknova_05] support 0.663, cited=True, numbers not in context: -  
   Вартість будівництва стандартного вольєра (standard enclosure) або будь-якої іншої будівлі обчислюється множенням його розміру на 2 гроші.
10. [qd_arknova_05] support 0.663, cited=True, numbers not in context: -  
   Оскільки стандартний вольєр на 4 клітинки має розмір 4, він коштує 8 грошей, а кіоск (kiosk), який має розмір 1, коштує 2 гроші.
11. [qd_wingspan_02] support 0.67, cited=False, numbers not in context: -  
   Щоб розпочати гру в Wingspan, потрібно спершу підготувати загальні компоненти, а потім налаштувати гравців.
12. [qd_carcassonne_02] support 0.689, cited=True, numbers not in context: -  
   Щоб розпочати гру в Carcassonne, покладіть стартовий тайл (start tile) із темною сорочкою посередині столу, а решту тайлів перемішайте та сформуйте з них кілька доступних стопок сорочкою донизу.
13. [qd_arknova_01] support 0.693, cited=True, numbers not in context: -  
   Щоб їх обчислити, знадобиться зона підрахунку, у якій розташований ваш трекер охорони природи, та найнижче значення привабливості у цій зоні, що є вашим цільовим числом (Target Number): відніміть це цільове число від значення вашого трекера привабливості.
14. [qd_dominion_05] support 0.694, cited=True, numbers not in context: -  
   Коли ви граєте картку Ремодел (Remodel) і викидаєте у смітник естейт (Estate) вартістю 2 монети, ви можете отримати картку вартістю до 4 монет включно.
15. [qd_arknova_01] support 0.697, cited=True, numbers not in context: -  
   Трек привабливості (Appeal track) і трек охорони природи (Conservation track) просуваються в протилежних напрямках.

## Limits of the method

- Embedding similarity measures topical closeness, not entailment: a sentence with the right topic but a wrong condition can pass; a fact paraphrased into two distant sentences can fail (windows are at most 2 adjacent sentences).
- Numbers are checked as digits only; a number written in words (e.g. 'two') is not compared, and digits in the answer that the fact writes in words are accepted only via the same digit string.
- Gold facts are the annotators' selection, not all rules in the answer: the opposite check cannot say 'wrong', only 'not found in context'.
- Context presence = quote words >= 80% in a chunk the model saw (same rule as `system_retrieval_coverage.py`); a fact split over two chunks counts as absent.
- The threshold comes from citation-vs-answer pairs (answers close to the quoted wording), so it may be lenient for heavily reworded facts.

<!-- ANALYSIS -->
## Findings (written by hand from the tables above; script re-runs keep this part)

Data: 36 questions, 100 gold facts (30 questions have facts; the other 6 are unanswerable/refusal cases with no key facts). Threshold 0.66 (balanced accuracy 0.93 on 199 citation pairs; TPR 0.955, FPR 0.09). Per-fact result files: `runs/2026-10-22_answer_fact_recall/` (`results.jsonl`, `unsupported.jsonl`, `config.yaml`); 0 LLM calls.

- Semantic recall v14b 79/100, v12b 83/100 (strict with digits: 66 vs 69). With 100 facts the 4-fact gap is within noise, but the direction of the individual losses is informative (below).
- Misses by class (v14b): RETRIEVAL 3, GENERATION 18, REFUSAL 0. Retrieval is not the main problem; 97% of the gold quotes were in the context the model saw (`coverage` in the run records agrees with the DB check: 0 disagreements).
- Short answers lose facts. Answers under 350 characters: 38/54 facts recalled (70%); 350-900 characters: 15/18; over 900 characters: 26/28. 13 of the 18 GENERATION misses are in short answers (edge_case, compat, term, numeric questions) whose hidden inventory step did not run (`inventory_n` = 0); they state the headline conclusion but omit the condition or reason that the gold fact holds.
- The only RETRIEVAL misses (3 facts) are one question, qd_carcassonne_06: the expansion document was auto-selected (`auto_documents`) but no chunk of it reached the context (all chunks are from the base game). Four other auto-selected expansions did contribute chunks.
- v12b -> v14b regressions (lost facts): qd_catan_06 (2 -> 0: v14b answer is one sentence that only says "the base game is required" and drops the reason and "rules are the same"), qd_pandemic_06 (the "how many players" half of a two-part question is reduced to "five" without the rule), qd_carcassonne_02 (step 3 "score completed features" dropped: coverage repair rejected as `content_removed`), qd_wingspan_04, qd_carcassonne_06. Gains: qd_dominion_05, qd_wingspan_03.
- Number differences: 13 facts are semantic hits whose digits are absent from the answer; reading the listed best sentences, almost all write the number in words ("three piles", "four diseases") or in the other language, so they are not errors. The strict column is only a lower bound.
- Suspicious sentences (top 15 list above): the number check found one case, qd_carcassonne_05 "14 points" which is the model's own arithmetic from the rule (5 tiles x 2 + 2 shields x 2; the number is not in the text, the formula is). The low-support cases are mostly cited sentences with long translated terms, a refusal sentence and general-knowledge-like phrasing; none looked like an invented rule at a first reading. So this check gives few real alarms on this set; it is a net, not a measure.

## Ranked improvements (general fixes only)

1. Run the coverage/inventory step for non-sequence questions too (edge cases, compat, terms, numeric). Evidence: 13 of 18 GENERATION misses are in answers under 350 characters with `inventory_n` = 0 (qd_catan_03/04/06, qd_dominion_04/05, qd_pandemic_06, qd_wingspan_03-06, qd_arknova_03); recall for such answers is 70% vs 89% for longer ones. Sketch: after the answer, list the rule statements of the retrieved evidence that bear on the question (the inventory already exists) and, when the answer lacks the conditions or reasons, one extend-only repair call ("add what is missing, keep the answer"), with the existing `content_removed` / `no_gain` guards. Expected effect: +8 to +12 facts of 100. Proof: re-run this script (semantic recall must rise, short-answer bucket above 80%), `system_regression.py` (no new failures), support check (score distribution not worse), and token/latency totals in the run summary (the cost of extra calls).
2. Keep the "why" with the "yes/no". Evidence: qd_catan_06 v14b answer 143 characters, 0/2 facts, vs v12b 2/2; qd_wingspan_04 and qd_wingspan_06 similar. Sketch: in the general answer prompt, one rule: after the direct answer, add the one rule or condition from the excerpts that makes it true (composition policy: own wording allowed, rule statements cited). Proof: this script on the 6 compat/edge questions per game, plus length distribution of answers (must not turn into transcripts: `system_cite_align_check.py` marker coverage unchanged).
3. Answer every part of a multi-part question. Evidence: qd_pandemic_06 ("what does it add and how many players": the second half reduced to a bare number; 2 facts lost), qd_carcassonne_06 ("is the base game needed and can it be added partially": the base game stated, the "partial / combine" half lost in v14b with cos 0.644 vs 0.919 in v12b). Sketch: the planner (qa/planner.py) already splits the question; add an LLM-free gate that embeds each sub-question and requires an answer sentence above the data-chosen threshold (this report's 0.66 measured the same kind of pair), otherwise one retry. Proof: this script on the two-part questions; `system_planner_route_check.py` must not change.
4. Guarantee a context slot for each auto-selected document. Evidence: qd_carcassonne_06: expansion auto-selected but 0 chunks in context (3 of the 3 RETRIEVAL misses; the other four auto-selected expansions get chunks). Sketch: in context selection, when a document was chosen (by the user or the router), reserve at least k chunks of its best reranked candidates before filling the budget from the base game. Proof: `system_retrieval_coverage.py` (facts in model context must stay >= the current count; qd_carcassonne_06 must reach 3/3) and the RETRIEVAL count of this script = 0.
5. Make a failed coverage repair non-destructive. Evidence: qd_carcassonne_02 v14b `rejected: content_removed`, steps 0, step 3 lost (v12b repaired it; 4/4 vs 2/4); 1 `unparsable` and 1 `no_gain` more in v14b. Sketch: if the repair is rejected, keep the first answer and append the missing inventory items as a short continuation instead of discarding the repair; log the reason. Proof: this script on setup_sequence (24 facts, v14b 19 vs v12b 21), `coverage_step.rejected` counts in the run summary.
6. Compare numbers across languages and in words in the metric. Evidence: 13 digit mismatches in v14b (14 in v12b) are mostly numbers in words. Sketch: normalise number words by a library (not a word list) before the digit check, or add a small bge-m3 check of the numeric clause. Proof: strict recall approaches semantic recall; not a product change.
7. Enlarge the gold set before trusting small differences. Evidence: 100 facts, a 4-fact gap between versions; per-type buckets have 14 to 24 facts; the threshold calibration used answers close to the quote wording. Sketch: 15-20 more questions with 3-4 verified facts each, especially compat and edge_case, annotated from the PDF text. Proof: bootstrap interval of recall in this script (not yet implemented) narrows.
8. Treat the unsupported-claim check as an alarm only. Evidence: only one numeric flag in 129 sentences and it was legitimate arithmetic. Sketch: keep it in diagnostics; do not add a blocking gate on it (it would hit framing and arithmetic). Proof: no regression metric needed; re-read the top-15 list after each prompt change.

Not found in the data: REFUSAL misses (0), wrong-language failures in these answers (pandemic_04 and wingspan_04 are English because the questions are English).
