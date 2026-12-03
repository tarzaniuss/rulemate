# Glossary experiment v3 (iteration 2, last; outside the product)

Run: `runs/2026-10-11_glossary_v3/`. Criteria: `experiments/glossary.yaml`. Dictionary: `experiments/glossary_uk_terms.yaml`. Pipeline: batches ~3200 tok -> extraction (gemini-3.5-flash-lite) -> quote check >= 80% + page from PDF text -> noise filter (explicit list, CAPS, OCR) + dedup -> proofreading (gemini-3.5-flash-lite; effect rule) -> language check (openai/gpt-oss-120b up to 20000 tokens, then gemini-3.1-flash-lite) -> dictionary enforcement + dedup. Quality is NOT assessed here.

| game | chunks | batches | extracted | quote ok | after noise+merge | after proofreading (dropped) | accepted (final) | noise removed | requests | tokens prompt+completion |
|---|---|---|---|---|---|---|---|---|---|---|
| Catan | 192 | 12 | 82 | 79 | 25 | 19 (6) | 19 | 1 | 16 | 57410+10433 |
| Dominion | 113 | 10 | 87 | 87 | 76 | 11 (65) | 11 | 0 | 15 | 49362+11230 |
| Scythe | 115 | 9 | 54 | 52 | 15 | 11 (4) | 11 | 7 | 11 | 35301+6571 |
| Pandemic | 130 | 7 | 51 | 50 | 34 | 13 (21) | 13 | 0 | 12 | 35002+6907 |
| Wingspan | 73 | 5 | 44 | 44 | 19 | 9 (10) | 9 | 4 | 9 | 26852+4433 |
| The Witcher: Old World | 87 | 6 | 17 | 17 | 12 | 5 (7) | 5 | 0 | 8 | 23677+2511 |

Total tokens: prompt 227604, completion 42085, sum 269689 (target <= 300000).

## Catan

Proofreading: ok 10, fix 9, drop 6, unreviewed 0. Language check: 1 requests {'gemini-3.1-flash-lite': 1}, changed 6. Pages: from PDF text, differ from chunk page in 2, not found 0. Duplicates merged after: 0. Tokens by model: {'gemini-3.5-flash-lite': 66348, 'gemini-3.1-flash-lite': 1495}. Errors: ['openai/gpt-oss-120b: DailyLimitExceeded: openai/gpt-oss-120b: daily limit exhausted'].

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| colony |  | Колонія, яка дає одне переможне очко. | 7 | fix | Victory point: The colony is worth 1 victory point. |
| deck | колода | Стопка карт розвитку, з якої беруться карти під час гри. | 20 | ok | If you are playing a 3-player game, also remove the Victory Point cards from the deck of Development Cards. |
| development card | карта розвитку | Карта, яку гравець купує за ресурси, щоб отримати спеціальні властивості або переможні очки. | 16 | fix | If you build (or move) a ship on the edge next to the card, you take the card. |
| discard pile | скид | Стопка, куди кладуть карту після розіграшу її результату. | 8 | fix | As soon as you resolve the result, put the encounter card on a discard pile. |
| draw pile | колода добору | Стопка карт, з якої гравець бере верхню картку під час купівлі карти розвитку. | 7 | ok | When you buy a development card, take the top card of the draw pile into your hand. |
| encounter | зустріч | Події, що трапляються під час подорожей кораблів через космос. | 2 | ok | Varied encounters can occur along the way. |
| Expansion | доповнення | Додатковий набір компонентів, що розширює базову гру. | 4 | fix | Once you build a settlement on a new island, you can use it as a base for further expansion, building new roads and ships |
| harbor | гавань | Місце на полі, яке дозволяє вигідніше обмінювати ресурси з банком за курсом 3:1 або 2:1. | 4 | ok | If you have a settlement or city on a harbor Y , you can trade with the bank more favorably: at either a 3:1 ratio or, in certain harbors, at 2:1 |
| ice planet |  | Крижана планета, яку потрібно тераформувати. | 7 | fix | You must first terraform the ice planet or free the planet from pirates. |
| knight card | карта лицаря | Карта розвитку, що дозволяє пересунути розбійника та наблизити отримання карти найбільшого війська. | 5 | ok | If you play a knight card, you must immediately move the robber. |
| longest road | найдовша дорога | Спеціальна карта, яка дає два переможні очки гравцеві з найдовшою безперервною дорогою, що складається щонайменше з п'яти сегментів. | 4 | ok | The first player to build a continuous road (not counting forks) of at least 5 road segments receives the special card “Longest Road Y ”. |
| pirate base |  | База піратів на планеті. | 7 | fix | You can only place a number disc with a production number on the planet after the pirate base is defeated. |
| resource cards | карта ресурсу | Карта, яку гравець отримує як ресурс для будівництва. | 12 | ok | You receive one resource card of the type produced by that land hex! |
| road | дорога | Будівельний елемент, який ви розміщуєте на дорогах між гексами для розширення мережі. | 4 | ok | A new road must always connect to 1 of your existing roads, settlements, or cities. |
| robber | розбійник | Фігурка, яка переміщується на інші гекси після розіграшу карти лицаря і дозволяє грабувати інших гравців. | 8 | ok | When you play a “Knight” development card during your turn, you must immediately move the robber Y . |
| settlement | поселення | Будівля, яку можна звести на узбережжі або на новому острові. | 4 | fix | If your shipping route reaches a coastline, you can then build a new settlement on that coast, even if it is a new island. |
| supply | запас | Місце, куди повертаються карти ресурсів. | 6 | fix | Return the resource cards to the supply stacks. |
| trade station |  | Торгова станція, яку засновують на форпості. | 7 | fix | If one of your trade ships Y ends its flight on the docking point Y of an outpost Y , you must establish a trade station Y at the outpost. |
| upgrade | покращення | Корисні модулі, які купуються для материнського корабля, щоб надати йому переваг. | 5 | ok | You can buy useful upgrades for your mothership that will give you advantages as you travel through space. |

### Verifier sample (15 NEW random accepted terms, seed 20261011, v2 sample excluded)

| term | translation_uk | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|---|
| encounter | зустріч | Події, що трапляються під час подорожей кораблів через космос. | 2 | Varied encounters can occur along the way. | | | |
| deck | колода | Стопка карт розвитку, з якої беруться карти під час гри. | 20 | If you are playing a 3-player game, also remove the Victory Point cards from the deck of Development Cards. | | | |
| discard pile | скид | Стопка, куди кладуть карту після розіграшу її результату. | 8 | As soon as you resolve the result, put the encounter card on a discard pile. | | | |
| pirate base |  | База піратів на планеті. | 7 | You can only place a number disc with a production number on the planet after the pirate base is defeated. | | | |
| development card | карта розвитку | Карта, яку гравець купує за ресурси, щоб отримати спеціальні властивості або переможні очки. | 16 | If you build (or move) a ship on the edge next to the card, you take the card. | | | |
| road | дорога | Будівельний елемент, який ви розміщуєте на дорогах між гексами для розширення мережі. | 4 | A new road must always connect to 1 of your existing roads, settlements, or cities. | | | |
| ice planet |  | Крижана планета, яку потрібно тераформувати. | 7 | You must first terraform the ice planet or free the planet from pirates. | | | |
| supply | запас | Місце, куди повертаються карти ресурсів. | 6 | Return the resource cards to the supply stacks. | | | |
| Expansion | доповнення | Додатковий набір компонентів, що розширює базову гру. | 4 | Once you build a settlement on a new island, you can use it as a base for further expansion, building new roads and ships | | | |
| upgrade | покращення | Корисні модулі, які купуються для материнського корабля, щоб надати йому переваг. | 5 | You can buy useful upgrades for your mothership that will give you advantages as you travel through space. | | | |
| trade station |  | Торгова станція, яку засновують на форпості. | 7 | If one of your trade ships Y ends its flight on the docking point Y of an outpost Y , you must establish a trade station Y at the outpost. | | | |
| colony |  | Колонія, яка дає одне переможне очко. | 7 | Victory point: The colony is worth 1 victory point. | | | |
| draw pile | колода добору | Стопка карт, з якої гравець бере верхню картку під час купівлі карти розвитку. | 7 | When you buy a development card, take the top card of the draw pile into your hand. | | | |

### Removed by noise filter

| term | reason |
|---|---|
| combat | generic word (explicit list) |

## Dominion

Proofreading: ok 8, fix 3, drop 65, unreviewed 0. Language check: 1 requests {'gemini-3.1-flash-lite': 1}, changed 4. Pages: from PDF text, differ from chunk page in 13, not found 0. Duplicates merged after: 0. Tokens by model: {'gemini-3.5-flash-lite': 59584, 'gemini-3.1-flash-lite': 1008}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| action phase | фаза дій | Перша частина ходу, під час якої гравець може розігрувати карти дій. | 6 | ok | A) Action phase - the player may play an Action. |
| buy phase | фаза купівлі | Друга частина ходу, коли гравець може придбати нову карту із запасу за накопичені монети. | 6 | ok | B) Buy phase - the player may buy a card. |
| clean-up phase | фаза очищення | Етап ходу, під час якого зіграні карти та залишок карт з руки скидаються. | 8 | fix | The player places any cards that are in his play area [...] and any cards remaining in his hand onto his Discard pile. |
| council room | зала ради | Карта, яка змушує інших гравців добирати карту. | 13 | fix | Council Room – The other players must draw a card whether they want to or not. |
| deck | колода | Стопка карт гравця. | 2 | fix | This is a game of building a deck of cards. The deck is your Dominion. |
| Discard | скид | Дія, під час якої гравець кладе карту обличчям догори у свій скид. | 3 | ok | “Discard” – unless otherwise specified, discarded cards come from the player’s hand. |
| discard pile | скид | Стопка лицьовою стороною догори, куди гравці складають використані чи скинуті карти. | 7 | ok | When a player discards a card, he places the discarded card face-up onto his Discard pile. |
| expansion | доповнення | Додатковий набір компонентів і правил до базової гри, який привносить нові карти та механіки. | 6 | ok | Some cards in this expansion give a player a choice between two or more options |
| hand | рука | Набір карт, які гравець тримає перед собою та може розігрувати під час свого ходу. | 9 | ok | Draw the top 5 cards as your starting hand. |
| Potion | зілля | Тип карти, що використовується для купівлі спеціальних карт і замість монет виробляє особливий ресурс. | 3 | ok | Potion is a new Basic Treasure card. It costs , and when played produces rather than |
| supply | запас | Загальне місце на столі з відкритими стопками карт, звідки гравці беруть нові під час покупки. | 4 | ok | place the remaining Copper cards and all of the Silver cards and Gold cards in face-up piles in the Supply. |

### Verifier sample (15 NEW random accepted terms, seed 20261011, v2 sample excluded)

| term | translation_uk | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|---|
| supply | запас | Загальне місце на столі з відкритими стопками карт, звідки гравці беруть нові під час покупки. | 4 | place the remaining Copper cards and all of the Silver cards and Gold cards in face-up piles in the Supply. | | | |
| Discard | скид | Дія, під час якої гравець кладе карту обличчям догори у свій скид. | 3 | “Discard” – unless otherwise specified, discarded cards come from the player’s hand. | | | |
| buy phase | фаза купівлі | Друга частина ходу, коли гравець може придбати нову карту із запасу за накопичені монети. | 6 | B) Buy phase - the player may buy a card. | | | |
| expansion | доповнення | Додатковий набір компонентів і правил до базової гри, який привносить нові карти та механіки. | 6 | Some cards in this expansion give a player a choice between two or more options | | | |
| action phase | фаза дій | Перша частина ходу, під час якої гравець може розігрувати карти дій. | 6 | A) Action phase - the player may play an Action. | | | |
| deck | колода | Стопка карт гравця. | 2 | This is a game of building a deck of cards. The deck is your Dominion. | | | |
| hand | рука | Набір карт, які гравець тримає перед собою та може розігрувати під час свого ходу. | 9 | Draw the top 5 cards as your starting hand. | | | |

## Scythe

Proofreading: ok 0, fix 11, drop 4, unreviewed 0. Language check: 1 requests {'gemini-3.1-flash-lite': 1}, changed 1. Pages: from PDF text, differ from chunk page in 1, not found 0. Duplicates merged after: 0. Tokens by model: {'gemini-3.5-flash-lite': 41106, 'gemini-3.1-flash-lite': 766}. Errors: ['openai/gpt-oss-120b: DailyLimitExceeded: openai/gpt-oss-120b: daily limit exhausted'].

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| deck | колода | Стопка карт, з якої гравці беруть карти. | 12 | fix | If a combat card would need to be drawn from an empty deck, first shuffle the discard pile to create a new deck. |
| discard pile | скид | Скид використовується для створення нової колоди шляхом перетасовування. | 12 | fix | first shuffle the discard pile to create a new deck. |
| encounter | зустріч | Зустріч відбувається після завершення всіх боїв, якщо персонаж залишається на спеціальній території. | 11 | fix | After resolving all combats for this turn, if your character is still in such a territory, discard the encounter token and resolve the encounter |
| expansion | доповнення | Доповнення до гри, що додає нові модулі. | 1 | fix | This expansion to Scythe adds 2 new modules that can be played together or separately |
| faction | фракція | Сторона конфлікту у грі. | 1 | fix | Two distant factions, Albion and Togawa, send emissaries |
| mech | мех | Це юніт гравця, який під час переміщення може зупинитися на території з робітниками супротивника. | 7 | fix | If your character or mech move into a territory controlled by an opponent’s workers (and no other units), its movement ends |
| meeple | міпл | Фігурка робітника, яку беруть із планшета гравця. | 31 | fix | then Produce the worker(s) by taking the meeple from your Player Mat (left to right). |
| supply | запас | Резерв гравця, з якого беруться жетони пасток. | 6 | fix | place an armed Trap token of their choice from their supply onto the character’s territory |
| territory | територія | Це ділянка, куди можуть заходити персонаж або мех. | 7 | fix | If your character or mech move into a territory controlled by an opponent’s workers (and no other units), its movement ends |
| trophy | трофей | Нагорода, яку заробляє переможець. | 5 | fix | The winner earns a pie fight trophy if they have not already done so. |
| upgrade | покращення | Покращення підвищує ефективність інфраструктури в імперії. | 14 | fix | Upgrading improves the efficiency of the infrastructure in your growing empire. |

### Verifier sample (15 NEW random accepted terms, seed 20261011, v2 sample excluded)

| term | translation_uk | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|---|
| deck | колода | Стопка карт, з якої гравці беруть карти. | 12 | If a combat card would need to be drawn from an empty deck, first shuffle the discard pile to create a new deck. | | | |
| expansion | доповнення | Доповнення до гри, що додає нові модулі. | 1 | This expansion to Scythe adds 2 new modules that can be played together or separately | | | |
| trophy | трофей | Нагорода, яку заробляє переможець. | 5 | The winner earns a pie fight trophy if they have not already done so. | | | |
| meeple | міпл | Фігурка робітника, яку беруть із планшета гравця. | 31 | then Produce the worker(s) by taking the meeple from your Player Mat (left to right). | | | |
| faction | фракція | Сторона конфлікту у грі. | 1 | Two distant factions, Albion and Togawa, send emissaries | | | |
| supply | запас | Резерв гравця, з якого беруться жетони пасток. | 6 | place an armed Trap token of their choice from their supply onto the character’s territory | | | |
| discard pile | скид | Скид використовується для створення нової колоди шляхом перетасовування. | 12 | first shuffle the discard pile to create a new deck. | | | |
| mech | мех | Це юніт гравця, який під час переміщення може зупинитися на території з робітниками супротивника. | 7 | If your character or mech move into a territory controlled by an opponent’s workers (and no other units), its movement ends | | | |

### Removed by noise filter

| term | reason |
|---|---|
| combat | generic word (explicit list) |
| combat | generic word (explicit list) |
| combat | generic word (explicit list) |
| combat | generic word (explicit list) |
| round | generic word (explicit list) |
| combat | generic word (explicit list) |
| combat | generic word (explicit list) |

## Pandemic

Proofreading: ok 0, fix 13, drop 21, unreviewed 0. Language check: 1 requests {'gemini-3.1-flash-lite': 1}, changed 1. Pages: from PDF text, differ from chunk page in 1, not found 0. Duplicates merged after: 0. Tokens by model: {'gemini-3.5-flash-lite': 41122, 'gemini-3.1-flash-lite': 787}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| bio-terrorist | біотерорист | Окремий гравець, який грає проти інших. | 5 | fix | This challenge pits one player, the Bio-Terrorist, against the others, seeking to create panic throughout the world with a 5 th disease. |
| city | місто | Населений пункт на ігровому полі. | 8 | fix | Remove the disease cubes (matching the color of the hospital, if any) from the city where you built the hospital |
| cure | ліки | Досягнення гравців. | 1 | fix | When you Discover a Cure, you may |
| deck | колода | Стопка карт, з якої беруться карти. | 6 | fix | draw the top 2 cards together from the Player Deck. |
| discard pile | скид | Місце, куди потрапляють усі скинуті карти. | 4 | fix | all these discards go to the Player Discard Pile. |
| Epidemic | епідемія | Подія, що відбувається у разі витягування відповідної карти. | 6 | fix | If your draws include any Epidemic cards, immediately do the following steps in order: |
| expansion | доповнення | Це додатковий набір матеріалів до гри. | 1 | fix | An expansion for Pandemic by Matt Leacock and Tom Lehmann |
| hand | рука | Місце, де гравець тримає карти. | 6 | fix | If you ever have more than 7 cards in hand |
| Hand limit | ліміт руки | Обмеження, яке діє, якщо у вас є понад 7 карт у руці. | 6 | fix | If you ever have more than 7 cards in hand |
| Outbreak | спалах | Подія, що виникає у місті. | 6 | fix | Instead, an outbreak of this disease occurs in the city |
| Research station | дослідницька станція | Об'єкт, який можна розмістити у місті, скинувши карту цього міста. | 4 | fix | Discard the City card that matches the city you are in to place a research station there. |
| supply | запас | Місце, де знаходяться кубики хвороб та інші компоненти на початку гри. | 8 | fix | Only 6 purification tokens are available in the supply for use at the beginning of the game. |
| Treat Disease | лікувати хворобу | Дія для видалення кубика хвороби з міста. | 4 | fix | Remove 1 disease cube from the city you are in, placing it in the cube supply next to the board. |

### Verifier sample (15 NEW random accepted terms, seed 20261011, v2 sample excluded)

| term | translation_uk | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|---|
| Outbreak | спалах | Подія, що виникає у місті. | 6 | Instead, an outbreak of this disease occurs in the city | | | |
| Hand limit | ліміт руки | Обмеження, яке діє, якщо у вас є понад 7 карт у руці. | 6 | If you ever have more than 7 cards in hand | | | |
| discard pile | скид | Місце, куди потрапляють усі скинуті карти. | 4 | all these discards go to the Player Discard Pile. | | | |
| deck | колода | Стопка карт, з якої беруться карти. | 6 | draw the top 2 cards together from the Player Deck. | | | |
| supply | запас | Місце, де знаходяться кубики хвороб та інші компоненти на початку гри. | 8 | Only 6 purification tokens are available in the supply for use at the beginning of the game. | | | |
| expansion | доповнення | Це додатковий набір матеріалів до гри. | 1 | An expansion for Pandemic by Matt Leacock and Tom Lehmann | | | |
| Epidemic | епідемія | Подія, що відбувається у разі витягування відповідної карти. | 6 | If your draws include any Epidemic cards, immediately do the following steps in order: | | | |
| hand | рука | Місце, де гравець тримає карти. | 6 | If you ever have more than 7 cards in hand | | | |
| cure | ліки | Досягнення гравців. | 1 | When you Discover a Cure, you may | | | |
| city | місто | Населений пункт на ігровому полі. | 8 | Remove the disease cubes (matching the color of the hospital, if any) from the city where you built the hospital | | | |
| Research station | дослідницька станція | Об'єкт, який можна розмістити у місті, скинувши карту цього міста. | 4 | Discard the City card that matches the city you are in to place a research station there. | | | |

## Wingspan

Proofreading: ok 9, fix 0, drop 10, unreviewed 0. Language check: 1 requests {'gemini-3.1-flash-lite': 1}, changed 0. Pages: from PDF text, differ from chunk page in 1, not found 0. Duplicates merged after: 0. Tokens by model: {'gemini-3.5-flash-lite': 30532, 'gemini-3.1-flash-lite': 753}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| bird tray | лоток для птахів | Лоток для птахів слугує місцем, де лежать відкриті карти птахів, доступні для вибору. | 2 | ok | Place it next to the bird tray, then populate the tray with 3 face-up bird cards. |
| birdfeeder | годівниця | Це спеціальний пристрій із кубиками їжі, звідки гравці беруть ресурси за допомогою властивостей птахів. | 6 | ok | Each card specifies whether you can take a food directly from the supply, or if you must use a die from the birdfeeder |
| deck | колода | Колода складається з перемішаних карт птахів, з якої гравці беруть нові карти. | 2 | ok | Shuffle the bird cards into a deck. |
| egg | яйце | Яйця потрібні для оплати викладання птахів у певних стовпчиках, а також приносять переможні очки наприкінці гри. | 8 | ok | Also, each egg on the bird cards on your player mat is worth 1 point at the end of the game. |
| expansion | доповнення | Додатковий набір матеріалів і правил, який розширює базову гру новими птахами та компонентами. | 1 | ok | In this first expansion to Wingspan, we increase the scope of the world to include the regal, beautiful, and varied birds of Europe. |
| habitat | середовище існування | Середовище існування — це рядок на планшеті гравця, куди ви поселяєте птахів та активуєте їхні здібності. | 1 | ok | Each bird extends a chain of powerful combinations in one of your habitats. |
| hand | рука | Це карти птахів, які гравці тримають на руках і можуть розіграти протягом гри. | 5 | ok | Count the bird cards still in your hand at the end of the game. |
| hand limit | ліміт руки | Обмеження на кількість карт, які можна тримати на руках. | 9 | ok | There is never any hand limit. |
| supply | запас | Це загальна кількість жетонів їжі, з якої гравці можуть брати ресурси напряму. | 7 | ok | The supply of food tokens is not intended to be limited. |

### Verifier sample (15 NEW random accepted terms, seed 20261011, v2 sample excluded)

| term | translation_uk | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|---|
| expansion | доповнення | Додатковий набір матеріалів і правил, який розширює базову гру новими птахами та компонентами. | 1 | In this first expansion to Wingspan, we increase the scope of the world to include the regal, beautiful, and varied birds of Europe. | | | |
| supply | запас | Це загальна кількість жетонів їжі, з якої гравці можуть брати ресурси напряму. | 7 | The supply of food tokens is not intended to be limited. | | | |
| hand | рука | Це карти птахів, які гравці тримають на руках і можуть розіграти протягом гри. | 5 | Count the bird cards still in your hand at the end of the game. | | | |
| deck | колода | Колода складається з перемішаних карт птахів, з якої гравці беруть нові карти. | 2 | Shuffle the bird cards into a deck. | | | |
| hand limit | ліміт руки | Обмеження на кількість карт, які можна тримати на руках. | 9 | There is never any hand limit. | | | |
| egg | яйце | Яйця потрібні для оплати викладання птахів у певних стовпчиках, а також приносять переможні очки наприкінці гри. | 8 | Also, each egg on the bird cards on your player mat is worth 1 point at the end of the game. | | | |

### Removed by noise filter

| term | reason |
|---|---|
| round | generic word (explicit list) |
| round | generic word (explicit list) |
| round | generic word (explicit list) |
| round | generic word (explicit list) |

## The Witcher: Old World

Proofreading: ok 5, fix 0, drop 7, unreviewed 0. Language check: 1 requests {'gemini-3.1-flash-lite': 1}, changed 5. Pages: from PDF text, differ from chunk page in 0, not found 0. Duplicates merged after: 0. Tokens by model: {'gemini-3.5-flash-lite': 25248, 'gemini-3.1-flash-lite': 940}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| deck | колода | Набір карт гравця, що лежить сорочкою догори на ігровому планшеті. | 10 | ok | Rules for each Players’ Deck: |
| discard pile | скид | Відкрита стопка карт біля колоди, куди гравці скидають карти згідно з правилами чи ефектами. | 10 | ok | Rules for each Players’ Discard Pile: |
| monster | чудовисько | Ворожі істоти різного рівня, з якими відьмаки борються під час гри заради отримання трофеїв. | 9 | ok | Trophies are gained in multiple ways: Killing Monsters (the primary way), winning fights against other Witchers, and by reaching level 5 of an Attribute. |
| potion | зілля | Магічні предмети, які гравець тримає відкритими біля планшета та може використати під час бою. | 11 | ok | Keep your unused Potions face up near your Player Board. |
| trophy | трофей | Нагорода, яку гравці здобувають за перемогу над чудовиськами, у боях чи за розвиток характеристик для здобуття переможних очок. | 9 | ok | Players strive to acquire 4 Trophies during play; the first player that does so is declared the winner and the game ends immediately. |

### Verifier sample (15 NEW random accepted terms, seed 20261011, v2 sample excluded)

| term | translation_uk | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|---|
| monster | чудовисько | Ворожі істоти різного рівня, з якими відьмаки борються під час гри заради отримання трофеїв. | 9 | Trophies are gained in multiple ways: Killing Monsters (the primary way), winning fights against other Witchers, and by reaching level 5 of an Attribute. | | | |
| deck | колода | Набір карт гравця, що лежить сорочкою догори на ігровому планшеті. | 10 | Rules for each Players’ Deck: | | | |
| trophy | трофей | Нагорода, яку гравці здобувають за перемогу над чудовиськами, у боях чи за розвиток характеристик для здобуття переможних очок. | 9 | Players strive to acquire 4 Trophies during play; the first player that does so is declared the winner and the game ends immediately. | | | |
| discard pile | скид | Відкрита стопка карт біля колоди, куди гравці скидають карти згідно з правилами чи ефектами. | 10 | Rules for each Players’ Discard Pile: | | | |
