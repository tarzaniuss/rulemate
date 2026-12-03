# Retrieval coverage (no LLM)

Context = qa.service.select_context (same code as the app) + generation.build_messages trimming (request cap 6000 incl. 1600 completion). Hit = chunk of the fact's document with >= 80% quote words. Term bridge (LLM) is skipped (* = mode term, bridge skipped). Questions use the documents of their `scope` as the user's selection (unless --no-scope).

Skipped (game not in library): -

| id | game | mode | facts | in_retrieved | in_model | tok before | tok after | reasons of misses |
|---|---|---|---|---|---|---|---|---|
| qd_catan_01 | Catan | plain | 0 | 0 | 0 | 2303 | 2303 | - |
| qd_catan_02 | Catan | seq | 4 | 0 | 0 | 2595 | 2595 | candidate_not_selected_wrong_section x4 |
| qd_catan_03 | Catan | term | 2 | 2 | 2 | 2498 | 2498 | - |
| qd_catan_04 | Catan | plain | 3 | 3 | 3 | 2434 | 2434 | - |
| qd_catan_05 | Catan | plain | 3 | 3 | 3 | 2399 | 2399 | - |
| qd_catan_06 | Catan | plain | 2 | 2 | 2 | 2351 | 2351 | - |
| qd_dominion_01 | Dominion | general | 4 | 4 | 4 | 2888 | 2888 | - |
| qd_dominion_02 | Dominion | seq | 4 | 4 | 4 | 2813 | 2813 | - |
| qd_dominion_03 | Dominion | plain | 3 | 3 | 3 | 2186 | 2186 | - |
| qd_dominion_04 | Dominion | plain | 2 | 2 | 2 | 2430 | 2430 | - |
| qd_dominion_05 | Dominion | plain | 3 | 3 | 3 | 2417 | 2417 | - |
| qd_dominion_06 | Dominion | plain | 4 | 4 | 4 | 2402 | 2402 | - |
| qd_pandemic_01 | Pandemic | general | 0 | 0 | 0 | 2672 | 2672 | - |
| qd_pandemic_02 | Pandemic | seq | 4 | 4 | 4 | 2566 | 2566 | - |
| qd_pandemic_03 | Pandemic | plain | 4 | 4 | 4 | 2399 | 2399 | - |
| qd_pandemic_04 | Pandemic | plain | 3 | 3 | 3 | 2384 | 2384 | - |
| qd_pandemic_05 | Pandemic | plain | 3 | 3 | 3 | 2322 | 2322 | - |
| qd_pandemic_06 | Pandemic | plain | 3 | 3 | 3 | 2325 | 2325 | - |
| qd_carcassonne_01 | Carcassonne | general | 3 | 3 | 3 | 2829 | 2829 | - |
| qd_carcassonne_02 | Carcassonne | seq | 4 | 4 | 4 | 2496 | 2496 | - |
| qd_carcassonne_03 | Carcassonne | plain | 0 | 0 | 0 | 2164 | 2164 | - |
| qd_carcassonne_04 | Carcassonne | plain | 2 | 2 | 2 | 2497 | 2497 | - |
| qd_carcassonne_05 | Carcassonne | plain | 2 | 2 | 2 | 2480 | 2480 | - |
| qd_carcassonne_06 | Carcassonne | plain | 3 | 3 | 3 | 2403 | 2403 | - |
| qd_wingspan_01 | Wingspan | general | 3 | 3 | 3 | 2507 | 2507 | - |
| qd_wingspan_02 | Wingspan | seq | 4 | 4 | 4 | 2771 | 2771 | - |
| qd_wingspan_03 | Wingspan | plain | 3 | 3 | 3 | 2485 | 2485 | - |
| qd_wingspan_04 | Wingspan | plain | 2 | 2 | 2 | 2386 | 2386 | - |
| qd_wingspan_05 | Wingspan | plain | 3 | 3 | 3 | 2332 | 2075 | - |
| qd_wingspan_06 | Wingspan | plain | 3 | 2 | 2 | 2439 | 2439 | not_in_dense_top30 x1 |
| qd_arknova_01 | Ark Nova | general | 4 | 3 | 3 | 2827 | 2827 | section_expansion_missed x1 |
| qd_arknova_02 | Ark Nova | seq | 4 | 2 | 2 | 2815 | 2815 | candidate_not_selected_wrong_section x2 |
| qd_arknova_03 | Ark Nova | plain | 3 | 3 | 3 | 2434 | 2434 | - |
| qd_arknova_04 | Ark Nova | plain | 3 | 3 | 3 | 2320 | 2320 | - |
| qd_arknova_05 | Ark Nova | plain | 3 | 3 | 3 | 2344 | 2344 | - |
| qd_arknova_06 | Ark Nova | seq | 0 | 0 | 0 | 2811 | 2811 | - |

## Totals

- questions: 36; with facts: 32; facts: 100
- facts in retrieved (before trim): 92/100 (92%)
- facts in model context (after trim): 92/100 (92%)
- questions with ALL facts in model context: 28/32 (88%)
- questions with NO fact in model context: 1/32 (3%)

### Miss reasons (facts not in model context)

- candidate_not_selected_wrong_section: 6
- not_in_dense_top30: 1
- section_expansion_missed: 1

### Fact coverage by answer_type

| answer_type | facts | in_retrieved | in_model |
|---|---|---|---|
| compat | 15 | 14/15 (93%) | 14/15 (93%) |
| edge_case | 15 | 15/15 (100%) | 15/15 (100%) |
| numeric | 17 | 17/17 (100%) | 17/17 (100%) |
| overview | 14 | 13/14 (93%) | 13/14 (93%) |
| setup_sequence | 24 | 18/24 (75%) | 18/24 (75%) |
| term | 15 | 15/15 (100%) | 15/15 (100%) |

### By mode

| mode | questions | facts | in_model |
|---|---|---|---|
| general | 5 | 14 | 13/14 (93%) |
| plain | 23 | 60 | 59/60 (98%) |
| seq | 7 | 24 | 18/24 (75%) |
| term | 1 | 2 | 2/2 (100%) |

## Worst questions

- qd_catan_02 (seq): 0/4 facts in model context; candidate_not_selected_wrong_section x4
- qd_arknova_02 (seq): 2/4 facts in model context; candidate_not_selected_wrong_section x2
- qd_wingspan_06 (plain): 2/3 facts in model context; not_in_dense_top30 x1
- qd_arknova_01 (general): 3/4 facts in model context; section_expansion_missed x1
- qd_dominion_01 (general): 4/4 facts in model context; -
- qd_dominion_02 (seq): 4/4 facts in model context; -
- qd_dominion_06 (plain): 4/4 facts in model context; -
- qd_pandemic_02 (seq): 4/4 facts in model context; -

## Detail: Pandemic, Dominion, Ark Nova

### qd_dominion_01 [Dominion, mode=general] Про що гра Dominion і як у ній перемогти та коли гра закінчується?
selected docs: ['dominion']; chunks 10->10; tokens 2888->2888

- **IN MODEL** Dominion: гра про побудову колоди карт. (doc dominion p.2) quote: "This is a game of building a deck of cards."
  - chunk dominion:structural:0 pos 3 tokens 312 section `None` cov 1.0
- **IN MODEL** Перемагає той, хто має найбільше переможних очок у своїй колоді. (doc dominion p.2) quote: "The player with the most victory points in his Deck at game end wins."
  - chunk dominion:structural:0 pos 3 tokens 312 section `None` cov 1.0
- **IN MODEL** Гра закінчується в кінці ходу, коли порожня купка Province АБО порожні будь-які 3 купки Supply. (doc dominion p.8) quote: "The game ends at the end of any player’s turn when either: 1) the Supply pile of Province cards is empty or 2)"
  - chunk dominion:structural:15 pos 7 tokens 336 section `the Supply > CLEAN-UP PHASE` cov 1.0
- **IN MODEL** Нічия: перемагає той із претендентів, хто зробив найменше ходів; якщо ходів порівну, перемога спільна. (doc dominion p.8) quote: "If the highest scores are tied at the end of the game, the tied player who has had the fewest turns wins the g"
  - chunk dominion:structural:16 pos 8 tokens 189 section `the Supply > CLEAN-UP PHASE` cov 1.0

### qd_dominion_02 [Dominion, mode=seq] Що робити у свій хід у Dominion і в якому порядку?
selected docs: ['dominion']; chunks 12->12; tokens 2813->2813

- **IN MODEL** Хід має три фази за порядком: A) Action (можна зіграти одну Action), B) Buy (можна купити одну карту). (doc dominion p.6) quote: "A) Action phase - the player may play an Action. B) Buy phase - the player may buy a card."
  - chunk dominion:structural:7 pos 5 tokens 113 section `the Supply > TURN OVERVIEW` cov 1.0
- **IN MODEL** C) Clean-up: скинути і зіграні, і незіграні карти та добрати 5 нових. (doc dominion p.6) quote: "C) Clean-up phase - the player must discard both played and unplayed cards and draws five new cards."
  - chunk dominion:structural:7 pos 5 tokens 113 section `the Supply > TURN OVERVIEW` cov 1.0
- **IN MODEL** У перші 2 ходи Action зіграти нема чим: у стартовій колоді з 10 карт їх немає. (doc dominion p.6) quote: "Since players do not start the game with any Action cards in their initial Decks of 10 cards, a player will no"
  - chunk dominion:structural:8 pos 11 tokens 293 section `the Supply > ACTION PHASE` cov 1.0
- **IN MODEL** За хід дозволено 1 Action і 1 Buy, більше лише завдяки зіграним Action-картам. (doc dominion p.12) quote: "During each turn, a player is allowed 1 Action and 1 Buy, but may be entitled to more based on Action cards pl"
  - chunk dominion:structural:22 pos 0 tokens 343 section `The first few turns - how your first game might go > SAMPLE ACTION CARD` cov 1.0

### qd_dominion_03 [Dominion, mode=plain] What does 'Gain' mean in Dominion? Does a gained card go to my hand, and can I use its ability right away?
selected docs: ['dominion']; chunks 7->7; tokens 2186->2186

- **IN MODEL** Gain: гравець бере карту (зазвичай із Supply) і кладе її у свій Discard pile, якщо картка не вказує інакше. (doc dominion p.7) quote: "“Gain” – when a player gains a card, he takes the gained card (usually from the Supply) and puts it onto his D"
  - chunk dominion:structural:11 pos 1 tokens 289 section `the Supply > ACTION PHASE > Common terms used on the Action cards:` cov 1.0
- **IN MODEL** Здобуту карту одразу використати (її здібність) не можна. (doc dominion p.7) quote: "The player does not get to use the card when he gains it."
  - chunk dominion:structural:11 pos 1 tokens 289 section `the Supply > ACTION PHASE > Common terms used on the Action cards:` cov 1.0
- **IN MODEL** Виняток із прикладу картки Mine: здобута нею карта Treasure іде в руку і її можна витратити того ж ходу. (doc dominion p.14) quote: "The gained card goes in your hand; thus, you can spend it the same turn."
  - chunk dominion:structural:26 pos 0 tokens 320 section `The first few turns - how your first game might go > SAMPLE ACTION CARD` cov 1.0

### qd_dominion_04 [Dominion, mode=plain] Я граю Militia, а в опонента в руці лише 3 карти. Що йому треба скинути?
selected docs: ['dominion']; chunks 9->9; tokens 2430->2430

- **IN MODEL** Атаковані гравці скидають карти, доки в руці не залишиться лише 3. (doc dominion p.14) quote: "The attacked players discard cards until they have only 3 cards in hand."
  - chunk dominion:structural:25 pos 0 tokens 349 section `The first few turns - how your first game might go > SAMPLE ACTION CARD` cov 1.0
- **IN MODEL** Гравці, які мали 3 або менше карт у руці, нічого не скидають. (doc dominion p.14) quote: "Players who had 3 or fewer cards in hand when Militia was played do not discard any cards."
  - chunk dominion:structural:25 pos 0 tokens 349 section `The first few turns - how your first game might go > SAMPLE ACTION CARD` cov 1.0

### qd_dominion_05 [Dominion, mode=plain] Я граю Remodel і викидаю з руки Estate. Карту якої максимальної вартості я можу взяти? А якщо в мене ще є 3 Gold в руці, можу доплатити й узяти дорожчу карту?
selected docs: ['dominion']; chunks 9->9; tokens 2417->2417

- **IN MODEL** Estate має вартість 2, тож Remodel дає карту вартістю до 4 монет (приклад з правил: Smithy); карта йде в Discard pile. (doc dominion p.10) quote: "You decide to trash the Estate from your hand and Gain a Smithy from the supply (cost = 4 Coins = cost of Esta"
  - chunk dominion:structural:20 pos 1 tokens 272 section `The first few turns - how your first game might go > 3rd turn` cov 1.0
- **IN MODEL** Вартість не мусить бути рівно +2: можна й дешевшу. (doc dominion p.15) quote: "The gained card need not cost exactly 2 coins more than the trashed card; it can cost that much or any amount "
  - chunk dominion:structural:27 pos 0 tokens 297 section `The first few turns - how your first game might go > SAMPLE ACTION CARD` cov 1.0
- **IN MODEL** Монети з Treasure в руці чи попередніх Action не збільшують межу вартості, тож дорожчу карту не взяти. (doc dominion p.15) quote: "You cannot use coins from Treasures or previous Actions (like the Market) to increase the cost of the card you"
  - chunk dominion:structural:27 pos 0 tokens 297 section `The first few turns - how your first game might go > SAMPLE ACTION CARD` cov 1.0

### qd_dominion_06 [Dominion, mode=plain] Чи можна грати Dominion: Intrigue окремо від базової гри, чи змішувати з нею, і на скількох гравців?
selected docs: ['dominion', 'dominion-intrigue']; chunks 8->8; tokens 2402->2402

- **IN MODEL** Карти Intrigue можна грати разом із картами базової гри або окремо. (doc dominion-intrigue p.1) quote: "These cards can be played with the cards from the basic game or on their own."
  - chunk dominion-intrigue:structural:0 pos 1 tokens 348 section `None` cov 1.0
- **IN MODEL** Правила Intrigue описують гру до 6 гравців. (doc dominion-intrigue p.1) quote: "The rules include how to play a game with up to 6 players."
  - chunk dominion-intrigue:structural:0 pos 1 tokens 348 section `None` cov 1.0
- **IN MODEL** Для більш ніж 4 гравців гроші й переможні карти об'єднують із базовою грою. (doc dominion-intrigue p.1) quote: "By combining the money and victory cards with those in the basic game, players will have sufficient cards to p"
  - chunk dominion-intrigue:structural:0 pos 1 tokens 348 section `None` cov 1.0
- **IN MODEL** Новачкам радять починати з базової гри. (doc dominion-intrigue p.1) quote: "We recommend that new players begin with the basic game."
  - chunk dominion-intrigue:structural:0 pos 1 tokens 348 section `None` cov 1.0

### qd_pandemic_01 [Pandemic, mode=general] Скільки часу займає одна партія в Pandemic?
selected docs: ['pandemic']; chunks 13->13; tokens 2672->2672


### qd_pandemic_02 [Pandemic, mode=seq] Покроково: як підготувати Pandemic до гри втрьох?
selected docs: ['pandemic']; chunks 11->11; tokens 2566->2566

- **IN MODEL** Постав 1 дослідницьку станцію в Атланті (пішаки ролей теж ставляться в Атланту). (doc pandemic p.2) quote: "Place 1 research station in Atlanta."
  - chunk pandemic:structural:2 pos 0 tokens 245 section `SETUP` cov 1.0
- **IN MODEL** Спершу роздай початкові руки: у грі втрьох по 3 карти (епідемії на цьому етапі вилучені з колоди). (doc pandemic p.2) quote: "3-player game 3"
  - chunk pandemic:structural:2 pos 0 tokens 245 section `SETUP` cov 1.0
- **IN MODEL** Карти Epidemic відкласти до кроку 5: вони замішуються в колоду гравців ПІСЛЯ роздачі рук. (doc pandemic p.2) quote: "Take the Epidemic cards out the Player Deck and set them aside until Step 5."
  - chunk pandemic:structural:2 pos 0 tokens 245 section `SETUP` cov 1.0
- **IN MODEL** Зараження: 3 карти -> по 3 кубики, ще 3 карти -> по 2 кубики, ще 3 -> по 1 (усього 9 міст, 18 кубиків); маркер швидкості зараження на лівому '2'. (doc pandemic p.3) quote: "Shuffle the Infection cards and flip over 3 of them. Put 3 disease cubes of the matching color on each of thes"
  - chunk pandemic:structural:3 pos 1 tokens 183 section `SETUP > Infection Rate Marker` cov 1.0

### qd_pandemic_03 [Pandemic, mode=plain] Що таке спалах (outbreak) у Pandemic і що таке ланцюгова реакція?
selected docs: ['pandemic']; chunks 10->10; tokens 2399->2399

- **IN MODEL** Спалах: маркер спалахів +1 на треку, і по 1 кубику кольору хвороби на кожне сполучене місто. (doc pandemic p.7) quote: "When a disease outbreak occurs, move the outbreaks marker forward 1 space on the Outbreaks Track. Then, place "
  - chunk pandemic:structural:16 pos 0 tokens 300 section `Place infection rate marker 3 and infect 9 cities > TURN END` cov 1.0
- **IN MODEL** Якщо в сусідньому місті вже 3 кубики цього кольору, 4-й не кладеться, а там стається ланцюговий спалах. (doc pandemic p.7) quote: "If any of them already has 3 cubes of the disease color, do not place a 4th cube in those cities. Instead, in "
  - chunk pandemic:structural:16 pos 0 tokens 300 section `Place infection rate marker 3 and infect 9 cities > TURN END` cov 0.973
- **IN MODEL** У місто, де вже був спалах під час цієї карти зараження, кубик не додається. (doc pandemic p.7) quote: "except do not add a cube to cities that have already had an outbreak (or a chain reaction outbreak) as part of"
  - chunk pandemic:structural:16 pos 0 tokens 300 section `Place infection rate marker 3 and infect 9 cities > TURN END` cov 1.0
- **IN MODEL** Якщо маркер дійшов до останньої клітинки треку спалахів, команда програла. (doc pandemic p.7) quote: "If the outbreaks marker reaches the last space of the Outbreaks Track, the game ends and your team has lost!"
  - chunk pandemic:structural:16 pos 0 tokens 300 section `Place infection rate marker 3 and infect 9 cities > TURN END` cov 1.0

### qd_pandemic_04 [Pandemic, mode=plain] Do we have to eradicate all four diseases to win Pandemic?
selected docs: ['pandemic']; chunks 11->11; tokens 2384->2384

- **IN MODEL** Ні: для перемоги досить вилікувати всі 4 хвороби, викорінювати не обов'язково. (doc pandemic p.7) quote: "The players do not have to eradicate all 4 diseases to win; just cure them."
  - chunk pandemic:structural:20 pos 0 tokens 151 section `Place infection rate marker 3 and infect 9 cities > G AME END` cov 1.0
- **IN MODEL** Після відкриття 4-го ліків гра одразу закінчується перемогою, скільки б кубиків не лишилось на карті. (doc pandemic p.7) quote: "Once all diseases are cured, the game ends and players win immediately, no matter how many cubes are on the bo"
  - chunk pandemic:structural:20 pos 0 tokens 151 section `Place infection rate marker 3 and infect 9 cities > G AME END` cov 1.0
- **IN MODEL** Ерадикація потрібна лише для користі: у зведених містах нові кубики не кладуться. (doc pandemic p.4) quote: "Eradicating a disease is not needed to win."
  - chunk pandemic:structural:8 pos 2 tokens 125 section `Place infection rate marker 3 and infect 9 cities > ACTIONS > OTHER ACTIONS > Share Knowledge` cov 1.0

### qd_pandemic_05 [Pandemic, mode=plain] Нас троє, граємо на рівні складності Standard. Скільки карт отримує кожен на початку і скільки карт Epidemic іде в колоду гравців?
selected docs: ['pandemic']; chunks 10->10; tokens 2322->2322

- **IN MODEL** Втрьох початкова рука: 3 карти кожному. (doc pandemic p.2) quote: "3-player game 3"
  - chunk pandemic:structural:4 pos 0 tokens 255 section `Place infection rate marker 3 and infect 9 cities > Begin play` cov 1.0
- **IN MODEL** Складність: 4/5/6 епідемій = Introductory/Standard/Heroic, отже Standard = 5 карт Epidemic. (doc pandemic p.3) quote: "Set the game’s difficulty level, by using either 4, 5, or 6 Epidemic cards, for an Introductory, Standard, or "
  - chunk pandemic:structural:4 pos 0 tokens 255 section `Place infection rate marker 3 and infect 9 cities > Begin play` cov 1.0
- **IN MODEL** Решту карт гравців ділять на стільки стосів, скільки епідемій (тут 5), і в кожен замішують по 1 Epidemic. (doc pandemic p.3) quote: "Divide the remaining player cards into face down piles, as equal in size as you can, so that the number of pil"
  - chunk pandemic:structural:4 pos 0 tokens 255 section `Place infection rate marker 3 and infect 9 cities > Begin play` cov 1.0

### qd_pandemic_06 [Pandemic, mode=plain] Що додає доповнення Pandemic: On the Brink і скільки гравців можна з ним?
selected docs: ['pandemic', 'pandemic-on-the-brink']; chunks 12->12; tokens 2325->2325

- **IN MODEL** Доповнення додає 5-го гравця, 6 ролей, 8 подій і 3 виклики (challenges). (doc pandemic-on-the-brink p.2) quote: "This expansion adds a 5th player, 6 roles, 8 events, and 3 challenges to Pandemic."
  - chunk pandemic-on-the-brink:structural:7 pos 0 tokens 117 section `OVERVIEW` cov 0.933
- **IN MODEL** З ним можна грати вп'ятьох: 5-му гравцю роль, а початкова рука 2 карти (як для 4 гравців). (doc pandemic-on-the-brink p.2) quote: "Pandemic can be played with 5 players. During setup, deal a Role card to the 5th player and 2 Player cards (as"
  - chunk pandemic-on-the-brink:structural:8 pos 1 tokens 103 section `NEW ROLES, EVENTS, AND RULES` cov 0.964
- **IN MODEL** Є рівень Legendary: 7 карт Epidemic. (doc pandemic-on-the-brink p.2) quote: "Feeling invincible? Try the Legendary difficulty level. Use the Epidemic card in this expansion to play with 7"
  - chunk pandemic-on-the-brink:structural:10 pos 10 tokens 95 section `NEW ROLES, EVENTS, AND RULES > Legendary Game` cov 1.0

### qd_arknova_01 [Ark Nova, mode=general] Як виграти в Ark Nova і коли гра закінчується?
selected docs: ['ark-nova']; chunks 14->14; tokens 2827->2827

- **IN MODEL** Треки привабливості та охорони природи рухаються назустріч; якщо лічильники зустрічаються, гра закінчується. (doc ark-nova p.2) quote: "These two tracks progress in opposite directions – if your counters meet, the game ends."
  - chunk ark-nova:structural:5 pos 5 tokens 312 section `INTRODUCTION & GOAL OF THE GAME` cov 1.0
- **IN MODEL** Кінець гри запускається, коли лічильники Conservation і Appeal в одній зоні підрахунку або минули один одного. (doc ark-nova p.18) quote: "If a player’s Conservation counter and Appeal counter are ever in the same scoring area, or if they pass one a"
  - chunk ark-nova:structural:72 pos 10 tokens 273 section `SOLO GAME > Gameplay / Breaks` cov 0.821
- **MISSED** Той, хто запустив кінець, завершує хід, решта робить ще по одному ходу. (doc ark-nova p.18) quote: "The player who triggered the end of the game will complete their turn and all other players will take one more"
  - reason: **section_expansion_missed**; db_chunk_id=ark-nova:structural:66; db_section_path=GAMEPLAY > Th e Association Board > Appeal and Conservation Points > Example: Income for kiosks; db_pages=[18]; db_tokens=244; rerank_score=-4.051; rerank_rank_among_candidates=8; n_candidates=29; in_dense_top30=True; section_matches_selected=True
- **IN MODEL** Очки = Appeal мінус цільове число зони Conservation; перемагає найвищий додатний результат. (doc ark-nova p.18) quote: "Subtract your Target Number from your Appeal value and the result is your Victory Points. The player with the "
  - chunk ark-nova:structural:67 pos 8 tokens 233 section `END OF GAME & FINAL SCORING` cov 1.0

### qd_arknova_02 [Ark Nova, mode=seq] Як почати гру в Ark Nova: які карти і скільки грошей я беру на початку?
selected docs: ['ark-nova']; chunks 12->12; tokens 2815->2815

- **MISSED** Взяти 8 карт зоопарку, залишити 4 у руку, решту 4 скинути. (doc ark-nova p.4) quote: "Draw 8 Zoo cards. Choose 4 of them to keep as hand cards"
  - reason: **candidate_not_selected_wrong_section**; db_chunk_id=ark-nova:structural:9; db_section_path=INTRODUCTION & GOAL OF THE GAME; db_pages=[4]; db_tokens=332; rerank_score=-4.152; rerank_rank_among_candidates=16; n_candidates=30; in_dense_top30=True; section_matches_selected=False
- **IN MODEL** Взяти 2 карти фінального підрахунку (тримати таємно). (doc ark-nova p.4) quote: "Draw 2 Final Scoring cards and place them next to your zoo map."
  - chunk ark-nova:structural:63 pos 8 tokens 324 section `GAMEPLAY > Th e Association Board > Appeal and Conservation Points` cov 0.846
- **IN MODEL** Узяти 25 грошей і покласти на нотатник мапи зоопарку. (doc ark-nova p.4) quote: "Take 25 money from the supply and put it on the notepad of your zoo map."
  - chunk ark-nova:structural:64 pos 3 tokens 317 section `GAMEPLAY > Th e Association Board > Break` cov 0.812
- **MISSED** Спільна підготовка: 6 карт з колоди відкрити на ігровому полі, це дисплей. (doc ark-nova p.3) quote: "Deal 6 face-down cards from the deck to the spaces provided on the game board. This is the display."
  - reason: **candidate_not_selected_wrong_section**; db_chunk_id=ark-nova:structural:6; db_section_path=INTRODUCTION & GOAL OF THE GAME; db_pages=[3]; db_tokens=251; rerank_score=-4.742; rerank_rank_among_candidates=20; n_candidates=30; in_dense_top30=True; section_matches_selected=False

### qd_arknova_03 [Ark Nova, mode=plain] What is the display in Ark Nova and what does 'within reputation range' mean?
selected docs: ['ark-nova']; chunks 9->9; tokens 2434->2434

- **IN MODEL** Дисплей: 6 карт на ігровому полі поряд із треком репутації. (doc ark-nova p.8) quote: "The game board has a display of 6 cards"
  - chunk ark-nova:structural:27 pos 0 tokens 301 section `GAMEPLAY > The Reputation Track and the Display` cov 1.0
- **IN MODEL** У межах репутації: карта на тій самій 'теці', що й ваш лічильник, і всі карти на теках з меншими номерами. (doc ark-nova p.8) quote: "Within reputation range is the card on the same folder as your counter as well as all cards on the lower-numbe"
  - chunk ark-nova:structural:27 pos 0 tokens 301 section `GAMEPLAY > The Reputation Track and the Display` cov 1.0
- **IN MODEL** Дисплей поповнюють лише в кінці ходу, а не одразу після взяття карти. (doc ark-nova p.8) quote: "If you have taken one or more cards from the display, do not replenish the display until you have completed yo"
  - chunk ark-nova:structural:55 pos 4 tokens 316 section `GAMEPLAY > Th e Association Board > Conservation Projects Layouts > ASSOCIATION` cov 0.87

### qd_arknova_04 [Ark Nova, mode=plain] З якою силою дії Cards можна взяти карту з дисплея (snap), і чи залежить це від апгрейду картки?
selected docs: ['ark-nova']; chunks 11->11; tokens 2320->2320

- **IN MODEL** Без апгрейду snap можливий із силою дії щонайменше 5. (doc ark-nova p.8) quote: "If you execute the action with a strength of at least 5"
  - chunk ark-nova:structural:24 pos 1 tokens 193 section `GAMEPLAY > The Break Track > Example: Perform an action > SNAPPING` cov 1.0
- **IN MODEL** Snap: замість добору з колоди береш рівно 1 карту з дисплея, будь-яку, незалежно від репутації. (doc ark-nova p.8) quote: "you may take exactly 1 card from the display into your hand. This is called Snapping. You may take any card, r"
  - chunk ark-nova:structural:24 pos 1 tokens 193 section `GAMEPLAY > The Break Track > Example: Perform an action > SNAPPING` cov 1.0
- **IN MODEL** Після апгрейду Cards (сторона II) snap можливий уже з силою 3. (doc ark-nova p.8) quote: "If you have upgraded the Cards action, you can snap at a lower strength level, starting from a strength of 3"
  - chunk ark-nova:structural:26 pos 0 tokens 84 section `GAMEPLAY > The Break Track > Example: Perform an action > SNAPPING` cov 0.952

### qd_arknova_05 [Ark Nova, mode=plain] Скільки грошей коштує стандартний вольєр на 4 клітинки? А кіоск? Чи можу я збудувати обидва за одну дію Build?
selected docs: ['ark-nova']; chunks 10->10; tokens 2344->2344

- **IN MODEL** Вартість будівлі = розмір x 2: вольєр на 4 клітинки коштує 8, кіоск (розмір 1) коштує 2. (doc ark-nova p.9) quote: "The cost of a building is twice the number of spaces it will cover, called the size. Therefore, cost = size x2"
  - chunk ark-nova:structural:31 pos 2 tokens 171 section `GAMEPLAY > The Reputation Track and the Display > Example: Taking cards using side II` cov 1.0
- **IN MODEL** Звичайна (неапгрейднута) дія Build: рівно 1 будівля в межах максимального розміру, тож обидва за одну дію не вийде. (doc ark-nova p.9) quote: "Build exactly 1 building of your choice with a maximum size of"
  - chunk ark-nova:structural:29 pos 0 tokens 281 section `GAMEPLAY > The Reputation Track and the Display > Example: Taking cards using side II` cov 1.0
- **IN MODEL** Після апгрейду Build можна кілька різних будівель за одну дію (розмір сумарно в межах сили), але не двох однакових. (doc ark-nova p.9) quote: "In addition, you now have the opportunity to build several buildings with one action. However, you may not bui"
  - chunk ark-nova:structural:31 pos 2 tokens 171 section `GAMEPLAY > The Reputation Track and the Display > Example: Taking cards using side II` cov 1.0

### qd_arknova_06 [Ark Nova, mode=seq] Чи є для Ark Nova доповнення і як їх підключити до гри?
selected docs: ['ark-nova']; chunks 13->13; tokens 2811->2811


