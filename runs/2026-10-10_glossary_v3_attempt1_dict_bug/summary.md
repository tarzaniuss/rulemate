# Glossary experiment v3 (iteration 2, last; outside the product)

Run: `runs/2026-10-10_glossary_v3/`. Criteria: `experiments/glossary.yaml`. Dictionary: `experiments/glossary_uk_terms.yaml`. Pipeline: batches ~3200 tok -> extraction (gemini-3.5-flash-lite) -> quote check >= 80% + page from PDF text -> noise filter (explicit list, CAPS, OCR) + dedup -> proofreading (gemini-3.5-flash-lite; effect rule) -> language check (openai/gpt-oss-120b up to 20000 tokens, then gemini-3.1-flash-lite) -> dictionary enforcement + dedup. Quality is NOT assessed here.

| game | chunks | batches | extracted | quote ok | after noise+merge | after proofreading (dropped) | accepted (final) | noise removed | requests | tokens prompt+completion |
|---|---|---|---|---|---|---|---|---|---|---|
| Catan | 192 | 12 | 72 | 69 | 19 | 13 (6) | 13 | 2 | 16 | 54024+8244 |
| Dominion | 113 | 10 | 60 | 58 | 33 | 22 (11) | 22 | 0 | 13 | 43836+7631 |
| Scythe | 115 | 9 | 32 | 32 | 9 | 7 (2) | 7 | 6 | 13 | 38168+3781 |
| Pandemic | 130 | 7 | 35 | 33 | 10 | 8 (2) | 8 | 0 | 13 | 38780+4931 |
| Wingspan | 73 | 5 | 19 | 19 | 9 | 7 (2) | 7 | 1 | 10 | 28159+2367 |
| The Witcher: Old World | 87 | 6 | 32 | 32 | 19 | 5 (14) | 5 | 3 | 9 | 26120+4139 |

Total tokens: prompt 229087, completion 31093, sum 260180 (target <= 300000).

## Catan

Proofreading: ok 10, fix 3, drop 6, unreviewed 0. Language check: 1 requests {'gemini-3.1-flash-lite': 1}, changed 8. Pages: from PDF text, differ from chunk page in 3, not found 0. Duplicates merged after: 0. Tokens by model: {'gemini-3.5-flash-lite': 60858, 'gemini-3.1-flash-lite': 1410}. Errors: ['openai/gpt-oss-120b: DailyLimitExceeded: openai/gpt-oss-120b: daily limit exhausted'].

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| city | місто | Покращена будівля вартістю два переможні очки, яка приносить удвічі більше ресурсів із сусідніх гексагонів. | 2 | ok | • 16 cities (4 of each color, shaped like churches) |
| development card | карта розвитку | Карта, яку купують із колоди заради різних ефектів, лицарів, прогресу чи переможних очок. | 2 | ok | • 25 development cards (14 knight cards, |
| discard pile | скид | Стопка, куди кладуть карти після використання або скидання. | 8 | ok | As soon as you resolve the result, put the encounter card on a discard pile. |
| encounter | зустріч | Різноманітні події у космосі, за успішне проходження яких гравці отримують нагороди. | 8 | ok | If you successfully complete an encounter, you may receive fame medal pieces. |
| expansion | доповнення | Додатковий набір компонентів або правил, що розширює базову гру. | 2 | fix | This Extension uses a board very similar to the one used in Catan . |
| harbor | гавань | Особливе місце на березі, контролюючи яке за допомогою поселення, можна вигідніше обмінювати ресурси. | 8 | ok | Harbors allow you to trade resources more favorably. |
| knight card | карта лицаря | Карта, розігруючи яку під час свого ходу, ви мусите негайно пересунути розбійника. | 8 | fix | When you play a “Knight” development card during your turn, you must immediately move the robber Y . |
| longest road | найдовша дорога | Спеціальна карта, яка дає два переможні очки гравцю з найдовшою безперервною дорогою щонайменше з п'яти сегментів. | 9 | ok | If you are the first player to build a continuous road of at least 5 individual road pieces, you take this special card and place it face up in front of you. |
| resource card | карта ресурсу | Карта, яку гравці отримують за виробництво та використовують для будівництва й торгівлі. | 2 | ok | • 95 resource cards (bearing the symbols for the brick, grain, lumber, ore, and wool resources) |
| road | дорога | Компонент, який будують на ребрах гексагонів для розширення мережі шляхів та побудови найдовшої дороги. | 2 | ok | • 60 roads (15 of each color, shaped like bars) |
| robber | розбійник | Фігурка, яку пересувають на гексагон із ресурсом, щоб заблокувати його виробництво та вкрасти карту в іншого гравця. | 18 | fix | Play this scenario with both the robber and the pirate. |
| settlement | поселення | Будівля вартістю одне переможне очко, яку розміщують на перетинах гексагонів для отримання ресурсів. | 2 | ok | • 20 settlements (5 of each color, shaped like houses) |
| upgrade | покращення | Дія або елемент, що підвищує ефективність гравця, його можливості чи характеристики компонентів. | 8 | ok | Take awarded fame medal pieces from the upgrades tray and place them in front of you. |

### Verifier sample (15 NEW random accepted terms, seed 20261011, v2 sample excluded)

| term | translation_uk | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|---|
| expansion | доповнення | Додатковий набір компонентів або правил, що розширює базову гру. | 2 | This Extension uses a board very similar to the one used in Catan . | | | |
| development card | карта розвитку | Карта, яку купують із колоди заради різних ефектів, лицарів, прогресу чи переможних очок. | 2 | • 25 development cards (14 knight cards, | | | |
| discard pile | скид | Стопка, куди кладуть карти після використання або скидання. | 8 | As soon as you resolve the result, put the encounter card on a discard pile. | | | |
| upgrade | покращення | Дія або елемент, що підвищує ефективність гравця, його можливості чи характеристики компонентів. | 8 | Take awarded fame medal pieces from the upgrades tray and place them in front of you. | | | |
| road | дорога | Компонент, який будують на ребрах гексагонів для розширення мережі шляхів та побудови найдовшої дороги. | 2 | • 60 roads (15 of each color, shaped like bars) | | | |
| city | місто | Покращена будівля вартістю два переможні очки, яка приносить удвічі більше ресурсів із сусідніх гексагонів. | 2 | • 16 cities (4 of each color, shaped like churches) | | | |
| encounter | зустріч | Різноманітні події у космосі, за успішне проходження яких гравці отримують нагороди. | 8 | If you successfully complete an encounter, you may receive fame medal pieces. | | | |

### Removed by noise filter

| term | reason |
|---|---|
| combat | generic word (explicit list) |
| round | generic word (explicit list) |

## Dominion

Proofreading: ok 2, fix 20, drop 11, unreviewed 0. Language check: 1 requests {'gemini-3.1-flash-lite': 1}, changed 5. Pages: from PDF text, differ from chunk page in 11, not found 0. Duplicates merged after: 0. Tokens by model: {'gemini-3.5-flash-lite': 49769, 'gemini-3.1-flash-lite': 1698}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| action phase | фаза дій | Перша фаза ходу, під час якої гравець може розіграти карту дії. | 6 | fix | A) Action phase - the player may play an Action. |
| alchemist |  | Карта дії, яка дозволяє взяти дві карти й зіграти додаткову карту дії. | 7 | fix | Alchemist - When you play this, you draw two cards and may play an additional Action card this turn. |
| apothecary |  | Карта дії, яка дозволяє взяти карту. | 7 | fix | Apothecary - You draw a card first. |
| apprentice |  | Карта дії, яка дозволяє взяти карти залежно від знищеної карти з руки. | 7 | fix | Apprentice - If you do not have any cards left in hand to trash, you do not draw any cards. |
| buy phase | фаза купівлі | Фаза ходу, під час якої гравець розігрує карти для купівлі. | 5 | fix | For her Buy phase, she plays the 2 Silver cards and the 3 Copper cards to her play area. |
| clean-up phase | фаза очищення | Фаза очищення, під час якої гравець скидає зіграні й незіграні карти та добирає нові. | 3 | fix | Clean-up phase - the player must discard both played and unplayed cards and draws five new cards |
| deck | колода | Усі карти гравця, що включають колоду добору, руку та скид. | 6 | fix | Each player counts up his victory points on the cards in his entire Deck (which includes his hand and his Discard pile). |
| discard pile | скид | Стопка карт обличчям догори, яка перемішується у нову колоду добору. | 5 | fix | Then, she must shuffle her face-up Discard pile and form a new face-down Deck in order to draw her 3rd card. |
| draw pile | колода добору | Стопка карт обличчям донизу, з якої гравець бере карти на початку або під час свого ходу. | 5 | ok | form a new face-down Deck in order to draw her 3rd card. |
| Expansion | доповнення | Доповнення до базових ігор. | 1 | fix | Dominion: Seaside is an expansion to both Dominion and Dominion: Intrigue. |
| golem |  | Карта дії, яка дозволяє розкривати карти з колоди, доки не будуть знайдені дві карти дій, що не є Golem. | 7 | fix | Golem - Reveal cards from the top of your deck, one at a time, until you have revealed two Action cards that are not Golem. |
| hand | рука | Карти, які є у гравця на руках. | 4 | fix | These cards are the player’s hand. |
| herbalist |  | Карта дії, яка дає додаткову монету та додаткову покупку. | 8 | fix | Herbalist - When you play this, you get an extra coin to spend this turn, and may buy an additional card in your Buy phase. |
| philosopher's stone |  | Карта скарбів. | 8 | fix | Philosopher’s Stone - This is a Treasure card. |
| possession |  | Карта, яка дозволяє контролювати хід іншого гравця та отримувати зароблені ним карти. | 8 | ok | Possession - You are not taking a turn with the deck of the player to your left; that player is taking a turn, with you making the decisions and gaining the cards. |
| potion | зілля | Базова карта скарбів. | 9 | fix | Potion - This is a basic Treasure card. |
| Scrying Pool |  | Карта, яка дозволяє розкрити верхню карту колоди кожного гравця та вирішити, скинути її чи повернути назад. | 10 | fix | Scrying Pool - First you reveal the top card of each player's deck, and either have them discard it or have them put it back. |
| supply | запас | Відкриті стопки карт на столі. | 4 | fix | place the remaining Copper cards and all of the Silver cards and Gold cards in face-up piles in the Supply. |
| Transmute |  | Карта, яка не дає ефекту, якщо в руці немає карт для знищення. | 10 | fix | Transmute - If you have no cards left in hand to trash, you do not get anything. |
| University |  | Карта, яка дозволяє за бажанням отримати карту дії. | 10 | fix | University - Gaining an Action card is optional. |
| victory points | переможні очки | Очки, які гравець отримує за карти у своїй колоді наприкінці гри. | 8 | fix | Each player puts all of his cards into his Deck and counts the victory points on all the cards he has. |
| Vineyard |  | Карта перемоги, а не карта дії. | 10 | fix | Vineyard - This Kingdom card is a Victory card, not an Action card. |

### Verifier sample (15 NEW random accepted terms, seed 20261011, v2 sample excluded)

| term | translation_uk | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|---|
| herbalist |  | Карта дії, яка дає додаткову монету та додаткову покупку. | 8 | Herbalist - When you play this, you get an extra coin to spend this turn, and may buy an additional card in your Buy phase. | | | |
| Transmute |  | Карта, яка не дає ефекту, якщо в руці немає карт для знищення. | 10 | Transmute - If you have no cards left in hand to trash, you do not get anything. | | | |
| hand | рука | Карти, які є у гравця на руках. | 4 | These cards are the player’s hand. | | | |
| deck | колода | Усі карти гравця, що включають колоду добору, руку та скид. | 6 | Each player counts up his victory points on the cards in his entire Deck (which includes his hand and his Discard pile). | | | |
| draw pile | колода добору | Стопка карт обличчям донизу, з якої гравець бере карти на початку або під час свого ходу. | 5 | form a new face-down Deck in order to draw her 3rd card. | | | |
| possession |  | Карта, яка дозволяє контролювати хід іншого гравця та отримувати зароблені ним карти. | 8 | Possession - You are not taking a turn with the deck of the player to your left; that player is taking a turn, with you making the decisions and gaining the cards. | | | |
| philosopher's stone |  | Карта скарбів. | 8 | Philosopher’s Stone - This is a Treasure card. | | | |
| apothecary |  | Карта дії, яка дозволяє взяти карту. | 7 | Apothecary - You draw a card first. | | | |
| victory points | переможні очки | Очки, які гравець отримує за карти у своїй колоді наприкінці гри. | 8 | Each player puts all of his cards into his Deck and counts the victory points on all the cards he has. | | | |
| action phase | фаза дій | Перша фаза ходу, під час якої гравець може розіграти карту дії. | 6 | A) Action phase - the player may play an Action. | | | |
| alchemist |  | Карта дії, яка дозволяє взяти дві карти й зіграти додаткову карту дії. | 7 | Alchemist - When you play this, you draw two cards and may play an additional Action card this turn. | | | |
| supply | запас | Відкриті стопки карт на столі. | 4 | place the remaining Copper cards and all of the Silver cards and Gold cards in face-up piles in the Supply. | | | |
| apprentice |  | Карта дії, яка дозволяє взяти карти залежно від знищеної карти з руки. | 7 | Apprentice - If you do not have any cards left in hand to trash, you do not draw any cards. | | | |
| Vineyard |  | Карта перемоги, а не карта дії. | 10 | Vineyard - This Kingdom card is a Victory card, not an Action card. | | | |
| Scrying Pool |  | Карта, яка дозволяє розкрити верхню карту колоди кожного гравця та вирішити, скинути її чи повернути назад. | 10 | Scrying Pool - First you reveal the top card of each player's deck, and either have them discard it or have them put it back. | | | |

## Scythe

Proofreading: ok 0, fix 7, drop 2, unreviewed 0. Language check: 1 requests {'gemini-3.1-flash-lite': 1}, changed 1. Pages: from PDF text, differ from chunk page in 0, not found 32. Duplicates merged after: 0. Tokens by model: {'gemini-3.5-flash-lite': 41256, 'gemini-3.1-flash-lite': 693}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| encounter | зустріч | Подія, у якій можуть брати участь персонажі. | 5 | fix | Characters can engage in combat, can have encounters |
| expansion | доповнення | Доповнення до гри, яке додає нові фракції та збільшує кількість гравців. | 1 | fix | This expansion to Scythe adds 2 new factions to the original game, increasing the player count for Scythe as high as 7 players. |
| faction | фракція | П'ять фракцій, чиї персонажі сходяться на невеликій території. | 1 | fix | With characters from five factions converging onto a small but highly desired swath of land |
| mech | мех | Мініатюра, яка захищає робітників, розширює імперію та додає нові здібності. | 15 | fix | You can deploy mechs (miniatures) to protect your workers, expand your empire, and add new abilities to your character and other mechs. |
| meeple | міпл | Фігурки робітників, які розміщуються на ігровому полі. | 7 | fix | Your remaining 6 workers (meeples) go on the rectangles above the Produce action. |
| territory | територія | Ділянка, на якій може бути лише один жетон фракції. | 4 | fix | A territory can only have 1 faction token on it (1 Flag or 1 Trap). |
| upgrade | покращення | Дія, яка підвищує ефективність інфраструктури у вашій імперії. | 14 | fix | Upgrading improves the efficiency of the infrastructure in your growing empire. |

### Verifier sample (15 NEW random accepted terms, seed 20261011, v2 sample excluded)

| term | translation_uk | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|---|
| mech | мех | Мініатюра, яка захищає робітників, розширює імперію та додає нові здібності. | 15 | You can deploy mechs (miniatures) to protect your workers, expand your empire, and add new abilities to your character and other mechs. | | | |
| faction | фракція | П'ять фракцій, чиї персонажі сходяться на невеликій території. | 1 | With characters from five factions converging onto a small but highly desired swath of land | | | |
| meeple | міпл | Фігурки робітників, які розміщуються на ігровому полі. | 7 | Your remaining 6 workers (meeples) go on the rectangles above the Produce action. | | | |
| expansion | доповнення | Доповнення до гри, яке додає нові фракції та збільшує кількість гравців. | 1 | This expansion to Scythe adds 2 new factions to the original game, increasing the player count for Scythe as high as 7 players. | | | |

### Removed by noise filter

| term | reason |
|---|---|
| combat | generic word (explicit list) |
| combat | generic word (explicit list) |
| combat | generic word (explicit list) |
| combat | generic word (explicit list) |
| combat | generic word (explicit list) |
| combat | generic word (explicit list) |

## Pandemic

Proofreading: ok 0, fix 8, drop 2, unreviewed 0. Language check: 1 requests {'gemini-3.1-flash-lite': 1}, changed 8. Pages: from PDF text, differ from chunk page in 0, not found 0. Duplicates merged after: 0. Tokens by model: {'gemini-3.5-flash-lite': 42517, 'gemini-3.1-flash-lite': 1194}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| bio-terrorist | біотерорист | Гравець, який діє проти інших і намагається поширити інфекцію за допомогою п'ятої хвороби. | 5 | fix | This challenge pits one player, the Bio-Terrorist, against the others, seeking to create panic throughout the world with a 5 th disease. |
| cure | ліки | Гравці перемагають, щойно винайдуть ліки проти всіх чотирьох хвороб. | 7 | fix | The players win as soon as cures to all 4 diseas es are discovered. |
| discard pile | скид | Місце, куди потрапляють карти після їх розіграшу або скидання. | 7 | fix | After playing an Event card, discard it to the Player Discard Pile. |
| epidemic | епідемія | Подія, під час якої потрібно взяти карту з низу колоди інфекції, збільшити рівень інфекції та перетасувати скид інфекції, поклавши його зверху колоди. | 10 | fix | During the next infection step, draw only 1 Infection card, and draw it from the bottom of the Infection Deck. |
| hand limit | ліміт руки | Максимальна кількість карт, яку гравець може тримати в руці наприкінці свого ходу. | 8 | fix | Your hand limit applies immediately after getting a card from another player. |
| research station | дослідницька станція | Будівля, яку можна побудувати в місті, скинувши відповідну карту міста. | 6 | fix | Remove a Research Station in your city, discarding an Infection card whose color matches this city. |
| supply | запас | Місце, де зберігаються кубики хвороб та жетони дослідницьких станцій, що ще не введені в гру. | 8 | fix | Only 6 purification tokens are available in the supply for use at the beginning of the game. |
| treat disease | лікувати хворобу | Дія, під час якої гравець прибирає один кубик хвороби з поточного міста. | 8 | fix | The Medic removes all cubes, not 1, of the same color when doing the Treat Disease action. |

### Verifier sample (15 NEW random accepted terms, seed 20261011, v2 sample excluded)

| term | translation_uk | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|---|
| cure | ліки | Гравці перемагають, щойно винайдуть ліки проти всіх чотирьох хвороб. | 7 | The players win as soon as cures to all 4 diseas es are discovered. | | | |
| hand limit | ліміт руки | Максимальна кількість карт, яку гравець може тримати в руці наприкінці свого ходу. | 8 | Your hand limit applies immediately after getting a card from another player. | | | |
| supply | запас | Місце, де зберігаються кубики хвороб та жетони дослідницьких станцій, що ще не введені в гру. | 8 | Only 6 purification tokens are available in the supply for use at the beginning of the game. | | | |
| research station | дослідницька станція | Будівля, яку можна побудувати в місті, скинувши відповідну карту міста. | 6 | Remove a Research Station in your city, discarding an Infection card whose color matches this city. | | | |
| discard pile | скид | Місце, куди потрапляють карти після їх розіграшу або скидання. | 7 | After playing an Event card, discard it to the Player Discard Pile. | | | |
| epidemic | епідемія | Подія, під час якої потрібно взяти карту з низу колоди інфекції, збільшити рівень інфекції та перетасувати скид інфекції, поклавши його зверху колоди. | 10 | During the next infection step, draw only 1 Infection card, and draw it from the bottom of the Infection Deck. | | | |

## Wingspan

Proofreading: ok 2, fix 5, drop 2, unreviewed 0. Language check: 1 requests {'gemini-3.1-flash-lite': 1}, changed 1. Pages: from PDF text, differ from chunk page in 0, not found 0. Duplicates merged after: 0. Tokens by model: {'gemini-3.5-flash-lite': 29837, 'gemini-3.1-flash-lite': 689}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| bird tray | лоток для птахів | Це спеціальне місце на столі, де лежать відкриті карти птахів, доступні для добору. | 9 | ok | The cards available for you to draw are the 3 face-up cards on the bird tray and the top card of the bird deck. |
| birdfeeder | годівниця | Пристрій із кубиками, з якого гравці можуть брати їжу. | 6 | fix | Each card specifies whether you can take a food directly from the supply, or if you must use a die from the birdfeeder |
| deck | колода | Стопка карт, з якої гравці беруть карти під час гри. | 12 | ok | If the deck of goal cards is ever exhausted, shuffle the discards to form a new face-down deck. |
| egg | яйце | Компонент, який Автома збирає для отримання переможних очок. | 4 | fix | • 1 point for each egg it collected. |
| hand | рука | Карти, які гравець тримає в руці. | 5 | fix | Count the bird cards still in your hand at the end of the game. |
| hand limit | ліміт руки | Обмеження на кількість карт у руці гравця відсутнє. | 9 | fix | There is never any hand limit. |
| supply | запас | Загальний резерв компонентів, з якого гравці беруть ресурси або жетони. | 3 | fix | Draw 1 card from the face-down bird deck and place it face-down in the Automa’s supply. |

### Verifier sample (15 NEW random accepted terms, seed 20261011, v2 sample excluded)

| term | translation_uk | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|---|
| deck | колода | Стопка карт, з якої гравці беруть карти під час гри. | 12 | If the deck of goal cards is ever exhausted, shuffle the discards to form a new face-down deck. | | | |
| hand limit | ліміт руки | Обмеження на кількість карт у руці гравця відсутнє. | 9 | There is never any hand limit. | | | |
| egg | яйце | Компонент, який Автома збирає для отримання переможних очок. | 4 | • 1 point for each egg it collected. | | | |
| supply | запас | Загальний резерв компонентів, з якого гравці беруть ресурси або жетони. | 3 | Draw 1 card from the face-down bird deck and place it face-down in the Automa’s supply. | | | |
| hand | рука | Карти, які гравець тримає в руці. | 5 | Count the bird cards still in your hand at the end of the game. | | | |

### Removed by noise filter

| term | reason |
|---|---|
| round | generic word (explicit list) |

## The Witcher: Old World

Proofreading: ok 3, fix 2, drop 14, unreviewed 0. Language check: 1 requests {'gemini-3.1-flash-lite': 1}, changed 0. Pages: from PDF text, differ from chunk page in 0, not found 32. Duplicates merged after: 0. Tokens by model: {'gemini-3.5-flash-lite': 29665, 'gemini-3.1-flash-lite': 594}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| deck | колода | Колода, з якої гравець добирає карти на руку. | 18 | fix | Draw Card from your Action Deck until you have 3 Cards in your hand. |
| discard pile | скид | Скид містить карти, які гравець відкинув або витратив під час оплати вартості. | 19 | ok | When you take a new Card in this step, it goes directly into your hand (not your Discard Pile) |
| hand | рука | Карти на руці гравець використовує для комбінацій у бою та оплати нових карт. | 18 | ok | Draw Card from your Action Deck until you have 3 Cards in your hand. |
| Hand-Limit | ліміт руки | Максимальна кількість карт, яку гравець може тримати на руці; у цій грі він становить 7 карт. | 13 | ok | Your Hand-Limit is 7 Cards: if you have 7 Cards in your hand, and you are supposed to draw any number of additional Cards, stop drawing additional Cards; the effect is lost. |
| potion | зілля | Зілля, яке гравець отримує під час підвищення рівня алхімії. | 35 | fix | Important: Any time you advance your Alchemy level, immediately gains 1 Potion taken from the top of the Potion Deck. |

### Verifier sample (15 NEW random accepted terms, seed 20261011, v2 sample excluded)

| term | translation_uk | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|---|
| deck | колода | Колода, з якої гравець добирає карти на руку. | 18 | Draw Card from your Action Deck until you have 3 Cards in your hand. | | | |
| discard pile | скид | Скид містить карти, які гравець відкинув або витратив під час оплати вартості. | 19 | When you take a new Card in this step, it goes directly into your hand (not your Discard Pile) | | | |
| hand | рука | Карти на руці гравець використовує для комбінацій у бою та оплати нових карт. | 18 | Draw Card from your Action Deck until you have 3 Cards in your hand. | | | |

### Removed by noise filter

| term | reason |
|---|---|
| Combat | generic word (explicit list) |
| combat | generic word (explicit list) |
| Combat | generic word (explicit list) |
