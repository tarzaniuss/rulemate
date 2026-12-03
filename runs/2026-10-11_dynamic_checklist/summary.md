# Dynamic setup checklist experiment (outside the product)

Run: `runs/2026-10-11_dynamic_checklist/`. Criteria: `experiments/dynamic_checklist.yaml` (fixed before the run). Prompt `dynamic-checklist-v1`, model `gemini-3.5-flash-lite` via router (Groq exhausted, no fallback), one request per game (+1 JSON retry). Quote check >= 80% in a sent fragment; page = location of the quote in the PDF text layer. Quality is NOT assessed here.

| game | fragments | request tokens (est.) | options returned / kept | steps returned / kept | demoted to general | steps conditional | tokens prompt+completion |
|---|---|---|---|---|---|---|---|
| Catan | 12 | 5781 | 1 / 1 | 12 / 12 | 0 | 1 | 3566+1210 |
| Dominion | 10 | 5485 | 1 / 1 | 8 / 8 | 0 | 2 | 3241+895 |
| Pandemic | 10 | 5167 | 2 / 2 | 18 / 18 | 0 | 6 | 5767+4361 |
| Carcassonne | 7 | 4886 | 0 / 0 | 7 / 7 | 0 | 0 | 2638+657 |
| Wingspan | 8 | 5677 | 1 / 1 | 12 / 12 | 0 | 2 | 3419+1298 |
| Scythe | 14 | 5941 | 1 / 1 | 17 / 17 | 0 | 0 | 3659+1472 |
| UNO Colors | 8 | 5679 | 0 / 0 | 6 / 6 | 0 | 0 | 3299+696 |

Total tokens: prompt 25589, completion 10589, sum 36178 (cap 150000).

## Catan

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

| id | label_uk | kind | values | page | quote |
|---|---|---|---|---|---|
| players | Кількість гравців | players | 3=3 гравці, 4=4 гравці | 3 | If you are playing a 3-player game, nobody plays the red position indicated on the starting map. |

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Зберіть рамку і викладіть на стіл гекси місцевості згідно з початковою розстановкою для новачків. | 2 |  | Lay out the map as specified in Illustration A (or on the back of this booklet). |
| 2 | Розкладіть круглі жетони з номерами на відповідні гекси місцевості. | 2 |  | place the circular number tokens on top of the designated terrain hexes. |
| 3 | Поставте розбійника на пустелю. | 12 |  | Place the robber in the desert. |
| 4 | Сортуйте карти ресурсів за 5 стопками лицьовою стороною вгору біля ігрового поля. | 12 |  | Sort the resource cards into 5 stacks and place them face up beside the board. |
| 5 | Перетасуйте карти розвитку та покладіть їх сорочкою вгору поруч із ресурсами. | 12 |  | Shuffle the development cards and place them face down beside the resource cards. |
| 6 | Покладіть дві спеціальні карти та кубики поруч із ігровим полем. | 12 |  | Place the 2 special cards and the dice beside the board. |
| 7 | Кожен гравець обирає колір і бере відповідні фішки: 5 поселень, 4 міста, 15 доро́г та картку вартості будівництва. | 3 |  | Select a color and take your 5 settlements, 4 cities, and 15 roads |
| 8 | У грі на трьох ніхто не грає за червону позицію на початковій мапі. | 3 | {'players': '3'} | If you are playing a 3-player game, nobody plays the red position indicated on the starting map. |
| 9 | У першому раунді фази налаштування гравці по черзі будують по одному поселенню та одній дорозі. | 12 |  | Each player builds 1 road and 1 settlement per round. |
| 10 | У другому раунді фази налаштування гравець, який ходив останнім у першому раунді, будує друге поселення та дорогу, а інші гравці продовжують проти годинникової стрілки. | 12 |  | Once all players have built their first settlement, the player who went last in the first round begins round two: he builds his second settlement and its adjacent road. |
| 11 | Одразу після побудови другого поселення візьміть по картці ресурсу за кожен сусідній гекс місцевості. | 12 |  | Each player receives his starting resources immediately after building his second settlement |
| 12 | Гравець, який останнім ставив друге поселення, починає гру, кидаючи обидва кубики для виробництва ресурсів. | 12 |  | The starting player (the last to place his second settlement) begins the game: He rolls both dice for resource production. |

### Render for two combinations

A = {'players': '3'} (12 steps); B = {'players': '4'} (11 steps).

Only in A: У грі на трьох ніхто не грає за червону позицію на початковій мапі.

Only in B: -

### Verifier table: sample of 10 steps (seed 20261011)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| У грі на трьох ніхто не грає за червону позицію на початковій мапі. | 3 | {'players': '3'} | If you are playing a 3-player game, nobody plays the red position indicated on the starting map. | | |
| Покладіть дві спеціальні карти та кубики поруч із ігровим полем. | 12 |  | Place the 2 special cards and the dice beside the board. | | |
| Гравець, який останнім ставив друге поселення, починає гру, кидаючи обидва кубики для виробництва ресурсів. | 12 |  | The starting player (the last to place his second settlement) begins the game: He rolls both dice for resource production. | | |
| Одразу після побудови другого поселення візьміть по картці ресурсу за кожен сусідній гекс місцевості. | 12 |  | Each player receives his starting resources immediately after building his second settlement | | |
| Перетасуйте карти розвитку та покладіть їх сорочкою вгору поруч із ресурсами. | 12 |  | Shuffle the development cards and place them face down beside the resource cards. | | |
| Зберіть рамку і викладіть на стіл гекси місцевості згідно з початковою розстановкою для новачків. | 2 |  | Lay out the map as specified in Illustration A (or on the back of this booklet). | | |
| Кожен гравець обирає колір і бере відповідні фішки: 5 поселень, 4 міста, 15 доро́г та картку вартості будівництва. | 3 |  | Select a color and take your 5 settlements, 4 cities, and 15 roads | | |
| Поставте розбійника на пустелю. | 12 |  | Place the robber in the desert. | | |
| Сортуйте карти ресурсів за 5 стопками лицьовою стороною вгору біля ігрового поля. | 12 |  | Sort the resource cards into 5 stacks and place them face up beside the board. | | |
| У першому раунді фази налаштування гравці по черзі будують по одному поселенню та одній дорозі. | 12 |  | Each player builds 1 road and 1 settlement per round. | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|
| players | Кількість гравців | 3, 4 | 3 | If you are playing a 3-player game, nobody plays the red position indicated on the starting map. | |

## Dominion

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

| id | label_uk | kind | values | page | quote |
|---|---|---|---|---|---|
| players | Кількість гравців | players | 2=2 гравці, 3_4=3 або 4 гравці | 14 | During set-up, place 12 Gardens in the Supply for a 3 or 4 player game and 8 in the Supply for a 2 player game. |

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Дістаньте картки з упаковок і розкладіть їх у лоток для карток. | 2 |  | Before the first game, remove the five sets of cards from their wrappings and place them in the card tray. |
| 2 | Викладіть у загальний запас картки скарбів, перемоги, проклять та карту смітника. | 4 |  | Place the Treasure cards, Victory cards, Curse cards, and the Trash card in every game |
| 3 | Покладіть 8 карт «Сади» до запасу. | 14 | {'players': '2'} | 8 in the Supply for a 2 player game. |
| 4 | Покладіть 12 карт «Сади» до запасу. | 14 | {'players': '3_4'} | place 12 Gardens in the Supply for a 3 or 4 player game |
| 5 | Кожен гравець бере свої стартові 10 карт: 7 мідних монет та 3 маєтки. | 9 |  | Shuffle your starting 10 cards (7 Coppers & 3 Estates) and place them face-down as your Deck. |
| 6 | Перемішайте свої стартові карти й покладіть їх сорочкою вгору як свою колоду. | 9 |  | Shuffle your starting 10 cards (7 Coppers & 3 Estates) and place them face-down as your Deck. |
| 7 | Візьміть верхні 5 карт із колоди як свою початкову руку. | 9 |  | Draw the top 5 cards as your starting hand. |
| 8 | Випадково визначте першого гравця. | 6 |  | Randomly determine the starting player. |

### Render for two combinations

A = {'players': '2'} (7 steps); B = {'players': '3_4'} (7 steps).

Only in A: Покладіть 8 карт «Сади» до запасу.

Only in B: Покладіть 12 карт «Сади» до запасу.

### Verifier table: sample of 10 steps (seed 20261011)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| Дістаньте картки з упаковок і розкладіть їх у лоток для карток. | 2 |  | Before the first game, remove the five sets of cards from their wrappings and place them in the card tray. | | |
| Перемішайте свої стартові карти й покладіть їх сорочкою вгору як свою колоду. | 9 |  | Shuffle your starting 10 cards (7 Coppers & 3 Estates) and place them face-down as your Deck. | | |
| Візьміть верхні 5 карт із колоди як свою початкову руку. | 9 |  | Draw the top 5 cards as your starting hand. | | |
| Покладіть 8 карт «Сади» до запасу. | 14 | {'players': '2'} | 8 in the Supply for a 2 player game. | | |
| Викладіть у загальний запас картки скарбів, перемоги, проклять та карту смітника. | 4 |  | Place the Treasure cards, Victory cards, Curse cards, and the Trash card in every game | | |
| Кожен гравець бере свої стартові 10 карт: 7 мідних монет та 3 маєтки. | 9 |  | Shuffle your starting 10 cards (7 Coppers & 3 Estates) and place them face-down as your Deck. | | |
| Випадково визначте першого гравця. | 6 |  | Randomly determine the starting player. | | |
| Покладіть 12 карт «Сади» до запасу. | 14 | {'players': '3_4'} | place 12 Gardens in the Supply for a 3 or 4 player game | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|
| players | Кількість гравців | 2, 3_4 | 14 | During set-up, place 12 Gardens in the Supply for a 3 or 4 player game and 8 in the Supply for a 2 player game. | |

## Pandemic

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

| id | label_uk | kind | values | page | quote |
|---|---|---|---|---|---|
| difficulty | Рівень складності | difficulty | introductory=Вступний, standard=Стандартний, heroic=Героїчний | 3 | Set the game’s difficulty level, by using either 4, 5, or 6 Epidemic cards, for an Introductory, Standard, or Heroic game. |
| players | Кількість гравців | players | 2=2 гравці, 3=3 гравці, 4=4 гравці | 2 | Give cards according to the number of players |

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Розкладіть ігрове поле на столі, щоб усім було зручно до нього дотягнутися. | 2 |  | Place the board within easy reach of all players. |
| 2 | Покладіть неподалік дослідницькі станції та кубики хвороб, розсортувавши їх за кольорами на чотири запаси. Розмістіть одну станцію в Атланті. | 2 |  | Put the 6 research stations and disease cubes nearby. Separate the cubes by color into 4 supply piles. Place 1 research station in Atlanta. |
| 3 | Встановіть маркер спалахів на нульову поділку треку спалахів. | 2 |  | Place the outbreaks marker on the “0” space of the Outbreaks Track. |
| 4 | Розмістіть чотири маркери ліків біля індикаторів знайдених ліків так, щоб було видно зображення колби. | 2 |  | Place the 4 cure markers, “vial” side up, near the Discovered Cure Indicators. |
| 5 | Випадково оберіть ролі для кожного гравця, візьміть відповідні картки та фішки кольорових пішаків і поставте їх в Атланті. Зайві ролі та фішки приберіть у коробку. | 2 |  | Take random Role cards. Place the matching colored pawns for these roles in Atlanta. Remove from the game the remaining Role cards and pawns. |
| 6 | Роздайте по 4 картки гравців на руки. | 2 | {'players': '2'} | 2-player game 4 |
| 7 | Роздайте по 3 картки гравців на руки. | 2 | {'players': '3'} | 3-player game 3 |
| 8 | Роздайте по 2 картки гравців на руки. | 2 | {'players': '4'} | 4-player game 2 |
| 9 | Відкладіть карти епідемій, а решту карт міст і подій ретельно перемішайте. | 2 |  | Take the Epidemic cards out the Player Deck and set them aside until Step 5. Shuffle the other Player cards (City and Event cards). |
| 10 | Встановіть маркер рівня зараження на першу поділку «2» треку зараження. | 3 |  | Place the infection rate marker on the left-most “2” space of the Infection Rate Track. |
| 11 | Перемішайте колоду карт зараження та відкрийте перші три карти: викладіть по 3 кубики відповідного кольору на кожне з названих міст. | 3 |  | Shuffle the Infection cards and flip over 3 of them. Put 3 disease cubes of the matching color on each of these cities. |
| 12 | Відкрийте ще три карти зараження й покладіть по 2 кубики відповідного кольору на кожне назване місто. | 3 |  | Flip over 3 more cards: put 2 disease cubes on each of these cities. |
| 13 | Відкрийте останню трійку карт зараження та додайте по 1 кубику на кожне з цих міст, після чого скиньте ці дев'ять карт у стопку скидання заражень. | 3 |  | Flip over 3 more cards: put 1 disease cube on each of these cities. Place these 9 cards face up on the Infection Discard Pile. |
| 14 | Візьміть 4 карти епідемій для вступної гри. | 3 | {'difficulty': 'introductory'} | Use 4 Epidemic cards for an Introductory game. |
| 15 | Візьміть 5 карт епідемій для стандартної гри. | 3 | {'difficulty': 'standard'} | Use 5 Epidemic cards for a Standard game. |
| 16 | Візьміть 6 карт епідемій для героїчної гри. | 3 | {'difficulty': 'heroic'} | Use 6 Epidemic cards for a Heroic game. |
| 17 | Розділіть залишок колоди гравців на стопки за кількістю використаних карт епідемій, покладіть по одній карті епідемії до кожної стопки й сформуйте загальну колоду гравців. | 3 |  | Divide the remaining player cards into face down piles, as equal in size as you can, so that the number of piles matches the number of Epidemic cards you are using. Shuffle 1 Epidemic card into each pile, face down. Stack these piles to form the Player Deck |
| 18 | Подивіться на карти міст на руках: гравець із найбільшим населенням на карті ходить першим. | 3 |  | The players look at the City cards they have in their hand. The player with the highest City population goes first. |

### Render for two combinations

A = {'difficulty': 'introductory', 'players': '2'} (14 steps); B = {'difficulty': 'heroic', 'players': '4'} (14 steps).

Only in A: Роздайте по 4 картки гравців на руки. / Візьміть 4 карти епідемій для вступної гри.

Only in B: Роздайте по 2 картки гравців на руки. / Візьміть 6 карт епідемій для героїчної гри.

### Verifier table: sample of 10 steps (seed 20261011)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| Розкладіть ігрове поле на столі, щоб усім було зручно до нього дотягнутися. | 2 |  | Place the board within easy reach of all players. | | |
| Подивіться на карти міст на руках: гравець із найбільшим населенням на карті ходить першим. | 3 |  | The players look at the City cards they have in their hand. The player with the highest City population goes first. | | |
| Роздайте по 2 картки гравців на руки. | 2 | {'players': '4'} | 4-player game 2 | | |
| Візьміть 5 карт епідемій для стандартної гри. | 3 | {'difficulty': 'standard'} | Use 5 Epidemic cards for a Standard game. | | |
| Розмістіть чотири маркери ліків біля індикаторів знайдених ліків так, щоб було видно зображення колби. | 2 |  | Place the 4 cure markers, “vial” side up, near the Discovered Cure Indicators. | | |
| Встановіть маркер спалахів на нульову поділку треку спалахів. | 2 |  | Place the outbreaks marker on the “0” space of the Outbreaks Track. | | |
| Візьміть 4 карти епідемій для вступної гри. | 3 | {'difficulty': 'introductory'} | Use 4 Epidemic cards for an Introductory game. | | |
| Роздайте по 4 картки гравців на руки. | 2 | {'players': '2'} | 2-player game 4 | | |
| Візьміть 6 карт епідемій для героїчної гри. | 3 | {'difficulty': 'heroic'} | Use 6 Epidemic cards for a Heroic game. | | |
| Випадково оберіть ролі для кожного гравця, візьміть відповідні картки та фішки кольорових пішаків і поставте їх в Атланті. Зайві ролі та фішки приберіть у коробку. | 2 |  | Take random Role cards. Place the matching colored pawns for these roles in Atlanta. Remove from the game the remaining Role cards and pawns. | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|
| difficulty | Рівень складності | introductory, standard, heroic | 3 | Set the game’s difficulty level, by using either 4, 5, or 6 Epidemic cards, for an Introductory, Standard, or Heroic game. | |
| players | Кількість гравців | 2, 3, 4 | 2 | Give cards according to the number of players | |

## Carcassonne

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

(none: `options: []`)

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Покладіть стартовий тайл із темною зворотній стороною посеред столу. | 2 |  | Place the start tile (the one with a dark back) in the middle of the table. |
| 2 | Перемішайте решту тайлів і сформуйте з них стопки обличчям донизу, доступні всім гравцям. | 2 |  | Shuffle the remaining tiles and set them as different facedown stacks that are easily accessible to all players. |
| 3 | Розмістіть трек для підрахунку очок збоку від ігрової поверхні. | 2 |  | Then comes the scoreboard, which you set to the side of your playing surface (table, floor, etc.). |
| 4 | Роздайте кожному гравцю по 7 міплів обраного кольору для особистого запасу. | 2 |  | Start by distributing 7 meeples of the color of their choice to each player |
| 5 | Поставте ще один міпл свого кольору на нульову позначку треку очок. | 2 |  | Then, each of you takes the remaining meeple in their color and sets it on space 0 of the scoreboard. |
| 6 | Приберіть у коробку всі зайві міпли та абатів, якщо це ваша перша гра. | 2 |  | Return to the box any unused meeples and, for your first game, the abbots. |
| 7 | Визначте першого гравця, наприклад, наймолодшого за віком. | 2 |  | Determine a first player (for example, the youngest). |

### Render for two combinations

No options: one checklist for all.

### Verifier table: sample of 10 steps (seed 20261011)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| Покладіть стартовий тайл із темною зворотній стороною посеред столу. | 2 |  | Place the start tile (the one with a dark back) in the middle of the table. | | |
| Перемішайте решту тайлів і сформуйте з них стопки обличчям донизу, доступні всім гравцям. | 2 |  | Shuffle the remaining tiles and set them as different facedown stacks that are easily accessible to all players. | | |
| Розмістіть трек для підрахунку очок збоку від ігрової поверхні. | 2 |  | Then comes the scoreboard, which you set to the side of your playing surface (table, floor, etc.). | | |
| Роздайте кожному гравцю по 7 міплів обраного кольору для особистого запасу. | 2 |  | Start by distributing 7 meeples of the color of their choice to each player | | |
| Поставте ще один міпл свого кольору на нульову позначку треку очок. | 2 |  | Then, each of you takes the remaining meeple in their color and sets it on space 0 of the scoreboard. | | |
| Приберіть у коробку всі зайві міпли та абатів, якщо це ваша перша гра. | 2 |  | Return to the box any unused meeples and, for your first game, the abbots. | | |
| Визначте першого гравця, наприклад, наймолодшого за віком. | 2 |  | Determine a first player (for example, the youngest). | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|

## Wingspan

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

| id | label_uk | kind | values | page | quote |
|---|---|---|---|---|---|
| goal_board_side | Сторона планшета цілей | mode | green=Зелена (змагальна), blue=Синя (менш змагальна) | 2 | Choose which type of goals you will play with, and place the goal board on the table with that side facing up: |

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Перемішайте картки птахів у колоду та покладіть її поруч із лотком для птахів. | 2 |  | Shuffle the bird cards into a deck. Place it next to the bird tray |
| 2 | Викладіть три відкриті картки птахів у лоток. | 2 |  | populate the tray with 3 face-up bird cards. |
| 3 | Складіть усі жетони їжі та яєць у загальний запас на столі. | 2 |  | Place all food and egg tokens in the supply. |
| 4 | Киньте кубики їжі в годівницю-вежу. | 2 |  | Toss the food dice into the birdfeeder dice tower. |
| 5 | Покладіть планшет цілей на стіл зеленим боком із призовими місцями для змагального режиму. | 2 | {'goal_board_side': 'green'} | Green: For a game with more direct competition for goals, choose the side that has 1st, 2nd, and 3rd place for each goal. |
| 6 | Покладіть планшет цілей на стіл синім боком для менш змагальної гри. | 2 | {'goal_board_side': 'blue'} | Blue: For a game with less direct competition between players, choose the side that awards 1 point for each targeted item. |
| 7 | Перемішайте тайли цілей та випадково викладіть по одному на чотири порожні поля планшета. | 2 |  | Shuffle the goal tiles without looking at them (they’re double-sided). Place 1 goal tile (random side up) on each of the four blank spaces on the goal board. |
| 8 | Перемішайте картки бонусів у колоду та покладіть її на стіл. | 2 |  | Shuffle the bonus cards into a deck and place it on the table. |
| 9 | Роздайте кожному гравцю планшет, 8 кубиків дій одного кольору, 2 випадкові бонусні картки, 5 карток птахів та по одному жетону кожного виду їжі. | 2 |  | Each player receives: • 1 player mat • 8 action cubes of one color • 2 random bonus cards • 5 random bird cards • 5 food tokens (1 of each type: , , , , ) |
| 10 | Залиште собі до 5 карток птахів, а зайві скиньте. За кожну залишену картку птаха скиньте по одному жетону їжі. | 2 |  | Keep up to 5 bird cards and discard the others. For each bird card you keep, you must discard 1 food token. |
| 11 | Оберіть одну бонусну картку для збереження, а другу скиньте. | 2 |  | Choose 1 bonus card to keep, and discard the other. |
| 12 | Випадково визначте першого гравця та віддайте йому жетон першого гравця. | 2 |  | Randomly select the first player and give them the first-player token. |

### Render for two combinations

A = {'goal_board_side': 'green'} (11 steps); B = {'goal_board_side': 'blue'} (11 steps).

Only in A: Покладіть планшет цілей на стіл зеленим боком із призовими місцями для змагального режиму.

Only in B: Покладіть планшет цілей на стіл синім боком для менш змагальної гри.

### Verifier table: sample of 10 steps (seed 20261011)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| Покладіть планшет цілей на стіл зеленим боком із призовими місцями для змагального режиму. | 2 | {'goal_board_side': 'green'} | Green: For a game with more direct competition for goals, choose the side that has 1st, 2nd, and 3rd place for each goal. | | |
| Киньте кубики їжі в годівницю-вежу. | 2 |  | Toss the food dice into the birdfeeder dice tower. | | |
| Покладіть планшет цілей на стіл синім боком для менш змагальної гри. | 2 | {'goal_board_side': 'blue'} | Blue: For a game with less direct competition between players, choose the side that awards 1 point for each targeted item. | | |
| Роздайте кожному гравцю планшет, 8 кубиків дій одного кольору, 2 випадкові бонусні картки, 5 карток птахів та по одному жетону кожного виду їжі. | 2 |  | Each player receives: • 1 player mat • 8 action cubes of one color • 2 random bonus cards • 5 random bird cards • 5 food tokens (1 of each type: , , , , ) | | |
| Викладіть три відкриті картки птахів у лоток. | 2 |  | populate the tray with 3 face-up bird cards. | | |
| Залиште собі до 5 карток птахів, а зайві скиньте. За кожну залишену картку птаха скиньте по одному жетону їжі. | 2 |  | Keep up to 5 bird cards and discard the others. For each bird card you keep, you must discard 1 food token. | | |
| Перемішайте картки бонусів у колоду та покладіть її на стіл. | 2 |  | Shuffle the bonus cards into a deck and place it on the table. | | |
| Оберіть одну бонусну картку для збереження, а другу скиньте. | 2 |  | Choose 1 bonus card to keep, and discard the other. | | |
| Перемішайте картки птахів у колоду та покладіть її поруч із лотком для птахів. | 2 |  | Shuffle the bird cards into a deck. Place it next to the bird tray | | |
| Перемішайте тайли цілей та випадково викладіть по одному на чотири порожні поля планшета. | 2 |  | Shuffle the goal tiles without looking at them (they’re double-sided). Place 1 goal tile (random side up) on each of the four blank spaces on the goal board. | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|
| goal_board_side | Сторона планшета цілей | green, blue | 2 | Choose which type of goals you will play with, and place the goal board on the table with that side facing up: | |

## Scythe

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

| id | label_uk | kind | values | page | quote |
|---|---|---|---|---|---|
| players | Кількість гравців | players | 1=1 гравець, 5=5 гравців | 1 | 1-5 PLAYERS |

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Покладіть жетони зіткнень на всі території зі спеціальним позначенням компаса. | 6 |  | Place 1 encounter token on each territory marked with an encounter symbol on the board (11 total tokens). |
| 2 | Перемішайте колоду карт завдань та викладіть її на ігрове поле. | 6 |  | Shuffle the objective cards and put them on the board. |
| 3 | Перемішайте карти зіткнень і покладіть їх на поле. | 6 |  | Shuffle the encounter cards and put them on the board. |
| 4 | Сформуйте загальний запас з ресурсів, монет та жетони множення поруч із полем. | 6 |  | Place the resource tokens (wood, oil, food, and metal), coins, and multiplier tokens in a supply area next to the board. |
| 5 | Перемішайте бойові карти та розмістіть їх на полі. | 6 |  | Shuffle the combat cards and put them on the board. |
| 6 | Випадково виберіть стільки карт Фабрики, скільки гравців плюс один, і покладіть їх долілиць на поле. | 6 |  | Shuffle the Factory cards and randomly select X cards face-down, where X is the number of players plus 1. |
| 7 | Виберіть один тайл бонусу будівництва та покладіть його біля треку популярності. | 6 |  | Randomly select one of the structure bonus tiles and place it face-up at the bottom of the Popularity Track. |
| 8 | Роздайте кожному гравцю по планшету фракції та планшету гравця, розсадивши їх за правильним порядку. | 6 |  | Randomly shuffle the Faction Mats and Player Mats, then deal 1 of each to each player. |
| 9 | Розмістіть маркер сили на відповідному рівні треку сили. | 7 |  | Place your power token ( ) on the indicated level of the Power Track (on the game board). |
| 10 | Візьміть кількість бойових карт, вказану на вашому планшеті. | 7 |  | Draw the indicated number of combat cards. |
| 11 | Поставте маркер популярності на позначку треку, вказану на планшеті. | 7 |  | Place your popularity token (heart) on the indicated level of the Popularity Track on the game board. |
| 12 | Візьміть карти завдань згідно з планшетом. | 7 |  | Draw the indicated number of objective cards. |
| 13 | Отримайте стартові монети на свій планшет фракції. | 7 |  | Gain the indicated amount of coins and place them on your Faction Mat. |
| 14 | Поставте фігурку вашого персонажа на домашню базу. | 7 |  | Place your character (miniature with the person & animal) on your faction’s home base. |
| 15 | Розмістіть по одному робітнику на сусідніх з базою територіях. | 7 |  | Place 1 worker on each of the territories connected to your home base by land (a total of 2 workers). |
| 16 | Розкладіть шість кубиків технологій на зелені клітинки планшета гравця. | 8 |  | Put 6 technology cubes on your Player Mat on the green boxes that have a black square in the bottom right corner. |
| 17 | Визначте першого гравця за найменшим номером на планшеті. | 8 |  | The player with the lowest number in the label on their Player Mat will go first. |

### Render for two combinations

A = {'players': '1'} (17 steps); B = {'players': '5'} (17 steps).

Only in A: -

Only in B: -

### Verifier table: sample of 10 steps (seed 20261011)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| Поставте маркер популярності на позначку треку, вказану на планшеті. | 7 |  | Place your popularity token (heart) on the indicated level of the Popularity Track on the game board. | | |
| Визначте першого гравця за найменшим номером на планшеті. | 8 |  | The player with the lowest number in the label on their Player Mat will go first. | | |
| Випадково виберіть стільки карт Фабрики, скільки гравців плюс один, і покладіть їх долілиць на поле. | 6 |  | Shuffle the Factory cards and randomly select X cards face-down, where X is the number of players plus 1. | | |
| Перемішайте бойові карти та розмістіть їх на полі. | 6 |  | Shuffle the combat cards and put them on the board. | | |
| Розмістіть по одному робітнику на сусідніх з базою територіях. | 7 |  | Place 1 worker on each of the territories connected to your home base by land (a total of 2 workers). | | |
| Роздайте кожному гравцю по планшету фракції та планшету гравця, розсадивши їх за правильним порядку. | 6 |  | Randomly shuffle the Faction Mats and Player Mats, then deal 1 of each to each player. | | |
| Сформуйте загальний запас з ресурсів, монет та жетони множення поруч із полем. | 6 |  | Place the resource tokens (wood, oil, food, and metal), coins, and multiplier tokens in a supply area next to the board. | | |
| Розкладіть шість кубиків технологій на зелені клітинки планшета гравця. | 8 |  | Put 6 technology cubes on your Player Mat on the green boxes that have a black square in the bottom right corner. | | |
| Покладіть жетони зіткнень на всі території зі спеціальним позначенням компаса. | 6 |  | Place 1 encounter token on each territory marked with an encounter symbol on the board (11 total tokens). | | |
| Перемішайте колоду карт завдань та викладіть її на ігрове поле. | 6 |  | Shuffle the objective cards and put them on the board. | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|
| players | Кількість гравців | 1, 5 | 1 | 1-5 PLAYERS | |

## UNO Colors

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

(none: `options: []`)

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Вставте чотири кольорові картки живлення у пластикові підставки та розмістіть їх біля ігрової зони. | 1 |  | 1. Вставте 4 кольорові картки живлення у відповідні підставки для пластикових карт і покладіть їх біля ігрового майданчика. |
| 2 | Кожен гравець витягує одну карту; той, хто витягне найбільше число, стає дилером (карти із символами рахуються за нуль). | 1 |  | Кожен гравець витягує карту; гравець, який бере найбільшу кількість угод (зараховуйте будь -яку карту з символом як нуль). |
| 3 | Роздайте кожному гравцеві по 7 карт. | 1 |  | Дилер відхиляє та роздає кожному гравцеві 7 карт. |
| 4 | Складіть решту колоди лицьовою стороною вниз, щоб утворити стопку для добору. | 1 |  | Помістіть залишок колоди лицьовою стороною вниз, щоб сформувати DRAWpile. |
| 5 | Переверніть верхню карту стопки добору, щоб розпочати стопку скидання. | 1 |  | Верхня картка DRAWpile перевертається, щоб почати купу DISCARD. |
| 6 | Гравець ліворуч від дилера починає гру. | 1 |  | Людина зліва від дилера починає грати. |

### Render for two combinations

No options: one checklist for all.

### Verifier table: sample of 10 steps (seed 20261011)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| Переверніть верхню карту стопки добору, щоб розпочати стопку скидання. | 1 |  | Верхня картка DRAWpile перевертається, щоб почати купу DISCARD. | | |
| Кожен гравець витягує одну карту; той, хто витягне найбільше число, стає дилером (карти із символами рахуються за нуль). | 1 |  | Кожен гравець витягує карту; гравець, який бере найбільшу кількість угод (зараховуйте будь -яку карту з символом як нуль). | | |
| Вставте чотири кольорові картки живлення у пластикові підставки та розмістіть їх біля ігрової зони. | 1 |  | 1. Вставте 4 кольорові картки живлення у відповідні підставки для пластикових карт і покладіть їх біля ігрового майданчика. | | |
| Роздайте кожному гравцеві по 7 карт. | 1 |  | Дилер відхиляє та роздає кожному гравцеві 7 карт. | | |
| Складіть решту колоди лицьовою стороною вниз, щоб утворити стопку для добору. | 1 |  | Помістіть залишок колоди лицьовою стороною вниз, щоб сформувати DRAWpile. | | |
| Гравець ліворуч від дилера починає гру. | 1 |  | Людина зліва від дилера починає грати. | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|
