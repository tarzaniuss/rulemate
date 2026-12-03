# Dynamic setup checklist experiment (outside the product)

Run: `runs/2026-10-11_dynamic_checklist_v2/`. Criteria: `experiments/dynamic_checklist.yaml` (fixed before the run). Prompt `dynamic-checklist-v2`, model `gemini-3.5-flash-lite` via router (Groq exhausted, no fallback), one request per game (+1 JSON retry). Options and conditional steps: normalized quote must be a substring of the normalized text of the cited PDF page; other steps >= 80% in a sent fragment; page = location of the quote in the PDF text layer. Quality is NOT assessed here.

| game | fragments | request tokens (est.) | options returned / kept | steps returned / kept | demoted to general | steps conditional | tokens prompt+completion |
|---|---|---|---|---|---|---|---|
| Catan | 8 | 5796 | 2 / 2 | 12 / 12 | 0 | 5 | 2990+1374 |
| Dominion | 8 | 5898 | 1 / 1 | 6 / 6 | 0 | 2 | 3058+747 |
| Pandemic | 8 | 5852 | 2 / 1 | 15 / 12 | 0 | 3 | 2968+1711 |
| Carcassonne | 7 | 5856 | 0 / 0 | 7 / 7 | 0 | 0 | 3002+538 |
| Wingspan | 7 | 5921 | 3 / 3 | 15 / 15 | 0 | 10 | 3088+1843 |
| Scythe | 10 | 5904 | 1 / 0 | 14 / 14 | 1 | 0 | 3034+1432 |
| UNO Colors | 5 | 5727 | 1 / 0 | 6 / 6 | 1 | 0 | 2747+852 |

Total tokens: prompt 20887, completion 8497, sum 29384 (cap 150000).

## Catan

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

| id | label_uk | kind | values | page | quote |
|---|---|---|---|---|---|
| layout | Розкладка гри | variant | beginner=Для початківців, experienced=Для досвідчених гравців | 4 | Unless you’re using the Starting Set-Up for Experienced Players, the oldest player goes first. |
| players | Кількість гравців | players | 3=3 гравці, 4=4 гравці | 3 | Note: If you are playing a 3-player game, nobody plays the red position indicated on the starting map. |

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Зберіть рамку мапи. | 2 |  | First, assemble the frame as shown. |
| 2 | Викладіть 19 гексів місцевості. | 2 |  | Second, create Catan by placing the 19 terrain hexes on the table—again as shown. |
| 3 | Розмістіть жетони з номерами на гексах. | 2 |  | Third, place the circular number tokens on top of the designated terrain hexes. |
| 4 | Поставте розбійника в пустелю. | 12 |  | Place the robber in the desert. |
| 5 | Складіть стопки карт ресурсів обличчям догори біля ігрового поля. | 12 |  | Sort the resource cards into 5 stacks and place them face up beside the board. |
| 6 | Перемішайте карти розвитку та покладіть їх сорочкою догори. | 12 |  | Shuffle the development cards Y and place them face down beside the resource cards. |
| 7 | Виберіть колір і візьміть відповідні фігурки та картку вартості будівництва. | 3 |  | Select a color and take your 5 settlements, 4 cities, and 15 roads (no more and no less!). |
| 8 | Ніхто не грає за червону позицію на початковій мапі. | 3 | {'players': '3'} | Note: If you are playing a 3-player game, nobody plays the red position indicated on the starting map. |
| 9 | Розмістіть по 2 дороги та 2 поселення на ігровому полі. | 3 | {'layout': 'beginner'} | Place your 2 roads and your 2 settlements on the game board. |
| 10 | Проведіть фазу встановлення: кожен гравець будує по 1 дорозі та 1 поселенню за два кола. | 12 | {'layout': 'experienced'} | The set-up phase has 2 rounds. Each player builds 1 road and 1 settlement per round. |
| 11 | Візьміть початкові карти ресурсів за поселення біля гексів із білими зірочками. | 3 | {'layout': 'beginner'} | You receive resources Y for each terrain hex around your starting settlement marked with a white star H |
| 12 | Найстарший гравець ходить першим. | 4 | {'layout': 'beginner'} | Unless you’re using the Starting Set-Up for Experienced Players, the oldest player goes first. |

### Render for two combinations

A = {'layout': 'beginner', 'players': '3'} (11 steps); B = {'layout': 'experienced', 'players': '4'} (8 steps).

Only in A: Ніхто не грає за червону позицію на початковій мапі. / Розмістіть по 2 дороги та 2 поселення на ігровому полі. / Візьміть початкові карти ресурсів за поселення біля гексів із білими зірочками. / Найстарший гравець ходить першим.

Only in B: Проведіть фазу встановлення: кожен гравець будує по 1 дорозі та 1 поселенню за два кола.

### Verifier table: sample of 10 steps (seed 20261012)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| Виберіть колір і візьміть відповідні фігурки та картку вартості будівництва. | 3 |  | Select a color and take your 5 settlements, 4 cities, and 15 roads (no more and no less!). | | |
| Зберіть рамку мапи. | 2 |  | First, assemble the frame as shown. | | |
| Візьміть початкові карти ресурсів за поселення біля гексів із білими зірочками. | 3 | {'layout': 'beginner'} | You receive resources Y for each terrain hex around your starting settlement marked with a white star H | | |
| Проведіть фазу встановлення: кожен гравець будує по 1 дорозі та 1 поселенню за два кола. | 12 | {'layout': 'experienced'} | The set-up phase has 2 rounds. Each player builds 1 road and 1 settlement per round. | | |
| Розмістіть по 2 дороги та 2 поселення на ігровому полі. | 3 | {'layout': 'beginner'} | Place your 2 roads and your 2 settlements on the game board. | | |
| Складіть стопки карт ресурсів обличчям догори біля ігрового поля. | 12 |  | Sort the resource cards into 5 stacks and place them face up beside the board. | | |
| Найстарший гравець ходить першим. | 4 | {'layout': 'beginner'} | Unless you’re using the Starting Set-Up for Experienced Players, the oldest player goes first. | | |
| Ніхто не грає за червону позицію на початковій мапі. | 3 | {'players': '3'} | Note: If you are playing a 3-player game, nobody plays the red position indicated on the starting map. | | |
| Викладіть 19 гексів місцевості. | 2 |  | Second, create Catan by placing the 19 terrain hexes on the table—again as shown. | | |
| Поставте розбійника в пустелю. | 12 |  | Place the robber in the desert. | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|
| layout | Розкладка гри | beginner, experienced | 4 | Unless you’re using the Starting Set-Up for Experienced Players, the oldest player goes first. | |
| players | Кількість гравців | 3, 4 | 3 | Note: If you are playing a 3-player game, nobody plays the red position indicated on the starting map. | |

## Dominion

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

| id | label_uk | kind | values | page | quote |
|---|---|---|---|---|---|
| players | Кількість гравців | players | 2=2 гравці, 3_4=3 або 4 гравці | 14 | During set-up, place 12 Gardens in the Supply for a 3 or 4 player game and 8 in the Supply for a 2 player game. |

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Розмістіть карти скарбів, перемоги, проклять та смітник. | 4 |  | Place the Treasure cards, Victory cards, Curse cards, and the Trash card in every game |
| 2 | Покладіть 8 карт «Сади» у запас для гри вдвох. | 14 | {'players': '2'} | During set-up, place 12 Gardens in the Supply for a 3 or 4 player game and 8 in the Supply for a 2 player game. |
| 3 | Покладіть 12 карт «Сади» у запас для гри на трьох або чотирьох гравців. | 14 | {'players': '3_4'} | During set-up, place 12 Gardens in the Supply for a 3 or 4 player game and 8 in the Supply for a 2 player game. |
| 4 | Підготуйте стартові колоди гравців: 7 мідних монет і 3 маєтки. | 9 |  | Shuffle your starting 10 cards (7 Coppers & 3 Estates) and place them face-down as your Deck. |
| 5 | Візьміть 5 карт із колоди як початкову руку. | 9 |  | Draw the top 5 cards as your starting hand. |
| 6 | Випадково визначте першого гравця. | 6 |  | Randomly determine the starting player. |

### Render for two combinations

A = {'players': '2'} (5 steps); B = {'players': '3_4'} (5 steps).

Only in A: Покладіть 8 карт «Сади» у запас для гри вдвох.

Only in B: Покладіть 12 карт «Сади» у запас для гри на трьох або чотирьох гравців.

### Verifier table: sample of 10 steps (seed 20261012)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| Розмістіть карти скарбів, перемоги, проклять та смітник. | 4 |  | Place the Treasure cards, Victory cards, Curse cards, and the Trash card in every game | | |
| Покладіть 8 карт «Сади» у запас для гри вдвох. | 14 | {'players': '2'} | During set-up, place 12 Gardens in the Supply for a 3 or 4 player game and 8 in the Supply for a 2 player game. | | |
| Візьміть 5 карт із колоди як початкову руку. | 9 |  | Draw the top 5 cards as your starting hand. | | |
| Покладіть 12 карт «Сади» у запас для гри на трьох або чотирьох гравців. | 14 | {'players': '3_4'} | During set-up, place 12 Gardens in the Supply for a 3 or 4 player game and 8 in the Supply for a 2 player game. | | |
| Випадково визначте першого гравця. | 6 |  | Randomly determine the starting player. | | |
| Підготуйте стартові колоди гравців: 7 мідних монет і 3 маєтки. | 9 |  | Shuffle your starting 10 cards (7 Coppers & 3 Estates) and place them face-down as your Deck. | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|
| players | Кількість гравців | 2, 3_4 | 14 | During set-up, place 12 Gardens in the Supply for a 3 or 4 player game and 8 in the Supply for a 2 player game. | |

## Pandemic

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

| id | label_uk | kind | values | page | quote |
|---|---|---|---|---|---|
| players | Кількість гравців | players | 2=2 гравці, 3=3 гравці, 4=4 гравці | 2 | Give cards according to the number of players: |

Dropped options: difficulty (no step bound to the option)

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Розмістіть ігрове поле на столі, щоб усім було зручно дотягнутися. | 2 |  | Place the board within easy reach of all players. |
| 2 | Покладіть кубики хвороб та наукові станції поруч, розділивши кубики за кольорами на 4 стоси. | 2 |  | Put the 6 research stations and disease cubes nearby. Separate the cubes by color into |
| 3 | Поставте 1 наукову станцію в Атланту. | 2 |  | Place 1 research station in Atlanta. |
| 4 | Покладіть маркер спалахів на нульову поділку треку спалахів, а маркери ліків розмістіть поруч із індикаторами ліків вірусу вгору. | 2 |  | Place the outbreaks marker on the “0” space of the Outbreaks Track. |
| 5 | Роздайте кожному гравцю випадкову карту ролі та відповідну фішку в Атланту, а решту ролей приберіть. | 2 |  | colored pawns for these roles in Atlanta. Remove from the |
| 6 | Роздайте по 4 карти гравцям для початкової руки. | 2 | {'players': '2'} | 2-player game 4 |
| 7 | Роздайте по 3 карти гравцям для початкової руки. | 2 | {'players': '3'} | 3-player game 3 |
| 8 | Роздайте по 2 карти гравцям для початкової руки. | 2 | {'players': '4'} | 4-player game 2 |
| 9 | Покладіть маркер рівня зараження на першу поділку «2» треку зараження. | 3 |  | Place the infection rate marker on the left-most “2” space of the |
| 10 | Перетасуйте карти зараження та відкрийте 9 з них, викладуючи кубики на міста: спочатку 3 карти по 3 кубики, потім 3 карти по 2 кубики, і ще 3 карти по 1 кубику. | 3 |  | Shuffle the Infection cards and flip over 3 of them. |
| 11 | Сформуйте колоду гравців: розділіть решту карт на стоси за кількістю епідемій, замішайте по 1 карті епідемії в кожен стос і складіть їх разом. | 3 |  | Divide the remaining player cards into face down piles, as equal in size as |
| 12 | Гравець, у якого на руках є карта міста з найбільшою кількістю населення, ходить першим. | 3 |  | The player with the highest City population goes first. |

Dropped steps (no verified quote): 3: Використайте 4 карти епідемій для початкового рівня.; Використайте 5 карт епідемій для стандартного рівня.; Використайте 6 карт епідемій для героїчного рівня.

### Render for two combinations

A = {'players': '2'} (10 steps); B = {'players': '4'} (10 steps).

Only in A: Роздайте по 4 карти гравцям для початкової руки.

Only in B: Роздайте по 2 карти гравцям для початкової руки.

### Verifier table: sample of 10 steps (seed 20261012)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| Перетасуйте карти зараження та відкрийте 9 з них, викладуючи кубики на міста: спочатку 3 карти по 3 кубики, потім 3 карти по 2 кубики, і ще 3 карти по 1 кубику. | 3 |  | Shuffle the Infection cards and flip over 3 of them. | | |
| Покладіть маркер рівня зараження на першу поділку «2» треку зараження. | 3 |  | Place the infection rate marker on the left-most “2” space of the | | |
| Роздайте по 4 карти гравцям для початкової руки. | 2 | {'players': '2'} | 2-player game 4 | | |
| Роздайте по 3 карти гравцям для початкової руки. | 2 | {'players': '3'} | 3-player game 3 | | |
| Покладіть кубики хвороб та наукові станції поруч, розділивши кубики за кольорами на 4 стоси. | 2 |  | Put the 6 research stations and disease cubes nearby. Separate the cubes by color into | | |
| Гравець, у якого на руках є карта міста з найбільшою кількістю населення, ходить першим. | 3 |  | The player with the highest City population goes first. | | |
| Роздайте кожному гравцю випадкову карту ролі та відповідну фішку в Атланту, а решту ролей приберіть. | 2 |  | colored pawns for these roles in Atlanta. Remove from the | | |
| Роздайте по 2 карти гравцям для початкової руки. | 2 | {'players': '4'} | 4-player game 2 | | |
| Розмістіть ігрове поле на столі, щоб усім було зручно дотягнутися. | 2 |  | Place the board within easy reach of all players. | | |
| Сформуйте колоду гравців: розділіть решту карт на стоси за кількістю епідемій, замішайте по 1 карті епідемії в кожен стос і складіть їх разом. | 3 |  | Divide the remaining player cards into face down piles, as equal in size as | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|
| players | Кількість гравців | 2, 3, 4 | 2 | Give cards according to the number of players: | |

## Carcassonne

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

(none: `options: []`)

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Покладіть початковий тайл із темною зворотною стороною посеред столу. | 2 |  | Place the start tile (the one with a dark back) in the middle of the table. |
| 2 | Перемішайте решту тайлів і сформуйте з них кілька стосів сорочкою догори, доступних усім гравцям. | 2 |  | Shuffle the remaining tiles and set them as different facedown stacks that are easily accessible to all players. |
| 3 | Покладіть планшет для підрахунку очок збоку від ігрової поверхні. | 2 |  | Then comes the scoreboard, which you set to the side of your playing surface (table, floor, etc.). |
| 4 | Роздайте кожному гравцю по 7 міплів обраного кольору для особистого запасу. | 2 |  | Start by distributing 7 meeples of the color of their choice to each player |
| 5 | Поставте по одному додатковому міплу кожного гравця на нульову поділку треку очок. | 2 |  | Then, each of you takes the remaining meeple in their color and sets it on space 0 of the scoreboard. |
| 6 | Приберіть у коробку зайві міпли та абатів для першої партії. | 2 |  | Return to the box any unused meeples and, for your first game, the abbots. |
| 7 | Визначте першого гравця, наприклад, наймолодшого. | 2 |  | Determine a first player (for example, the youngest). |

### Render for two combinations

No options: one checklist for all.

### Verifier table: sample of 10 steps (seed 20261012)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| Визначте першого гравця, наприклад, наймолодшого. | 2 |  | Determine a first player (for example, the youngest). | | |
| Покладіть планшет для підрахунку очок збоку від ігрової поверхні. | 2 |  | Then comes the scoreboard, which you set to the side of your playing surface (table, floor, etc.). | | |
| Поставте по одному додатковому міплу кожного гравця на нульову поділку треку очок. | 2 |  | Then, each of you takes the remaining meeple in their color and sets it on space 0 of the scoreboard. | | |
| Роздайте кожному гравцю по 7 міплів обраного кольору для особистого запасу. | 2 |  | Start by distributing 7 meeples of the color of their choice to each player | | |
| Приберіть у коробку зайві міпли та абатів для першої партії. | 2 |  | Return to the box any unused meeples and, for your first game, the abbots. | | |
| Покладіть початковий тайл із темною зворотною стороною посеред столу. | 2 |  | Place the start tile (the one with a dark back) in the middle of the table. | | |
| Перемішайте решту тайлів і сформуйте з них кілька стосів сорочкою догори, доступних усім гравцям. | 2 |  | Shuffle the remaining tiles and set them as different facedown stacks that are easily accessible to all players. | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|

## Wingspan

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

| id | label_uk | kind | values | page | quote |
|---|---|---|---|---|---|
| mode | Режим гри | mode | normal=Звичайний, automa=Проти автоми | 2 | When playing against the Automa, we recommend that you use |
| goal_side | Сторона планшета цілей | variant | green=Зелена (змагальна), blue=Синя | 2 | i. Green: For a game with more direct competition for goals, |
| difficulty | Складність автоми | difficulty | eaglet=Пташеня, normal=Нормальна, expert=Експерт | 4 | Eagle:	4	points (Normal) |

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Перемішайте колоду карт птахів і викладіть 3 відкриті карти біля лотка для птахів. | 2 |  | Shuffle the bird cards into a deck. Place it next to |
| 2 | Розмістіть усі жетони їжі та яєць у загальному запасі. | 2 |  | Place all food and egg tokens in the supply. |
| 3 | Киньте кубики їжі в бакомат-годівницю. | 2 |  | Toss the food dice into the birdfeeder dice tower. |
| 4 | Покладіть планшет цілей на стіл зеленою стороною догори. | 2 | {'goal_side': 'green'} | i. Green: For a game with more direct competition for goals, |
| 5 | Покладіть планшет цілей на стіл синьою стороною догори. | 2 | {'goal_side': 'blue'} | ii. Blue: For a game with less direct competition between |
| 6 | Випадково викладіть 4 тайли цілей на планшет цілей. | 2 |  | Shuffle the goal tiles without looking at them (they’re |
| 7 | Перемішайте бонусні карти та покладіть колоду на стіл. | 2 |  | Shuffle the bonus cards into a deck and place it |
| 8 | Роздайте кожному гравцеві планшет, 8 кубиків дій, 2 бонусні карти, 5 карт птахів та по 1 жетону кожного виду їжі. | 2 | {'mode': 'normal'} | Give each player a player mat, 8 action cubes of one color, |
| 9 | Скиньте зайві карти птахів і їжу, а також оберіть 1 бонусну карту для залишення. | 2 | {'mode': 'normal'} | Discard 1 food token per bird card you wish to keep. Discard |
| 10 | Виберіть першого гравця та передайте йому жетон першого гравця. | 2 | {'mode': 'normal'} | Choose a first player and give them the first-player token. |
| 11 | Дайте автомі 8 кубиків дій одного кольору. | 2 | {'mode': 'automa'} | Give the Automa 8 action cubes of one color. |
| 12 | Поверніть карту експертного рівня Automubon Society до коробки. | 2 | {'difficulty': 'eaglet'} | If you will not be using the expert level Automa card, Automubon Society, return it |
| 13 | Додайте карту Automubon Society до колоди автоми. | 4 | {'difficulty': 'expert'} | Additionally, you may add the Automubon Society card to the |
| 14 | Перемішайте карти автоми та покладіть їх сорочкою донизу як колоду автоми. | 2 | {'mode': 'automa'} | Shuffle the Automa cards and place them face-down |
| 15 | Покладіть карту трекера раундів зліва від колоди автоми. | 2 | {'mode': 'automa'} | Place the Current Round Tracker card to the left of it, oriented so |

### Render for two combinations

A = {'mode': 'normal', 'goal_side': 'green', 'difficulty': 'eaglet'} (10 steps); B = {'mode': 'automa', 'goal_side': 'blue', 'difficulty': 'expert'} (10 steps).

Only in A: Покладіть планшет цілей на стіл зеленою стороною догори. / Роздайте кожному гравцеві планшет, 8 кубиків дій, 2 бонусні карти, 5 карт птахів та по 1 жетону кожного виду їжі. / Скиньте зайві карти птахів і їжу, а також оберіть 1 бонусну карту для залишення. / Виберіть першого гравця та передайте йому жетон першого гравця. / Поверніть карту експертного рівня Automubon Society до коробки.

Only in B: Покладіть планшет цілей на стіл синьою стороною догори. / Дайте автомі 8 кубиків дій одного кольору. / Додайте карту Automubon Society до колоди автоми. / Перемішайте карти автоми та покладіть їх сорочкою донизу як колоду автоми. / Покладіть карту трекера раундів зліва від колоди автоми.

### Verifier table: sample of 10 steps (seed 20261012)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| Поверніть карту експертного рівня Automubon Society до коробки. | 2 | {'difficulty': 'eaglet'} | If you will not be using the expert level Automa card, Automubon Society, return it | | |
| Покладіть карту трекера раундів зліва від колоди автоми. | 2 | {'mode': 'automa'} | Place the Current Round Tracker card to the left of it, oriented so | | |
| Розмістіть усі жетони їжі та яєць у загальному запасі. | 2 |  | Place all food and egg tokens in the supply. | | |
| Додайте карту Automubon Society до колоди автоми. | 4 | {'difficulty': 'expert'} | Additionally, you may add the Automubon Society card to the | | |
| Перемішайте бонусні карти та покладіть колоду на стіл. | 2 |  | Shuffle the bonus cards into a deck and place it | | |
| Роздайте кожному гравцеві планшет, 8 кубиків дій, 2 бонусні карти, 5 карт птахів та по 1 жетону кожного виду їжі. | 2 | {'mode': 'normal'} | Give each player a player mat, 8 action cubes of one color, | | |
| Скиньте зайві карти птахів і їжу, а також оберіть 1 бонусну карту для залишення. | 2 | {'mode': 'normal'} | Discard 1 food token per bird card you wish to keep. Discard | | |
| Випадково викладіть 4 тайли цілей на планшет цілей. | 2 |  | Shuffle the goal tiles without looking at them (they’re | | |
| Перемішайте колоду карт птахів і викладіть 3 відкриті карти біля лотка для птахів. | 2 |  | Shuffle the bird cards into a deck. Place it next to | | |
| Киньте кубики їжі в бакомат-годівницю. | 2 |  | Toss the food dice into the birdfeeder dice tower. | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|
| mode | Режим гри | normal, automa | 2 | When playing against the Automa, we recommend that you use | |
| goal_side | Сторона планшета цілей | green, blue | 2 | i. Green: For a game with more direct competition for goals, | |
| difficulty | Складність автоми | eaglet, normal, expert | 4 | Eagle:	4	points (Normal) | |

## Scythe

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

(none: `options: []`)

Dropped options: players (fewer than 2 values)

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Розмістіть жетони пригод на кожній території зі спеціальним символом. | 6 |  | Place 1 encounter token on each territory marked with an encounter symbol on the board (11 total tokens). |
| 2 | Перемішайте картки цілей та покладіть їх на ігрове поле. | 6 |  | Shuffle the objective cards and put them on the board. |
| 3 | Перемішайте картки пригод та покладіть їх на поле. | 6 |  | Shuffle the encounter cards and put them on the board. |
| 4 | Викладіть жетони ресурсів, монети та жетони множників у загальний запас біля поля. | 6 |  | Place the resource tokens (wood, oil, food, and metal), coins, and multiplier tokens in a supply area next to the board. |
| 5 | Перемішайте картки бою та розмістіть їх колодою на полі. | 6 |  | Shuffle the combat cards and put them on the board. |
| 6 | Випадково виберіть кількість карток Фабрики, що дорівнює кількості гравців плюс один, і покладіть їх сорочкою вгору. | 6 |  (demoted from {'players': 'other'}) | Shuffle the Factory cards and randomly select X cards face-down, where X is the number of players plus 1. |
| 7 | Виберіть випадковий бонусний тайл споруд і покладіть його внизу треку популярності. | 6 |  | Randomly select one of the structure bonus tiles and place it face-up at the bottom of the Popularity Track. |
| 8 | Випадково роздайте кожному гравцю по планшету нації та планшет гравця. | 6 |  | Randomly shuffle the Faction Mats and Player Mats, then deal 1 of each to each player. |
| 9 | Розмістіть жетони нації на треку сили та візьміть вказану кількість карток бою. | 7 |  | Place your power token ( ) on the indicated level of the Power Track (on the game board). |
| 10 | Розмістіть жетон популярності на треку та візьміть картки цілей і монети згідно з планшетом гравця. | 7 |  | Place your popularity token (heart) on the indicated level of the Popularity Track on the game board. |
| 11 | Поставте фігурку персонажа на базову територію вашої нації, а робітників — на сусідні землі. | 7 |  | Place your character (miniature with the person & animal) on your faction’s home base. |
| 12 | Розкладіть кубики технологій, жетони споруд, рекрутів та інші елементи на ваш планшет гравця. | 8 |  | Put 6 technology cubes on your Player Mat on the green boxes that have a black square in the bottom right corner. |
| 13 | Розмістіть зірки та мехи на вашому планшеті нації. | 9 |  | Place your 6 star tokens at the upper left near the faction emblem. |
| 14 | Визначте першого гравця за найменшим номером на планшеті гравця. | 8 |  | The player with the lowest number in the label on their Player Mat will go first. |

### Render for two combinations

No options: one checklist for all.

### Verifier table: sample of 10 steps (seed 20261012)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| Розмістіть жетон популярності на треку та візьміть картки цілей і монети згідно з планшетом гравця. | 7 |  | Place your popularity token (heart) on the indicated level of the Popularity Track on the game board. | | |
| Розмістіть жетони пригод на кожній території зі спеціальним символом. | 6 |  | Place 1 encounter token on each territory marked with an encounter symbol on the board (11 total tokens). | | |
| Розмістіть зірки та мехи на вашому планшеті нації. | 9 |  | Place your 6 star tokens at the upper left near the faction emblem. | | |
| Перемішайте картки бою та розмістіть їх колодою на полі. | 6 |  | Shuffle the combat cards and put them on the board. | | |
| Перемішайте картки пригод та покладіть їх на поле. | 6 |  | Shuffle the encounter cards and put them on the board. | | |
| Виберіть випадковий бонусний тайл споруд і покладіть його внизу треку популярності. | 6 |  | Randomly select one of the structure bonus tiles and place it face-up at the bottom of the Popularity Track. | | |
| Випадково виберіть кількість карток Фабрики, що дорівнює кількості гравців плюс один, і покладіть їх сорочкою вгору. | 6 |  | Shuffle the Factory cards and randomly select X cards face-down, where X is the number of players plus 1. | | |
| Поставте фігурку персонажа на базову територію вашої нації, а робітників — на сусідні землі. | 7 |  | Place your character (miniature with the person & animal) on your faction’s home base. | | |
| Розмістіть жетони нації на треку сили та візьміть вказану кількість карток бою. | 7 |  | Place your power token ( ) on the indicated level of the Power Track (on the game board). | | |
| Перемішайте картки цілей та покладіть їх на ігрове поле. | 6 |  | Shuffle the objective cards and put them on the board. | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|

## UNO Colors

Model: gemini-3.5-flash-lite. Errors: none.

### Options (full)

(none: `options: []`)

Dropped options: players (fewer than 2 values)

### Steps (full)

| # | text_uk | page | applies_when | quote |
|---|---|---|---|---|
| 1 | Вставте чотири кольорові картки живлення у пластикові підставки та розмістіть їх біля ігрового поля. | 1 |  | 1. Вставте 4 кольорові картки живлення у відповідні підставки для пластикових карт і покладіть їх біля ігрового майданчика. |
| 2 | Кожен гравець витягує по одній карті, щоб визначити дилера (найбільше число зараховується, а символи дорівнюють нулю). | 1 |  | 2. Кожен гравець витягує карту; гравець, який бере найбільшу кількість угод (зараховуйте будь -яку карту з символом як нуль). |
| 3 | Дилер роздає кожному гравцеві по 7 карт. | 1 |  (demoted from {'players': '2-10'}) | 3. Дилер відхиляє та роздає кожному гравцеві 7 карт. |
| 4 | Покладіть решту колоди сорочкою догори, щоб сформувати стопку для добору. | 1 |  | 4. Помістіть залишок колоди лицьовою стороною вниз, щоб сформувати DRAWpile. |
| 5 | Переверніть верхню карту колоди, щоб розпочати стопку скидання. | 1 |  | 5. Верхня картка DRAWpile перевертається, щоб почати купу DISCARD. |
| 6 | Людина, яка сидить ліворуч від дилера, робить перший хід. | 1 |  | Людина зліва від дилера починає грати. |

### Render for two combinations

No options: one checklist for all.

### Verifier table: sample of 10 steps (seed 20261012)

| text_uk | page | applies_when | quote | step correct+quote supports? | depends on option (if applies_when)? |
|---|---|---|---|---|---|
| Покладіть решту колоди сорочкою догори, щоб сформувати стопку для добору. | 1 |  | 4. Помістіть залишок колоди лицьовою стороною вниз, щоб сформувати DRAWpile. | | |
| Людина, яка сидить ліворуч від дилера, робить перший хід. | 1 |  | Людина зліва від дилера починає грати. | | |
| Вставте чотири кольорові картки живлення у пластикові підставки та розмістіть їх біля ігрового поля. | 1 |  | 1. Вставте 4 кольорові картки живлення у відповідні підставки для пластикових карт і покладіть їх біля ігрового майданчика. | | |
| Кожен гравець витягує по одній карті, щоб визначити дилера (найбільше число зараховується, а символи дорівнюють нулю). | 1 |  | 2. Кожен гравець витягує карту; гравець, який бере найбільшу кількість угод (зараховуйте будь -яку карту з символом як нуль). | | |
| Переверніть верхню карту колоди, щоб розпочати стопку скидання. | 1 |  | 5. Верхня картка DRAWpile перевертається, щоб почати купу DISCARD. | | |
| Дилер роздає кожному гравцеві по 7 карт. | 1 |  | 3. Дилер відхиляє та роздає кожному гравцеві 7 карт. | | |

### Verifier table: ALL options

| option id | label_uk | values | page | quote | real (setup differs)? |
|---|---|---|---|---|---|
