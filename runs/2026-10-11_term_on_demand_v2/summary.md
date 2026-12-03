# Terms on demand, iteration 2 (last) (experiment outside the product)

Run: `runs/2026-10-11_term_on_demand_v2/`. Criteria: `experiments/term_on_demand.yaml` (unchanged); procedure: `experiments/term_on_demand_v2.yaml`. Generator gemini-3.5-flash-lite; checker (other model) gemini-3.1-flash-lite; router mode experiment. Quality is NOT assessed here.

## Numbers (computed by the script)

- games done: ['Catan', 'Dominion', 'Pandemic', 'Scythe', 'Wingspan', 'Game of Thrones HBO']
- answers: 34
- refusals: 7
- flagged terms (with repeats): 47
- dropped as generic: 0
- unique candidate terms: 39
- pairs in sample: 38
- explanations by status: {'confirmed': 32, 'not_defined': 0, 'not_confirmed': 0, 'unsupported': 6, 'lang_failed': 0, 'error': 0}
- confirmed share of sample: 84.2%
- skipped for budget: 1
- explain CLEAN s p50/p95 (retrieval + all LLM latencies of the explanation, waits excluded): 3.56/6.85
- explain WAIT s (429 retries / rate-limit sleeps; outside p50/p95): max / sum / n>2s: 22.25 / 35.9 / 3
- explain total wall s p50/p95 (incl. waits): 3.77/11.27
- answer lang retries / fixed by checker / issues left: 0 / 1 / 1
- definitions corrected by checker: 4
- terms with translation replaced (language check): 0
- tokens per game (main): {'Catan': 17760, 'Dominion': 19450, 'Pandemic': 18204, 'Scythe': 19076, 'Wingspan': 16656, 'Game of Thrones HBO': 17641}
- tokens main run: 108787
- tokens control run (separate): 14596
- tokens discarded pilot (Catan test run, support-check truncation bug): 19284
- tokens main + control + discarded: 142667
- consistency WITH memory (stems), all main answers: repeated concepts 6, occurrences 14, modal share 1.0, concepts with >1 variant 0, share of concepts with ONE variant 1.0
- consistency WITHOUT memory (control; games ['Dominion', 'Pandemic']): repeated concepts 2, occurrences 4, modal share 0.75, concepts with >1 variant 1, share with ONE variant 0.5
- consistency WITH memory on the SAME first <=5 questions (games in control): repeated concepts 1, occurrences 2, modal share 1.0, concepts with >1 variant 0, share with ONE variant 1.0

## DEVIATIONS

- Seed = 20261011 from the yaml (iteration 1 used 20261013); sample = up to 10 per game, 6 games; iteration 1 had 28 pairs (Dominion 8), not recorded then.
- Game of Thrones HBO replaces The Witcher: Old World in the game list (evaluator's task); its 10 questions are my own simple general ones.
- Router mode = experiment (iteration 1 wrongly used system); generator gemini-3.5-flash-lite, checker gemini-3.1-flash-lite.
- Context budgets reduced to fit 20k tokens/game: answers 1200 -> 500, explanations 1500 -> 600 (rules in the parent yaml).
- Questions per game are ADAPTIVE: asked in order until 10 unique non-generic terms or until the 20k/game cap leaves no room for explanations (min 2); only the sampled terms are explained. Criterion c is therefore measured on fewer answers than the 20 in the yaml.
- SAMPLE SHORTFALL: 38 pairs instead of 60 (per game: {'Catan': 8, 'Dominion': 6, 'Pandemic': 5, 'Scythe': 9, 'Wingspan': 5, 'Game of Thrones HBO': 5}). Reason: the 20k tokens/game cap (an answer costs ~1.5-2k, an explanation with support check ~1.3-1.6k) allowed 4-7 answers per game, which gave only 5-10 unique non-generic terms; Pandemic, Dominion, Wingspan, GoT had 5-6 terms. Reaching 60 needs ~35k tokens/game.
- Control run covers only Dominion and Pandemic (5 questions each, 14 596 tokens) because of the 150k total cap; the Catan test run (19 284 tokens, discarded) is counted.
- Latin words in uk definitions/translations are allowed in parentheses or when they are words of the original term (card names).
- The support check sees the quote with ~450 chars of context from the chunk, not all fragments.
- Control (no memory, no glossary, no language correction): first <= 5 questions the main run used; only games where the 150k total cap allowed; tokens reported separately and counted in the 150k.
- First Catan run (19 284 tokens) was DISCARDED: the support check (completion 150) was truncated by the checker's reasoning tokens (3 errors), and the language check flagged the word 'Catan'; fixed, Catan rerun; discarded tokens are counted in the 150k total.
- Tokens = provider usage in responses (prompt+completion); reasoning tokens, if any, are not in this number.

## Verifier sample: 38 pairs (<= 10 per game, seed 20261011, rng per game = Random('20261011-<game>'))

| # | game | term | translation_uk | explanation (null = rejected/not defined) | status | quote | page | raw definition if rejected | correct+useful? |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Catan | domestic trade | внутрішня торгівля | Внутрішня торгівля (domestic trade) — це обмін ресурсами з іншими гравцями у свій хід після кидка на виробництво ресурсів. | confirmed | On your turn, you may trade resources with the other players (after rolling for resource production). | 7 |  | |
| 2 | Catan | harbor | гавань | Гавані (harbors) дозволяють вам вигідніше торгувати ресурсами. | confirmed | Harbors allow you to trade resources more favorably. | 8 |  | |
| 3 | Catan | maritime trade | морська торгівля | Морська торгівля (maritime trade) дозволяє вам обмінювати ресурси під час фази торгівлі у свій хід без залучення іншого гравця. | confirmed | On your turn, you can trade resources using maritime trade during the trade phase even without involving another player. | 9 |  | |
| 4 | Catan | resource card | карта ресурсу | Карти ресурсу (resource cards) представляють 5 різних типів ресурсів, які ви отримуєте як дохід від виробництва ресурсів гексів. | confirmed | These resources are represented by “resource cards.” You receive these cards as income from the resource production of these hexes. | 10 |  | |
| 5 | Catan | settlement | поселення | Поселення дає 1 переможне очко. Воно будується на перетинах і приносить ресурси з прилеглих гексів. | confirmed | A settlement is worth 1 victory point. | 11 |  | |
| 6 | Catan | supply | запас | Запас (supply) містить поселення, які можна збудувати. | confirmed | You will then have the settlement in your supply, so you can build another settlement. | 12 |  | |
| 7 | Catan | victory points | переможні очки | Переможні очки (victory points) — це показник, досягнувши 10 яких на свій хід гравець виграє гру. | confirmed | The first player to reach (be at) 10 victory points (VPs) on his/her turn wins the game. | 14 |  | |
| 8 | Catan | victory point card | картка переможного очка | Картка переможного очка (victory point card) дає 1 переможне очко, і її слід тримати прихованою до кінця гри. | confirmed | Each victory point card is worth 1 victory point. | 14 |  | |
| 9 | Dominion | action | дія | не підтверджено цитатою | unsupported | In the Action phase, the player may play one Action card. | 6 | Дія — це процес, під час якого гравець може зіграти одну карту дії. | |
| 10 | Dominion | feast | бенкет | Отримана карта йде у ваш скид. | confirmed | The gained card goes into your Discard pile. | 13 |  | |
| 11 | Dominion | Smithy | Smithy | Smithy дозволяє взяти три карти (Draw three cards). | confirmed | Smithy – Draw three cards. | 15 |  | |
| 12 | Dominion | supply | запас | не підтверджено цитатою | unsupported | Each has his own player Dominion, built from the cards in the supply. | 12 | Запас — це місце, з якого гравці будують свої володіння, а також те, де можна перераховувати залишки карт у будь-якій купці. | |
| 13 | Dominion | throne room | тронна зала | не підтверджено цитатою | unsupported | If you use Throne Room on Feast, you will gain two cards, even though you can only trash Feast once. | 13 | Тронна зала (Throne Room) використовується для отримання двох карт, навіть попри те, що її можна видалити лише один раз. | |
| 14 | Dominion | victory points | переможні очки | Гравець з найбільшою кількістю переможних очок виграє. | confirmed | The player with the most victory points wins. | 8 |  | |
| 15 | Pandemic | cure | ліки | Мета гри полягає в тому, щоб відкрити ліки від усіх 4 хвороб. | confirmed | The goal is to discover cures for all 4 diseases. | 1 |  | |
| 16 | Pandemic | event card | карта події | Карта події (event card) — це те, що гравці можуть зіграти під час ходу, причому розігрування такої карти не вважається дією. | confirmed | During a turn, any player may play Event cards. | 7 |  | |
| 17 | Pandemic | outbreak | спалах | не підтверджено цитатою | unsupported | When a disease outbreak occurs, move the outbreaks marker forward 1 space on the Outbreaks Track. | 7 | Спалах (outbreak) відбувається, коли маркер спалахів просувається на 1 клітинку вперед на шкалі спалахів, а на кожне з'єднане місто виставляється 1 кубик хвороби відповідного кольору. | |
| 18 | Pandemic | research station | дослідницька станція | не підтверджено цитатою | unsupported | You may Discover a Cure at any Research Station | 8 | Дослідницька станція (research station) — це місце, де ви можете розробити ліки. | |
| 19 | Pandemic | scientist | вчений | Вчений потребує лише 4 картки міста одного кольору замість 5, щоб винайти ліки від цієї хвороби. | confirmed | The Scientist needs only 4 (not 5) City cards of the same disease color to Discover a Cure for that disease. | 8 |  | |
| 20 | Scythe | combat | бій | Бій відбувається, якщо персонаж або мехи гравця перебувають на одній території з персонажем чи мехами супротивника. | confirmed | If that player’s character and/or mechs share a territory with an opponent’s character and/or mechs, combat occurs. | 22 |  | |
| 21 | Scythe | combat card | бойова карта | Бойові карти (combat card) використовуються для збільшення сили, яку ви витрачаєте в бою. | confirmed | Combat cards are used to augment the power you spend in combat | 12 |  | |
| 22 | Scythe | encounter | зустріч | Зустріч (encounter) відбувається, коли ваш персонаж переміщується на територію з жетоном зустрічі. | confirmed | When you move your character onto a territory with an encounter token on it | 24 |  | |
| 23 | Scythe | faction | фракція | не підтверджено цитатою | unsupported | Each player should sit near the home base for their faction with their Faction Mat and Player Mat positioned in front of them | 6 | Фракція (faction) — це учасник гри, який має власну домашню базу та планшет. | |
| 24 | Scythe | mech | мех | Мехи можуть підбирати й залишати будь-яку кількість ваших робітників під час дії переміщення. | confirmed | MECHS: In addition to resources, your mechs can pick up and drop off any number of your workers during a Move action. | 11 |  | |
| 25 | Scythe | popularity | популярність | Популярність — це товар, який використовується в зустрічах і визначає ваш множник очок у кінці гри. | confirmed | Popularity is a commodity used in Encounters, and it determines your scoring multiplier at the end of the game. | 12 |  | |
| 26 | Scythe | power dial | диск сили | Диск сили (power dial) використовується гравцями під час бою для одночасного відкриття разом із бойовими картами. | confirmed | Both players reveal their Power Dials and selected combat cards simultaneously. | 23 |  | |
| 27 | Scythe | power track | трек сили | Трек сили (Power Track) — це шкала на ігровому полі, на якій розміщується маркер сили. | confirmed | Place your power token ( ) on the indicated level of the Power Track (on the game board). | 7 |  | |
| 28 | Scythe | territory | територія | Територія — це гекс на ігровому полі, позначений одним із типів місцевості. | confirmed | A territory is a hex on the board labeled with one of the following terrain types | 4 |  | |
| 29 | Wingspan | action cube | кубик дії | Кубик дії (action cube) розміщують на полі цілей, щоб позначити очки, які ви заробляєте за ціль. | confirmed | To indicate the points you score from that goal, each player must place an action cube on the goal board | 11 |  | |
| 30 | Wingspan | bird card | карта птаха | Карта птаха (bird card) — це один із компонентів гри. | confirmed | 170 bird cards | 1 |  | |
| 31 | Wingspan | bonus card | бонусна карта | Бонусна карта (bonus card) приносить очки наприкінці гри. Гравці отримують її на початку гри. | confirmed | As described in Setup, each player starts the game with 1 bonus card (selected from 2 random cards). | 11 |  | |
| 32 | Wingspan | food token | жетон їжі | Запас їжі (supply of food tokens) не обмежений, а якщо він вичерпається, потрібно звернутися до правил отримання їжі для його поповнення. | confirmed | The supply of food tokens is not intended to be limited. | 7 |  | |
| 33 | Wingspan | player mat | планшет гравця | Планшет гравця (player mat) обмежує вас максимум п'ятьма птахами в кожному середовищі існування. | confirmed | Your player mat limits you to a maximum of 5 birds in each habitat. | 6 |  | |
| 34 | Game of Thrones HBO | challenge | протистояння | Протистояння (challenge) є центром конфлікту у грі, під час якого гравці можуть атакувати один одного різними способами. | confirmed | The challenges phase is the center of conflict in Game of Thrones . | 9 |  | |
| 35 | Game of Thrones HBO | House banner | прапор Дому | Прапор Дому (House banner) вказує, який Дім контролює гравець, і використовується для зберігання жетонів влади. | confirmed | These large tokens indicate which House a player is controlling. They are also used to store power counters each player gains during the game. | 3 |  | |
| 36 | Game of Thrones HBO | kneeling position | колінопреклонена позиція | Колінопреклонена позиція (kneeling position) — це стан карти, коли її повертають на 90 градусів за годинниковою стрілкою. | confirmed | rotates the card 90 degrees clockwise; this is known as the kneeling position | 9 |  | |
| 37 | Game of Thrones HBO | power counter | жетон влади | Жетони влади (power counters) відстежують кількість здобутої гравцем влади, де кожен жетон дорівнює одній одиниці влади. | confirmed | Power counters track how much power each player has gained. Each power counter represents one power. | 3 |  | |
| 38 | Game of Thrones HBO | standing position | стояча позиція | Стояча позиція (standing position) — це положення, у якому гравець розміщує персонажа, локацію або покращення обличчям догори у своїй ігровій зоні під час його розігрування. | confirmed | When a player plays a character, location, or attachment, he places it faceup in his play area in what is called the standing position . | 9 |  | |

## Concept -> different Ukrainian variants (with memory; by 5-letter stems)

| game | original | variants (occurrences) |
|---|---|---|

## Control without memory: concept -> different variants

| game | original | variants (occurrences) |
|---|---|---|
| Pandemic | eventcard | {'карта подій': 1, 'карта події': 1} |

## All flagged terms (criterion b; 'dropped' = removed by the generic-word list)

| game | original | translation_uk | in fragments | dropped (generic) | real game term? |
|---|---|---|---|---|---|
| Catan | maritime trade | морська торгівля | True | False | |
| Catan | settlement | поселення | True | False | |
| Catan | harbor | гавань | True | False | |
| Catan | resource card | карта ресурсу | True | False | |
| Catan | victory point card | картка переможного очка | True | False | |
| Catan | victory points | переможні очки | True | False | |
| Catan | supply | запас | True | False | |
| Catan | domestic trade | внутрішня торгівля | True | False | |
| Dominion | victory points | переможні очки | True | False | |
| Dominion | Smithy | Smithy | True | False | |
| Dominion | action | дія | True | False | |
| Dominion | supply | запас | True | False | |
| Dominion | feast | бенкет | True | False | |
| Dominion | throne room | тронна зала | True | False | |
| Pandemic | event card | карта події | True | False | |
| Pandemic | outbreak | спалах | True | False | |
| Pandemic | scientist | вчений | True | False | |
| Pandemic | cure | ліки | True | False | |
| Pandemic | research station | дослідницька станція | True | False | |
| Scythe | mech | мех | True | False | |
| Scythe | combat | бій | True | False | |
| Scythe | territory | територія | True | False | |
| Scythe | faction | фракція | True | False | |
| Scythe | worker | робітник | True | False | |
| Scythe | power dial | диск сили | True | False | |
| Scythe | power track | трек сили | True | False | |
| Scythe | combat card | бойова карта | True | False | |
| Scythe | popularity | популярність | True | False | |
| Scythe | encounter | зустріч | True | False | |
| Wingspan | bird card | карта птаха | True | False | |
| Wingspan | food token | жетон їжі | True | False | |
| Wingspan | bonus card | бонусна карта | True | False | |
| Wingspan | action cube | кубик дії | True | False | |
| Wingspan | player mat | планшет гравця | True | False | |
| Game of Thrones HBO | power counter | жетон влади | True | False | |
| Game of Thrones HBO | House banner | прапор Дому | True | False | |
| Game of Thrones HBO | challenge | протистояння | True | False | |
| Game of Thrones HBO | standing position | стояча позиція | True | False | |
| Game of Thrones HBO | kneeling position | колінопреклонена позиція | True | False | |

## Answers and explanations (full)

### Catan

**Q1.** Жодне з моїх поселень не стоїть на гавані. Чи можу я все одно обмінювати карти з банком?

Так, ви завжди можете здійснювати морську торгівлю (maritime trade) з банком у співвідношенні 4:1, навіть якщо ваше поселення (settlement) не побудоване на гавані (harbor). Для цього просто покладіть 4 однакові карти ресурсу (resource card) назад до їхньої стопки та візьміть натомість будь-яку 1 карту ресурсу на свій вибір із документа catan.

Terms: maritime trade -> морська торгівля; settlement -> поселення; harbor -> гавань; resource card -> карта ресурсу

**Q2.** Я купив карту розвитку, і вона виявилася картою переможного очка. Чи можу я відкрити її одразу, чи треба чекати хід, як з іншими новими картами?

Згідно з правилами гри Catan, якщо ви купуєте картку переможного очка (victory point card), ви можете одразу розкрити її у свій хід (and all other VP cards), якщо це приведе вас до 10 переможних очок для перемоги.

Terms: victory point card -> картка переможного очка; victory points -> переможні очки

**Q3.** У банку залишилася лише 1 руда, а за цим кидком мені належить 2, бо в мене там місто, і більше ніхто руди цього разу не видобуває. Чи отримаю я щось?

Так, ви отримаєте ту єдину руду, що залишилася в запасі (supply), адже нестача стосується лише вас, а решта згорає. Документ catan визначає це так: якщо нестача стосується лише одного гравця, йому віддають стільки ресурсів, скільки є, а решта пропаде.

Terms: supply -> запас

**Q4.** Зараз хід суперника. Чи можемо ми з ним обмінятися картами, чи я можу втиснути обмін з банком?

Під час чужого ходу ви можете здійснити внутрішню торгівлю (domestic trade) із гравцем, який ходить, якщо він цього захоче, але обмінюватися картами між собою інші гравці не можуть; водночас торгувати з банком під час чужого ходу заборонено.

Terms: domestic trade -> внутрішня торгівля; maritime trade -> морська торгівля

| term | status | explanation | page | quote | clean s | wait s |
|---|---|---|---|---|---|---|
| domestic trade | confirmed | Внутрішня торгівля (domestic trade) — це обмін ресурсами з іншими гравцями у свій хід після кидка на виробництво ресурсів. | 7 | On your turn, you may trade resources with the other players (after rolling for resource production). | 3.7 | 0.2 |
| harbor | confirmed | Гавані (harbors) дозволяють вам вигідніше торгувати ресурсами. | 8 | Harbors allow you to trade resources more favorably. | 3.53 | 0.04 |
| maritime trade | confirmed | Морська торгівля (maritime trade) дозволяє вам обмінювати ресурси під час фази торгівлі у свій хід без залучення іншого гравця. | 9 | On your turn, you can trade resources using maritime trade during the trade phase even without involving another player. | 3.52 | 0.03 |
| resource card | confirmed | Карти ресурсу (resource cards) представляють 5 різних типів ресурсів, які ви отримуєте як дохід від виробництва ресурсів гексів. | 10 | These resources are represented by “resource cards.” You receive these cards as income from the resource production of these hexes. | 3.1 | 0.06 |
| settlement | confirmed | Поселення дає 1 переможне очко. Воно будується на перетинах і приносить ресурси з прилеглих гексів. | 11 | A settlement is worth 1 victory point. | 3.56 | 0.04 |
| supply | confirmed | Запас (supply) містить поселення, які можна збудувати. | 12 | You will then have the settlement in your supply, so you can build another settlement. | 3.73 | 0.04 |
| victory points | confirmed | Переможні очки (victory points) — це показник, досягнувши 10 яких на свій хід гравець виграє гру. | 14 | The first player to reach (be at) 10 victory points (VPs) on his/her turn wins the game. | 3.76 | 0.03 |
| victory point card | confirmed | Картка переможного очка (victory point card) дає 1 переможне очко, і її слід тримати прихованою до кінця гри. | 14 | Each victory point card is worth 1 victory point. | 3.04 | 0.04 |

### Dominion

**Q1.** Гра закінчилася на моєму ході, я був першим гравцем, і ми з другом маємо порівну очок. Хто виграє?

У разі нічиєї за переможні очки (victory points) виграє гравець із меншою кількістю ходів; якщо ж кількість ходів однакова, оголошується спільна перемога. Оскільки ви були першим гравцем і гра закінчилася на вашому ході, ви зробили на один ход більше за свого друга (другого гравця), тож у разі рівності очок переможе ваш друг, який мав менше ходів.

Terms: victory points -> переможні очки

**Q2.** Я щойно купив Smithy на останні монети. Чи потрапляє вона мені в руку, щоб я міг зіграти її зараз?

Ні, куплена карта Smithy потрапляє у ваш скид (Discard pile), а не в руку.

Terms: Smithy -> Smithy

**Q3.** У мене на руці дві Smithy і більше жодних карт дій. Чи можу я зіграти обидві?

Так, ви можете зіграти обидві карти Smithy по черзі, оскільки перша зіграна карта дій (Action) зазвичай дає додаткові дії, або якщо ви маєте достатньо дій для кожної (але пам'ятайте, що правила згадують підрахунок залишкових дій). Однак у наданих правилах немає деталей щодо того, чи дає Smithy додаткові дії, проте ви можете розігрувати кілька карт дій поспіль, якщо маєте на це відповідну кількість дій.

Terms: action -> дія; supply -> запас

**Q4.** Якщо я граю Throne Room на Market, скільки карт я витягну, скільки додаткових купівель отримаю і скільки дій у мене залишиться?

Якщо ви зіграєте тронний зал (Throne Room) на ринок (Market), ви отримаєте ефект цієї карти двічі, але уривки правил не містять точних даних про те, скільки саме карт, купівель та дій це дасть у сумі, окрім згадки у документі Dominion, що після дворазового розіграшу ринку у вас залишиться лише 1 дія (Action).

Terms: action -> дія

**Q5.** Чи можна зіграти Nobles як дію, і чи вона при цьому все одно рахується картою перемоги для очок наприкінці гри?

У наданих правилах нічого не сказано про карту Nobles, тому я не можу відповісти на це запитання.

Terms: 

**Q6.** Як працює карта Possession? Чи керую я ходом іншого гравця, коли її граю?

У наданих правилах нічого не сказано про карту Possession чи керування ходом іншого гравця.

Terms: 

**Q7.** Якщо я граю Throne Room на Feast, чи справді я отримаю дві карти, хоча Feast можна знищити лише раз?

Так, зігравши тронна зала (Throne Room) на бенкет (Feast), ви отримаєте дві карти, оскільки знищення самої карти бенкет не є умовою для їх отримання. Документ dominion підтверджує: «If you use Throne Room on Feast, you will gain two cards, even though you can only trash Feast once» (dom. 13).

Terms: feast -> бенкет; throne room -> тронна зала

| term | status | explanation | page | quote | clean s | wait s |
|---|---|---|---|---|---|---|
| action | unsupported | не підтверджено цитатою | 6 | In the Action phase, the player may play one Action card. | 2.99 | 0.08 |
| feast | confirmed | Отримана карта йде у ваш скид. | 13 | The gained card goes into your Discard pile. | 3.55 | 0.03 |
| Smithy | confirmed | Smithy дозволяє взяти три карти (Draw three cards). | 15 | Smithy – Draw three cards. | 3.04 | 0.03 |
| supply | unsupported | не підтверджено цитатою | 12 | Each has his own player Dominion, built from the cards in the supply. | 6.85 | 0.04 |
| throne room | unsupported | не підтверджено цитатою | 13 | If you use Throne Room on Feast, you will gain two cards, even though you can only trash Feast once. | 4.0 | 0.04 |
| victory points | confirmed | Гравець з найбільшою кількістю переможних очок виграє. | 8 | The player with the most victory points wins. | 3.15 | 0.05 |

### Pandemic

**Q1.** Я взяв дві карти, і тепер у мене на руці дев'ять. Що мені робити?

Якщо у вас на руці (hand) є понад 7 карт, вам потрібно одразу скинути зайві карти або розіграти карти подій (Event cards), доки у вас не залишиться рівно 7 карт.

Terms: 

**Q2.** Колода гравців майже закінчилася. Якщо вона вичерпається, чи можна перетасувати скид і зробити нову?

Ні, перетасовувати скид не можна: якщо в колоді гравців залишається менше 2 карт, гра одразу закінчується поразкою вашої команди.

Terms: 

**Q3.** Скільки карт отримує кожен гравець на початку гри втрьох і в якому місті ми всі починаємо?

У наданих правилах з документу pandemic не зазначено, скільки карт отримує кожен гравець на початку гри втрьох і в якому місті всі починають.

Terms: 

**Q4.** Інфекційна карта щойно спричинила спалах. Чи можу я зіграти Airlift, щоб перенести Спеціаліста з карантину поруч і зупинити його?

Ні, ви не можете зіграти карту події Перекидання (Airlift), щоб зупинити спалах (outbreak), який щойно стався через витягнуту інфекційну карту, оскільки правила забороняють розігрувати події під час інфекцій між витягуванням карт.

Terms: event card -> карта події; outbreak -> спалах

**Q5.** Ми граємо виклик Virulent Strain, у ролі Virulent Strain — карта Complex Molecular Structure, а в когось є Вчений. Скільки карт цього кольору йому потрібно, щоб вилікувати хворобу?

Згідно з правилом у документі pandemic, Вчений (Scientist) потребує лише 4 карт міста (City card) одного кольору замість 5, щоб відкрити ліки (Discover a Cure).

Terms: scientist -> вчений

**Q6.** Скільки зазвичай триває партія в Pandemic?

У наданих правилах з базової гри (pandemic) не зазначено, скільки зазвичай триває партія.

Terms: 

**Q7.** Чи можна вилікувати хворобу на будь-якій станції досліджень, чи колір міста станції має збігатися з хворобою?

Ви можете розробити ліки (Discover a Cure) на будь-якій дослідницькій станції (research station), і колір її міста не обов'язково має збігатися з кольором хвороби, яку ви лікуєте.

Terms: cure -> ліки; research station -> дослідницька станція

| term | status | explanation | page | quote | clean s | wait s |
|---|---|---|---|---|---|---|
| cure | confirmed | Мета гри полягає в тому, щоб відкрити ліки від усіх 4 хвороб. | 1 | The goal is to discover cures for all 4 diseases. | 2.8 | 0.19 |
| event card | confirmed | Карта події (event card) — це те, що гравці можуть зіграти під час ходу, причому розігрування такої карти не вважається дією. | 7 | During a turn, any player may play Event cards. | 3.56 | 0.03 |
| outbreak | unsupported | не підтверджено цитатою | 7 | When a disease outbreak occurs, move the outbreaks marker forward 1 space on the Outbreaks Track. | 4.03 | 0.04 |
| research station | unsupported | не підтверджено цитатою | 8 | You may Discover a Cure at any Research Station | 3.94 | 0.02 |
| scientist | confirmed | Вчений потребує лише 4 картки міста одного кольору замість 5, щоб винайти ліки від цієї хвороби. | 8 | The Scientist needs only 4 (not 5) City cards of the same disease color to Discover a Cure for that disease. | 5.84 | 0.03 |

### Scythe

**Q1.** Що таке мех і що він робить у грі?

Мех (mech) — це бойова одиниця, яка може переносити робітників, брати участь у боях (зокрема на озерах, якщо активовані спеціальні здібності) та пересуватися по ігровому полю.

Terms: mech -> мех; combat -> бій; territory -> територія; faction -> фракція

**Q2.** Чим відрізняються робітники від мехів?

Робітники (worker) можуть виробляти ресурси й інших робітників, виставляти мехи (mech) та будувати будівлі, а також пересуваються на мехах. Мехи ж беруть участь у бій (combat) і можуть перевозити робітників під час руху, але самі не здатні будувати, виробляти чи перевозити персонажа.

Terms: worker -> робітник; mech -> мех

**Q3.** Як працює бойова потужність у бою?

У бою ви таємно обираєте кількість сили на диску сили (Power Dial), яку готові витратити, причому не більше, ніж маєте на треку сили (Power Track), і максимум до 7. Додатково ви можете за бажанням підкласти за диск сили по одній бойовій карті (combat card) з руки за кожну вашу одиницю (мех (mech) або персонаж), що бере участь у бою.

Terms: power dial -> диск сили; power track -> трек сили; combat card -> бойова карта; mech -> мех

**Q4.** Що таке популярність і на що вона впливає?

Популярність (popularity) — це показник на шкалі popularity track, який використовується під час зустрічей (encounter) та визначає ваш множник підрахунку балів у кінці гри.

Terms: popularity -> популярність; encounter -> зустріч

| term | status | explanation | page | quote | clean s | wait s |
|---|---|---|---|---|---|---|
| combat | confirmed | Бій відбувається, якщо персонаж або мехи гравця перебувають на одній території з персонажем чи мехами супротивника. | 22 | If that player’s character and/or mechs share a territory with an opponent’s character and/or mechs, combat occurs. | 3.15 | 22.25 |
| combat card | confirmed | Бойові карти (combat card) використовуються для збільшення сили, яку ви витрачаєте в бою. | 12 | Combat cards are used to augment the power you spend in combat | 3.19 | 0.73 |
| encounter | confirmed | Зустріч (encounter) відбувається, коли ваш персонаж переміщується на територію з жетоном зустрічі. | 24 | When you move your character onto a territory with an encounter token on it | 5.72 | 0.04 |
| faction | unsupported | не підтверджено цитатою | 6 | Each player should sit near the home base for their faction with their Faction Mat and Player Mat positioned in front of them | 3.56 | 0.04 |
| mech | confirmed | Мехи можуть підбирати й залишати будь-яку кількість ваших робітників під час дії переміщення. | 11 | MECHS: In addition to resources, your mechs can pick up and drop off any number of your workers during a Move action. | 7.04 | 0.05 |
| popularity | confirmed | Популярність — це товар, який використовується в зустрічах і визначає ваш множник очок у кінці гри. | 12 | Popularity is a commodity used in Encounters, and it determines your scoring multiplier at the end of the game. | 4.16 | 0.06 |
| power dial | confirmed | Диск сили (power dial) використовується гравцями під час бою для одночасного відкриття разом із бойовими картами. | 23 | Both players reveal their Power Dials and selected combat cards simultaneously. | 2.78 | 0.04 |
| power track | confirmed | Трек сили (Power Track) — це шкала на ігровому полі, на якій розміщується маркер сили. | 7 | Place your power token ( ) on the indicated level of the Power Track (on the game board). | 3.74 | 0.04 |
| territory | confirmed | Територія — це гекс на ігровому полі, позначений одним із типів місцевості. | 4 | A territory is a hex on the board labeled with one of the following terrain types | 3.23 | 0.04 |

### Wingspan

**Q1.** На старті мені роздали 5 птахів і 5 різних жетонів їжі. Чи можна лишити все собі?

Ні, залишити все собі не можна. На початку гри з отриманих п'яти карт птахів (bird card) ви можете залишити собі не більше п'яти, але за кожну збережену карту доведеться скинути один жетон їжі (food token). Окрім того, бонусні карти (bonus card) теж доведеться відсіяти: із двох отриманих можна залишити лише одну.

Terms: bird card -> карта птаха; food token -> жетон їжі; bonus card -> бонусна карта

**Q2.** Якщо я граю птаха з коричневою здібністю на свій ліс, чи можу я одразу її використати?

Ні, одразу використати коричневу здібність не можна, оскільки згідно з правилами гри Крила (wingspan) розігрування карти птаха (bird card) дозволяє застосувати лише здібності типу "КОЛИ РОЗІГРАНО" (WHEN PLAYED), тоді як коричневі здібності в цей момент не активуються.

Terms: bird card -> карта птаха

**Q3.** Чому в 3-му раунді я маю лише 6 ходів, хоча починав із 8 кубиків?

У третьому раунді ви маєте лише 6 ходів через те, що в кінці кожного раунду один кубик дії (action cube) використовується для позначення вашого результату на планшеті цілей (goal board). Згідно з правилами документа wingspan, після завершення раунду ви виставляєте жетон на кінець раунду, через що у вас щоразу стає на один кубик менше: у першому раунді — 8 ходів, у другому — 7, у третьому — 6, а в четвертому — 5.

Terms: action cube -> кубик дії

**Q4.** З європейським доповненням, чи я, як і раніше, першим ділом прибираю кубики дій з планшета наприкінці раунду, ще до спрацювання здібностей бірюзових птахів?

У наданих правилах з доповнення «wingspan» нічого не сказано про європейське доповнення та бірюзових птахів. Згідно з документами wingspan, кінець раунду настає, коли всі гравці розмістили всі свої кубики дії (action cube). Тоді треба прибрати всі кубики дії з планшета гравця (player mat) як перший крок.

Terms: action cube -> кубик дії; player mat -> планшет гравця

**Q5.** У моєму парку живуть Coal Tit і Grey Heron. Чи рахуються вони для бонусної карти Photographer? У списку кольорів я не бачу «coal» чи «grey».

Для бонусної карти Photographer (Photographer) враховуються лише птахи, у чиїх іменах є кольори зі спеціального списку з додатка до гри (wingspan-appendix). Оскільки «coal» та «grey» там відсутні, ці птахи не зараховуються.

Terms: bonus card -> бонусна карта; bird card -> карта птаха

| term | status | explanation | page | quote | clean s | wait s |
|---|---|---|---|---|---|---|
| action cube | confirmed | Кубик дії (action cube) розміщують на полі цілей, щоб позначити очки, які ви заробляєте за ціль. | 11 | To indicate the points you score from that goal, each player must place an action cube on the goal board | 5.57 | 0.2 |
| bird card | confirmed | Карта птаха (bird card) — це один із компонентів гри. | 1 | 170 bird cards | 3.51 | 7.76 |
| bonus card | confirmed | Бонусна карта (bonus card) приносить очки наприкінці гри. Гравці отримують її на початку гри. | 11 | As described in Setup, each player starts the game with 1 bonus card (selected from 2 random cards). | 3.36 | 1.22 |
| food token | confirmed | Запас їжі (supply of food tokens) не обмежений, а якщо він вичерпається, потрібно звернутися до правил отримання їжі для його поповнення. | 7 | The supply of food tokens is not intended to be limited. | 3.61 | 0.05 |
| player mat | confirmed | Планшет гравця (player mat) обмежує вас максимум п'ятьма птахами в кожному середовищі існування. | 6 | Your player mat limits you to a maximum of 5 birds in each habitat. | 3.91 | 2.03 |

### Game of Thrones HBO

**Q1.** Яка мета гри і як визначають переможця?

Головна мета гри у грі Game of Thrones HBO — набрати 15 жетонів влади (power counters). Гра одразу завершується перемогою гравця, який першим назбирає 15 або більше жетонів влади на своєму прапорі Дому (House banner) та/або персонажах у грі. Якщо кілька гравців досягають цієї мети одночасно, переможцем стає перший гравець (first player).

Terms: power counter -> жетон влади; House banner -> прапор Дому

**Q2.** Як проходить раунд гри?

Гра триває кілька раундів (round), кожен з яких складається з семи послідовних фаз. Ви починаєте з фази замислів (Plot), а далі по черзі проходять фази взяття карт (Draw), викладання (Marshalling), протистоянь (Challenges), переваги (Dominance), підготовки (Standing) та оподаткування (Taxation). Після завершення сьомого етапу одразу починається новий раунд. Про це розповідається у документі game-of-thrones-hbo на сторінці 8.

Terms: 

**Q3.** Що таке дім і чим відрізняються дому гравців?

У наданих правилах не згадується, що таке дім і чим відрізняються дому гравців.

Terms: 

**Q4.** Що таке вплив і для чого його використовують?

Надані правила не містять інформації про те, що таке вплив і для чого його використовують.

Terms: 

**Q5.** Як відбувається бій?

Згідно з правилами базової гри Game of Thrones, гравці ведуть боротьбу через три типи протистоянь: військові (Military), інтриги (Intrigue) та влади (Power).

Terms: challenge -> протистояння

**Q6.** Що таке наказ і як їх роздають?

Надані правила з документа game-of-thrones-hbo не містять інформації про те, що таке наказ і як їх роздають.

Terms: 

**Q7.** Як працюють міцні позиції і постачання?

У наданих правилах з гри Game of Thrones HBO немає інформації про постачання. Натомість там згадуються стояча позиція (standing position) та колінопреклонена позиція (kneeling position), а під час фази стояння (Phase 6: Standing) усі гравці одночасно ставлять у стоячу позицію свої колінопреклонені персонажі, локації та доповнення.

Terms: standing position -> стояча позиція; kneeling position -> колінопреклонена позиція

| term | status | explanation | page | quote | clean s | wait s |
|---|---|---|---|---|---|---|
| challenge | confirmed | Протистояння (challenge) є центром конфлікту у грі, під час якого гравці можуть атакувати один одного різними способами. | 9 | The challenges phase is the center of conflict in Game of Thrones . | 17.3 | 0.1 |
| House banner | confirmed | Прапор Дому (House banner) вказує, який Дім контролює гравець, і використовується для зберігання жетонів влади. | 3 | These large tokens indicate which House a player is controlling. They are also used to store power counters each player gains during the game. | 3.34 | 0.03 |
| kneeling position | confirmed | Колінопреклонена позиція (kneeling position) — це стан карти, коли її повертають на 90 градусів за годинниковою стрілкою. | 9 | rotates the card 90 degrees clockwise; this is known as the kneeling position | 3.47 | 0.05 |
| power counter | confirmed | Жетони влади (power counters) відстежують кількість здобутої гравцем влади, де кожен жетон дорівнює одній одиниці влади. | 3 | Power counters track how much power each player has gained. Each power counter represents one power. | 3.52 | 0.03 |
| standing position | confirmed | Стояча позиція (standing position) — це положення, у якому гравець розміщує персонажа, локацію або покращення обличчям догори у своїй ігровій зоні під час його розігрування. | 9 | When a player plays a character, location, or attachment, he places it faceup in his play area in what is called the standing position . | 4.03 | 0.04 |
