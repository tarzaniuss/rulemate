# Glossary experiment (outside the product)

Run: `runs/2026-10-10_glossary_experiment/`. Per game: candidates without LLM (top 60) -> 2 requests (role content) -> verbatim-quote check (>= 80% of quote words, `verify_quote`). Numbers below come from `results.json`.

| game | chunks | candidates | selected by model | accepted | rejected (no verified quote) |
|---|---|---|---|---|---|
| Catan | 192 | 60 | 9 | 8 | 1 |
| Dominion | 113 | 60 | 17 | 17 | 0 |
| Pandemic | 130 | 60 | 9 | 9 | 0 |
| Carcassonne | 77 | 60 | 15 | 14 | 1 |
| Wingspan | 73 | 60 | 10 | 7 | 3 |
| Scythe | 115 | 60 | 12 | 12 | 0 |
| The Witcher: Old World | 87 | 60 | 10 | 10 | 0 |
| Rules UNO Colors Rule Mattel | 9 | 29 | 3 | 3 | 0 |

Total: accepted 80, rejected 5, selected 85.

## Catan

Candidates 60; selected 9; accepted 8; rejected 1.
- request 1: n_candidates=30, n_fragments=8, request_tokens=2008, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=False, prompt_tokens=2019, completion_tokens=490
- request 2: n_candidates=30, n_fragments=9, request_tokens=2497, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=False, prompt_tokens=2589, completion_tokens=423

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | quote |
|---|---|---|---|---|
| Longest Road | Найдовший шлях | Спеціальна карта, яку отримує гравець за побудову найдовшої неперервної дороги. | 2 | 2 special cards: “Longest Road” & “Largest Army” |
| Largest Army | Найбільше вісько | Спеціальна карта, що дістається гравцю, який зіграв найбільше карт лицарів. | 2 | 2 special cards: “Longest Road” & “Largest Army” |
| Distance Rule |  | Правило, яке забороняє будувати поселення занадто близько одне до одного. | 4 | you must still obey the “distance rule” from basic Settlers |
| Shipping Route |  | Морський шлях із кораблів, який дозволяє досягати нових островів. | 4 | If your shipping route reaches a coastline, you can then build a new settlement on that coast |
| Coast | Узбережжя | Ділянка суходолу, де гекс місцевості межує з морем. | 6 | When a terrain hex borders on the sea (i.e., a frame piece), it is called a “coast.” |
| Harbors | Гавані | Спеціальні місця, які дозволяють вигідніше обмінювати ресурси. | 10 | Harbors: You need 10 harbor tokens: 5 special 2:1 (one for each resource) and 5 generic 3:1. |
| Robber | Розбійник | Фігура, яку на початку гри розміщують у пустелі. | 12 | Place the robber in the desert. |
| Set-up phase | Фаза підготовки | Початковий етап гри, під час якого гравці розміщують свої перші поселення та дороги. | 12 | Begin the “set-up phase” after you build the game map |

### Manual check sample (10 random accepted terms)

| term | definition_uk | page | quote | правильно? (заповнить перевіряючий) |
|---|---|---|---|---|
| Harbors | Спеціальні місця, які дозволяють вигідніше обмінювати ресурси. | 10 | Harbors: You need 10 harbor tokens: 5 special 2:1 (one for each resource) and 5 generic 3:1. | |
| Largest Army | Спеціальна карта, що дістається гравцю, який зіграв найбільше карт лицарів. | 2 | 2 special cards: “Longest Road” & “Largest Army” | |
| Set-up phase | Початковий етап гри, під час якого гравці розміщують свої перші поселення та дороги. | 12 | Begin the “set-up phase” after you build the game map | |
| Longest Road | Спеціальна карта, яку отримує гравець за побудову найдовшої неперервної дороги. | 2 | 2 special cards: “Longest Road” & “Largest Army” | |
| Distance Rule | Правило, яке забороняє будувати поселення занадто близько одне до одного. | 4 | you must still obey the “distance rule” from basic Settlers | |
| Robber | Фігура, яку на початку гри розміщують у пустелі. | 12 | Place the robber in the desert. | |
| Shipping Route | Морський шлях із кораблів, який дозволяє досягати нових островів. | 4 | If your shipping route reaches a coastline, you can then build a new settlement on that coast | |
| Coast | Ділянка суходолу, де гекс місцевості межує з морем. | 6 | When a terrain hex borders on the sea (i.e., a frame piece), it is called a “coast.” | |

### Rejected

| term | reason |
|---|---|
| Maritime Trade | quote not verified (<80% of words in the fragments) |

<details><summary>Candidates</summary>

Pirate; Trade; Catan; seTTlemenTs; Build; Victory Points; Distance Rule; Ships; White; Robber; The Pirate; harbors; Longest Road; Resource; Settlement; Development Cards; Set-up Phase; almanac; Building; Ship; Largest Army; Resources; Gold; CoasT; Victory Point; Longest Trade Route; Set; Intersections; Settlers; Forgotten Tribe; Special Victory Points; Knight; Shipping Route; Set-up; Terrain Hexes; Colony; Seafarers; Scenarios; Resource Production; Longest; Maritime Trade; Special Victory; Starting; Knight Cards; Type; Base; Resource Cards; Dice; Resource Card; Cloth; Red; Harbor Tokens; Building Costs; Total; Illustration A; Game Components; Value; PREPARATION; Variable; The Merchant

</details>

## Dominion

Candidates 60; selected 17; accepted 17; rejected 0.
- request 1: n_candidates=30, n_fragments=9, request_tokens=2850, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=False, prompt_tokens=2756, completion_tokens=523
- request 2: n_candidates=30, n_fragments=8, request_tokens=2503, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=False, prompt_tokens=2454, completion_tokens=1136

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | quote |
|---|---|---|---|---|
| Curse | Прокляття | Карта, яка дає штрафні очки наприкінці гри. | 7 | Each other player gains a Curse. |
| Potion | Зілля | Особливий тип карти скарбів, що використовується для придбання алхімічних карт. | 7 | Put the revealed Coppers and Potions into your hand. |
| Duration |  | Тип карт, які залишаються в грі та діють протягом наступного ходу. | 8 | Illustration: 2 Action - Duration Marcel-André Casasola-Merkle © 2009 Rio Grande Games |
| Kingdom cards | Карти Королівства | Набір різноманітних карт із унікальними здібностями, які формують колоду для кожної партії. | 2 | You will need the Treasure cards, Victory cards, Curse cards, and Trash card from either Dominion or Dominion: Intrigue to play with this expansion. |
| Treasure card | Карта скарбів | Карта, яку гравець розігрує у фазі купівлі заради монет. | 7 | choose a Treasure card you have in play, and put that card on your deck. |
| Supply | Запас | Спільна колода або стопка карт, з якої гравці беруть нові карти під час покупки. | 10 | Decide to trash the Estate from your hand and Gain a Smithy from the supply |
| Trash | Скиз / Викинути | Видалення карти з гри на спеціальну стопку викинутих карт. | 10 | You decide to trash the Estate from your hand and Gain a Smithy |
| Gain | Отримати | Додавання нової карти до своєї стопки скиду із загального запасу. | 10 | Gain a Smithy from the supply |
| Buy | Купівля | Фаза або дія, під час якої гравець витрачає монети, щоб придбати нову карту. | 10 | You have 4 Coins in your hand for the Buy phase. |
| Coins | Монети | Валюта в грі, яка використовується для покупки нових карт. | 10 | You have 4 Coins in your hand for the Buy phase. |
| Attack | Атака | Властивість певної карти, яка шкодить іншим гравцям під час ходу. | 9 | If you make another player play an Attack via Possession, that Attack will hit you like it would normally. |
| Island | Острів | Особлива карта, яка є одночасно картою дії та перемоги і відкладається на спеціальний планшет. | 8 | Island is both an Action card and a Victory card. |
| Possession |  | Карта або ефект, що дозволяє керувати ходом іншого гравця. | 6 | During her Action phase, she plays Possession. |
| Copper | Мідь | Базова карта скарбу, що дає одну монету. | 1 | 60 Copper cards |
| Estate | Маєток | Базова карта перемоги вартістю в очки наприкінці гри. | 1 | 24 Estate cards |
| Philosopher’s Stone |  | Карта скарбу, вартість якої залежить від загальної кількості карт у вашій колоді та скиді. | 6 | First, she plays Philosopher’s Stone to her play area. |
| Throne Room |  | Карта дії, що дозволяє зіграти карту з руки двічі. | 8 | If you Throne Room an Island, set aside the Island and a card from your hand |

### Manual check sample (10 random accepted terms)

| term | definition_uk | page | quote | правильно? (заповнить перевіряючий) |
|---|---|---|---|---|
| Island | Особлива карта, яка є одночасно картою дії та перемоги і відкладається на спеціальний планшет. | 8 | Island is both an Action card and a Victory card. | |
| Buy | Фаза або дія, під час якої гравець витрачає монети, щоб придбати нову карту. | 10 | You have 4 Coins in your hand for the Buy phase. | |
| Attack | Властивість певної карти, яка шкодить іншим гравцям під час ходу. | 9 | If you make another player play an Attack via Possession, that Attack will hit you like it would normally. | |
| Duration | Тип карт, які залишаються в грі та діють протягом наступного ходу. | 8 | Illustration: 2 Action - Duration Marcel-André Casasola-Merkle © 2009 Rio Grande Games | |
| Copper | Базова карта скарбу, що дає одну монету. | 1 | 60 Copper cards | |
| Trash | Видалення карти з гри на спеціальну стопку викинутих карт. | 10 | You decide to trash the Estate from your hand and Gain a Smithy | |
| Gain | Додавання нової карти до своєї стопки скиду із загального запасу. | 10 | Gain a Smithy from the supply | |
| Curse | Карта, яка дає штрафні очки наприкінці гри. | 7 | Each other player gains a Curse. | |
| Philosopher’s Stone | Карта скарбу, вартість якої залежить від загальної кількості карт у вашій колоді та скиді. | 6 | First, she plays Philosopher’s Stone to her play area. | |
| Treasure card | Карта, яку гравець розігрує у фазі купівлі заради монет. | 7 | choose a Treasure card you have in play, and put that card on your deck. | |

<details><summary>Candidates</summary>

Deck; Supply; Discard; Dominion; Curse; Trash; Treasure; Gain; Tracy; the Supply; BUY PHASE; CLEAN-UP PHASE; Silver; Buy; Reveal; Coins; Potion; Pirate Ship; TREASURE CARDS; Victory; Bridge; Attack; Costs; Island; KINGDOM CARDS; Draw; Coppers; Possession; ACTION PHASE; Copper; Kingdom; Put; Treasures; Great Hall; Clean; Clean-up; Seaside; Village; Duration; Look at; Alchemy; Set Aside; Vineyard; Philosopher’s Stone; Coin; Throne Room; Gardens; Secret; Gold; Golds; Lighthouse; Basic; Tyler; CURSE CARDS; Rio Grande Games; Estate; Intrigue; Mining Village; Secret Chamber; Bazaar

</details>

## Pandemic

Candidates 60; selected 9; accepted 9; rejected 0.
- request 1: n_candidates=30, n_fragments=9, request_tokens=2196, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=False, prompt_tokens=2111, completion_tokens=577
- request 2: n_candidates=30, n_fragments=8, request_tokens=2225, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=False, prompt_tokens=2146, completion_tokens=455

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | quote |
|---|---|---|---|---|
| Bio-Terrorist |  | Окрема роль у грі, яка грає проти інших учасників, виконує власні дії та використовує картки зараження замість карток гравців. | 5 | The Bio-Terrorist takes a turn after each player’s turn (after that player Infects Cities). |
| Infection Discard Pile |  | Стопка скидання карток зараження, куди потрапляють використані під час гри картки. | 5 | The Bio-Terrorist uses Infection cards (not Player cards) during play, discarding them to the Infection Discard Pile. |
| Virulent Strain |  | Особливий складніший варіант хвороби в грі, для лікування якого потрібна більша кількість відповідних карток. | 3 | If the Virulent Strain has not been cured, you need 1 more Virulent Strain City card to Discover a Cure for it. |
| Sabotage |  | Дія, яка дозволяє прибрати дослідницьку станцію з міста та повернути її в запас, скинувши відповідну картку зараження. | 6 | Remove a Research Station in your city, discarding an Infection card whose color matches this city. |
| Outbreaks |  | Подія, коли хвороба поширюється на сусідні міста під час епідемії чи зараження. | 7 | Anna moves the outbreaks marker forward 1 more spa ce. |
| Epidemic | Епідемія | Карта, що викликає різке погіршення ситуації в грі та прискорює поширення хвороб. | 6 | It is rare but possible to draw 2 Epidemic cards at once. |
| Infection Deck | Колода заражень | Колода, з якої беруться карти для визначення міст, де з'являються нові кубики хвороб. | 6 | When doing these steps, remember to draw from the bottom of the Infection Deck and to then reshuffle only the Infection Discard Pile |
| Research Station | Наукова станція | Місце на полі, де гравці можуть розробляти ліки від хвороб. | 5 | Anna (4) Discovers a Cure, discarding her 4 black cards at the Chennai research station. |
| Scientist | Вчений | Одна з ролей у грі, якій потрібно менше карт для створення ліків. | 5 | However, Anna is the Scientist and needs to discard only 4 cards of the same color to cure the corresponding disease. |

### Manual check sample (10 random accepted terms)

| term | definition_uk | page | quote | правильно? (заповнить перевіряючий) |
|---|---|---|---|---|
| Epidemic | Карта, що викликає різке погіршення ситуації в грі та прискорює поширення хвороб. | 6 | It is rare but possible to draw 2 Epidemic cards at once. | |
| Research Station | Місце на полі, де гравці можуть розробляти ліки від хвороб. | 5 | Anna (4) Discovers a Cure, discarding her 4 black cards at the Chennai research station. | |
| Outbreaks | Подія, коли хвороба поширюється на сусідні міста під час епідемії чи зараження. | 7 | Anna moves the outbreaks marker forward 1 more spa ce. | |
| Infection Discard Pile | Стопка скидання карток зараження, куди потрапляють використані під час гри картки. | 5 | The Bio-Terrorist uses Infection cards (not Player cards) during play, discarding them to the Infection Discard Pile. | |
| Scientist | Одна з ролей у грі, якій потрібно менше карт для створення ліків. | 5 | However, Anna is the Scientist and needs to discard only 4 cards of the same color to cure the corresponding disease. | |
| Virulent Strain | Особливий складніший варіант хвороби в грі, для лікування якого потрібна більша кількість відповідних карток. | 3 | If the Virulent Strain has not been cured, you need 1 more Virulent Strain City card to Discover a Cure for it. | |
| Infection Deck | Колода, з якої беруться карти для визначення міст, де з'являються нові кубики хвороб. | 6 | When doing these steps, remember to draw from the bottom of the Infection Deck and to then reshuffle only the Infection Discard Pile | |
| Sabotage | Дія, яка дозволяє прибрати дослідницьку станцію з міста та повернути її в запас, скинувши відповідну картку зараження. | 6 | Remove a Research Station in your city, discarding an Infection card whose color matches this city. | |
| Bio-Terrorist | Окрема роль у грі, яка грає проти інших учасників, виконує власні дії та використовує картки зараження замість карток гравців. | 5 | The Bio-Terrorist takes a turn after each player’s turn (after that player Infects Cities). | |

<details><summary>Candidates</summary>

City; DISEASES; Bio-Terrorist; Epidemic; Strain; Disease; Outbreaks; Infection; The Bio-Terrorist; Deck; Event Cards; Anna; Mutation; Infections; Terrorist; Move; Bio; Pandemic; Place; Event; Purple; EPIDEMIC CARDS; CITIES; Infection Deck; Marker; The City; Virulent Strain; Cure; Virulent; Cairo; Infection Rate; Events; Infection Rate Marker; Remove; Research; Discard Pile; Role; Infection Card; AlBACete; ROLES; Infection Discard Pile; BIO-TERRORIST CHALLENGE; Purify Water; Black; Effect; Scientist; Atlanta; Design; Use; HAND LIMIT; Infection Cards; Alicante; Rate Effect; Yellow; Istanbul; Infect; In the InfectIon; Research Station; Discover a Cure; Infection Discard

</details>

## Carcassonne

Candidates 60; selected 15; accepted 14; rejected 1.
- request 1: n_candidates=30, n_fragments=10, request_tokens=2113, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=True, prompt_tokens=4138, completion_tokens=960
- request 2: n_candidates=30, n_fragments=7, request_tokens=1819, model=openai/gpt-oss-120b, provider=groq, fallback=False, retried=False, prompt_tokens=1824, completion_tokens=1356

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | quote |
|---|---|---|---|---|
| Island |  | Острів — це елемент ігрового поля, який разом з іншими об'єктами може завершитися та принести переможні очки або дозволити повернути фігурки. | 6 | After a Bridge, Island, Sea Region or Market is completed and evaluated, all Islanders present at the completed feature are returned to their owner’s supply |
| Market |  | Ринок — це ігровий об'єкт, за завершення якого гравці отримують відповідні нагороди чи жетони кораблів. | 5 | If several Markets are completed simultaneously, each player will receive the Ship token(s) they are owed in clockwise order from the active player. |
| Dragon |  | Дракон — це фігурка з доповнення, яка переміщується після розіграшу спеціальних тайлів. | 2 | Unlike Volcano tiles, you are allowed to place a meeple on a Dragon tile. Then... the dragon moves ! |
| Fisherman |  | Рибалка — це один із типів меплів (острів'ян), яких гравці розміщують на спеціальних ділянках. | 6 | Red places the Sea tile and a Fisherman. |
| Volcano |  | Вулкан — це особливий тип тайла з доповнення, на який не можна виставляти меплів. | 2 | Volcano tiles are placed exactly like those in the base game, except you may not place a meeple on a Volcano tile. |
| Ship token |  | Токен корабля показує, які товари треба доставити, щоб отримати зазначені очки. | 2 | They indicate which Wares must be delivered in order to score the indicated points. |
| Wares | товари | Товари – це різні ресурси (банани, ракушки, риба), які потрібно доставляти за допомогою токенів корабля. | 2 | They indicate which Wares must be delivered in order to score the indicated points. |
| Meeple | фішка | Фішка – це фігурка гравця, яку розміщують на доріжках, містах, монастирях тощо. | 2 | Finally, we have the meeples. |
| Bridge | міст | Міст – компонент плитки, який з’єднує частини острова або регіону моря. | 2 | They feature bridges with shells |
| Fishing boat token |  | Токен рибальського човна використовується для позначення рибальських дій у грі. | 2 | 19 Fishing boat tokens |
| Banana Picker |  | Банановий збирач – роль, яку може виконувати острівний житель, збираючи банани. | 2 | Each Islander can serve as a Banana Picker, a Shell Collector, a Fisherman or a Merchant. |
| Fairy | фея | Фея – персонаж, перед яким дракон боїться і не може його з’їсти. | 3 | The dragon is afraid of the fairy |
| Monastery | монастир | Монастир – частина плитки, яку можна зайняти фішкою, і він завершується, коли оточує його плитки. | 1 | Monastery in a city: If you choose to place a meeple on this tile, you must choose whether to place it in the city, on the monastery, or in the field. |
| Tunnel | тунель | Тунель – спеціальна доріжка, де два сегменти дороги всередині вважаються однією сполученою дорогою. | 1 | Tunnel: The two road segments that proceed through the tunnel are part of a single connected road. |

### Manual check sample (10 random accepted terms)

| term | definition_uk | page | quote | правильно? (заповнить перевіряючий) |
|---|---|---|---|---|
| Monastery | Монастир – частина плитки, яку можна зайняти фішкою, і він завершується, коли оточує його плитки. | 1 | Monastery in a city: If you choose to place a meeple on this tile, you must choose whether to place it in the city, on the monastery, or in the field. | |
| Market | Ринок — це ігровий об'єкт, за завершення якого гравці отримують відповідні нагороди чи жетони кораблів. | 5 | If several Markets are completed simultaneously, each player will receive the Ship token(s) they are owed in clockwise order from the active player. | |
| Banana Picker | Банановий збирач – роль, яку може виконувати острівний житель, збираючи банани. | 2 | Each Islander can serve as a Banana Picker, a Shell Collector, a Fisherman or a Merchant. | |
| Island | Острів — це елемент ігрового поля, який разом з іншими об'єктами може завершитися та принести переможні очки або дозволити повернути фігурки. | 6 | After a Bridge, Island, Sea Region or Market is completed and evaluated, all Islanders present at the completed feature are returned to their owner’s supply | |
| Tunnel | Тунель – спеціальна доріжка, де два сегменти дороги всередині вважаються однією сполученою дорогою. | 1 | Tunnel: The two road segments that proceed through the tunnel are part of a single connected road. | |
| Volcano | Вулкан — це особливий тип тайла з доповнення, на який не можна виставляти меплів. | 2 | Volcano tiles are placed exactly like those in the base game, except you may not place a meeple on a Volcano tile. | |
| Ship token | Токен корабля показує, які товари треба доставити, щоб отримати зазначені очки. | 2 | They indicate which Wares must be delivered in order to score the indicated points. | |
| Wares | Товари – це різні ресурси (банани, ракушки, риба), які потрібно доставляти за допомогою токенів корабля. | 2 | They indicate which Wares must be delivered in order to score the indicated points. | |
| Fisherman | Рибалка — це один із типів меплів (острів'ян), яких гравці розміщують на спеціальних ділянках. | 6 | Red places the Sea tile and a Fisherman. | |
| Dragon | Дракон — це фігурка з доповнення, яка переміщується після розіграшу спеціальних тайлів. | 2 | Unlike Volcano tiles, you are allowed to place a meeple on a Dragon tile. Then... the dragon moves ! | |

### Rejected

| term | reason |
|---|---|
| Sea Regions | quote not verified (<80% of words in the fragments) |

<details><summary>Candidates</summary>

Tile; Ship; Sea Region; Wares; Island; Meeple; Carcassonne; Bridge; Islanders; Fishing Boat; Ships; Sea; Market; Sea Regions; Dragon; SCORING; Stables; HARVEST TOKENS; Farmers; Harvest; Princess; THE DRAGON; Z-Man Games; Markets; Red; Blue; Fish; MAGIC PORTAL; Islander; The Island; The Ship; PATHS; complete; Start; Land; Animals; Monasteries; A Fisherman; The Islander; Klaus-Jürgen Wrede; Banana; Fishing; Dale; Green; Fisherman; THE FAIRY; Volcano; Bananas; CARCASSONE; Islands; Place a tile; Shell; Bridges; Shells; Z-Man; Builder; Large; The Fields; WINNER; Tile This

</details>

## Wingspan

Candidates 60; selected 10; accepted 7; rejected 3.
- request 1: n_candidates=30, n_fragments=7, request_tokens=3099, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=False, prompt_tokens=3077, completion_tokens=482
- request 2: n_candidates=30, n_fragments=8, request_tokens=2491, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=False, prompt_tokens=2489, completion_tokens=563

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | quote |
|---|---|---|---|---|
| Automa Cards |  | Спеціальні карти штучного інтелекту, які тягнуть під час ходу Автоми для визначення її дій. | 3 | On the Automa´s turn, draw a single card from the Automa deck and place it face up on top of any previously revealed Automa cards |
| Reset |  | Дія, яка дозволяє перекинути кубики в годівниці. | 5 | If there is only one die face showing at the beginning of this action, you may reset the birdfeeder and then take all the invertebrates. |
| ONCE BETWEEEN TURNS |  | Властивість карти птаха, яку можна активувати один раз у проміжку між вашими ходами, коли інший гравець виконує певну дію. | 8 | When another player takes the “lay eggs” action, this bird lays 1 on another bird with a [specific type of] nest. |
| ROUND END |  | Властивість птаха або ціль, яка спрацьовує або підраховується наприкінці поточного раунду. | 10 | This bird counts double toward the end-of-round goal, if it qualifies for the goal. |
| Automa | Автома | Штучний суперник для соло-гри, з яким ви змагаєтеся за правилами розширення. | 1 | an artificial opponent, called the Automa. |
| WHEN PLAYED |  | Властивість, яка застосовується лише один раз у момент розігрування птаха з руки. | 6 | If the bird has a power that reads, “WHEN PLAYED,” you may use that power. |
| ONCE BETWEEN TURNS |  | Властивість, яку можна використати один раз між ходами інших гравців. | 6 | ONCE BETWEEN TURNS: |

### Manual check sample (10 random accepted terms)

| term | definition_uk | page | quote | правильно? (заповнить перевіряючий) |
|---|---|---|---|---|
| WHEN PLAYED | Властивість, яка застосовується лише один раз у момент розігрування птаха з руки. | 6 | If the bird has a power that reads, “WHEN PLAYED,” you may use that power. | |
| Automa Cards | Спеціальні карти штучного інтелекту, які тягнуть під час ходу Автоми для визначення її дій. | 3 | On the Automa´s turn, draw a single card from the Automa deck and place it face up on top of any previously revealed Automa cards | |
| ROUND END | Властивість птаха або ціль, яка спрацьовує або підраховується наприкінці поточного раунду. | 10 | This bird counts double toward the end-of-round goal, if it qualifies for the goal. | |
| Automa | Штучний суперник для соло-гри, з яким ви змагаєтеся за правилами розширення. | 1 | an artificial opponent, called the Automa. | |
| ONCE BETWEEN TURNS | Властивість, яку можна використати один раз між ходами інших гравців. | 6 | ONCE BETWEEN TURNS: | |
| Reset | Дія, яка дозволяє перекинути кубики в годівниці. | 5 | If there is only one die face showing at the beginning of this action, you may reset the birdfeeder and then take all the invertebrates. | |
| ONCE BETWEEEN TURNS | Властивість карти птаха, яку можна активувати один раз у проміжку між вашими ходами, коли інший гравець виконує певну дію. | 8 | When another player takes the “lay eggs” action, this bird lays 1 on another bird with a [specific type of] nest. | |

### Rejected

| term | reason |
|---|---|
| WHEN ACTIVATED | quote not verified (<80% of words in the fragments) |
| Brown Powers | quote not verified (<80% of words in the fragments) |
| Goal Board | quote not verified (<80% of words in the fragments) |

<details><summary>Candidates</summary>

Bird; Birds; <br>; WHEN ACTIVATED; The Automa; Automa; Gain; Wingspan; Draw; Bird Powers; PLACE; Eggs; bonus cards; WHEN PLAYED; ROUND END; Discard; Lay; Nest; Count; lay eggs; End-of; Bird Cards; End-of-Round Goals; Choose; APPENDIX; Activate; gain food; Common; Sparrow; draw cards; Woodpecker; Current Round; Remove; Game-end Scoring; Automa’s; Eurasian; ONCE BETWEEEN TURNS; ONCE BETWEEN TURNS; PLAY A BIRD; Brown Powers; Automa Cards; Goal Board; Reset; Steal; European; END OF THE ROUND; Food from the supply; Gull; Northern; Other Powers; Star; W I N G S P A N; End-of-round Goal; The Automa’s; Normal; Option; Components; Goal Scoring; Card-Drawing Powers; Cartographer

</details>

## Scythe

Candidates 60; selected 12; accepted 12; rejected 0.
- request 1: n_candidates=30, n_fragments=6, request_tokens=1901, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=False, prompt_tokens=1850, completion_tokens=248
- request 2: n_candidates=30, n_fragments=7, request_tokens=1887, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=False, prompt_tokens=1842, completion_tokens=887

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | quote |
|---|---|---|---|---|
| Airship |  | Це новий унікальний тип юніта, який пересувається за допомогою дії переміщення, ігноруючи річки та озера, але ніколи не контролює території. | 2 | An airship is a new type of unit that is distinctly different from characters, mechs, and workers. |
| Portals |  | Особливі клітинки з рожевою рамкою, перехід між якими зараховується як рух на одну звичайну клітинку. | 4 | The spaces with pink borders are portals and are considered adjacent to one another for movement. |
| Workers | Робітники | Це компоненти гравців, які виробляють ресурси та допомагають розвивати інфраструктуру на полі. | 1 | Players explore and conquer territory, enlist new recruits, produce resources and workers, build structures, and deploy monstrous mechs. |
| Popularity | Популярність | Один із ключових показників у грі, який впливає на загальний успіх та визначає багатство і вплив вашої фракції. | 1 | In Scythe, each player represents a character attempting to make their faction the richest and most powerful in Eastern Europa. |
| Mechs | Мехи | Величезні бойові машини, які гравці розгортають на полі під час партії. | 1 | Players explore and conquer territory, enlist new recruits, produce resources and workers, build structures, and deploy monstrous mechs. |
| Seekers |  | Фігурки персонажів гравців, які пересуваються картою та виконують різні дії на локаціях. | 4 | When you place your action token on the Move section of your player mat, you may move both Seekers in one of two ways |
| Trap |  | Спеціальний об'єкт на території, який може накласти штраф на опонента. | 6 | An opponent may build a structure on a territory with a Trap. |
| Trophies |  | Особливі нагороди, за допомогою яких гравці наближають завершення турніру та перемогу. | 7 | When a turn ends with one or more players having earned their 4th trophy, the tournament enters its grand finale: |
| Mine | Шахта | Одна з будівель у грі, яка має особливі правила щодо тунельних територій. | 19 | A Mine does not count as a tunnel for this purpose. |
| Friendship | Дружба | Додатковий показник, який використовується для визначення переможця у разі нічиєї. | 7 | the winner is determined by whoever has more friendship. |
| Pomme |  | Країна або світ, де розгортаються події гри та за звання правителя якої змагаються учасники. | 7 | and the new ruler of Pomme! |
| Player Mat | Планшет гравця | Планшет, на який учасники виставляють жетони дій для виконання різних завдань і пересування. | 4 | When you place your action token on the Move section of your player mat, you may move both Seekers in one of two ways |

### Manual check sample (10 random accepted terms)

| term | definition_uk | page | quote | правильно? (заповнить перевіряючий) |
|---|---|---|---|---|
| Mine | Одна з будівель у грі, яка має особливі правила щодо тунельних територій. | 19 | A Mine does not count as a tunnel for this purpose. | |
| Trap | Спеціальний об'єкт на території, який може накласти штраф на опонента. | 6 | An opponent may build a structure on a territory with a Trap. | |
| Workers | Це компоненти гравців, які виробляють ресурси та допомагають розвивати інфраструктуру на полі. | 1 | Players explore and conquer territory, enlist new recruits, produce resources and workers, build structures, and deploy monstrous mechs. | |
| Popularity | Один із ключових показників у грі, який впливає на загальний успіх та визначає багатство і вплив вашої фракції. | 1 | In Scythe, each player represents a character attempting to make their faction the richest and most powerful in Eastern Europa. | |
| Portals | Особливі клітинки з рожевою рамкою, перехід між якими зараховується як рух на одну звичайну клітинку. | 4 | The spaces with pink borders are portals and are considered adjacent to one another for movement. | |
| Pomme | Країна або світ, де розгортаються події гри та за звання правителя якої змагаються учасники. | 7 | and the new ruler of Pomme! | |
| Mechs | Величезні бойові машини, які гравці розгортають на полі під час партії. | 1 | Players explore and conquer territory, enlist new recruits, produce resources and workers, build structures, and deploy monstrous mechs. | |
| Friendship | Додатковий показник, який використовується для визначення переможця у разі нічиєї. | 7 | the winner is determined by whoever has more friendship. | |
| Seekers | Фігурки персонажів гравців, які пересуваються картою та виконують різні дії на локаціях. | 4 | When you place your action token on the Move section of your player mat, you may move both Seekers in one of two ways | |
| Player Mat | Планшет, на який учасники виставляють жетони дій для виконання різних завдань і пересування. | 4 | When you place your action token on the Move section of your player mat, you may move both Seekers in one of two ways | |

<details><summary>Candidates</summary>

Power; Player Mat; Scythe; Resources; Move; Workers; COMBAT; Factory; THE FACTORY; Popularity; space; Mechs; Pie Fight; CHARACTER; Portals; Seekers; CONTROL; DELIVERY; Produce; Trap; Mat; Mech; BUILD; Stars; MOVEMENT; Mine; Make; Pomme; Lakes; Faction Mat; QUESTS; REVEAL; Airships; END; Structure; Trophies; Pie; ENLIST; Nordic; Upgrade; ENCOUNTERS; Polania; Recruit; Saxony; My Little Scythe; Objective; CHARACTERS; Quest; Airship; Seeker; Seek; Friendship; DEPLOY; TOP-ROW ACTIONS; END-GAME SCORING; Trade; Controlled; Moving; FACTORY CARDS; MOVE ACTION

</details>

## The Witcher: Old World

Candidates 60; selected 10; accepted 10; rejected 0.
- request 1: n_candidates=30, n_fragments=8, request_tokens=1734, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=False, prompt_tokens=1724, completion_tokens=542
- request 2: n_candidates=30, n_fragments=8, request_tokens=2053, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=False, prompt_tokens=2048, completion_tokens=692

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | quote |
|---|---|---|---|---|
| Active Player |  | Гравець, який зараз робить свій хід. | 21 | The Player to the right of the Active Player becomes the Player controlling the Monster. |
| Dice Poker |  | Азартна гра в кості, у якій кидають кубики та можуть один раз перекинути їх заради золота. | 32 | You start a game of Dice Poker as normal – you pay 1 Gold, roll 5 Dice, and then you may perform one reroll of any number of those Dice. |
| Life Pool |  | Запас життів монстра, який створюється перед бійкою з колоди карт бою. | 21 | Before the Fight, the Player controlling the Monster creates Monster’s Life Pool. |
| Connected Location |  | Сусідня локація, до якої можна переміститися з поточної. | 12 | To Move: Discard a Card from your hand to move your miniature to a Connected Location. |
| Wager |  | Необов'язкова ставка золотом проти банку на бійку, що відбувається. | 21 | Player places a Wager against the “bank”, not one of the other Witchers. |
| Specialty |  | Це унікальна здібність вашого відьмака, яка залежить від обраної школи та дає особливі переваги під час гри. | 10 | The rightmost Attribute - Specialty - is unique; it is determined by the Witcher school you choose during setup: |
| Location Tokens |  | Спеціальні жетони, які лежать біля ігрового поля та вказують, де саме перебувають монстри. | 11 | Location Tokens are kept face-down near the Board. |
| Potions | Зілля | Магічні відвари, які відьмак може пити під час бою, підвищуючи свій рівень алхімії. | 11 | Keep your unused Potions face up near your Player Board. |
| School of the Bear – Armor |  | Спеціальність Школи Ведмедя, яка дозволяє брати карти з колоди або підіймати рівень щита, коли той дорівнює нулю. | 34 | School of the Bear – Armor |
| School of the Griffin – Magic |  | Спеціальність Школи Грифона, яка дає змогу взаємодіяти з скидом та розігрувати магічні здібності. | 34 | School of the Griffin – Magic |

### Manual check sample (10 random accepted terms)

| term | definition_uk | page | quote | правильно? (заповнить перевіряючий) |
|---|---|---|---|---|
| School of the Griffin – Magic | Спеціальність Школи Грифона, яка дає змогу взаємодіяти з скидом та розігрувати магічні здібності. | 34 | School of the Griffin – Magic | |
| Location Tokens | Спеціальні жетони, які лежать біля ігрового поля та вказують, де саме перебувають монстри. | 11 | Location Tokens are kept face-down near the Board. | |
| Connected Location | Сусідня локація, до якої можна переміститися з поточної. | 12 | To Move: Discard a Card from your hand to move your miniature to a Connected Location. | |
| Specialty | Це унікальна здібність вашого відьмака, яка залежить від обраної школи та дає особливі переваги під час гри. | 10 | The rightmost Attribute - Specialty - is unique; it is determined by the Witcher school you choose during setup: | |
| Wager | Необов'язкова ставка золотом проти банку на бійку, що відбувається. | 21 | Player places a Wager against the “bank”, not one of the other Witchers. | |
| Potions | Магічні відвари, які відьмак може пити під час бою, підвищуючи свій рівень алхімії. | 11 | Keep your unused Potions face up near your Player Board. | |
| School of the Bear – Armor | Спеціальність Школи Ведмедя, яка дозволяє брати карти з колоди або підіймати рівень щита, коли той дорівнює нулю. | 34 | School of the Bear – Armor | |
| Active Player | Гравець, який зараз робить свій хід. | 21 | The Player to the right of the Active Player becomes the Player controlling the Monster. | |
| Dice Poker | Азартна гра в кості, у якій кидають кубики та можуть один раз перекинути їх заради золота. | 32 | You start a game of Dice Poker as normal – you pay 1 Gold, roll 5 Dice, and then you may perform one reroll of any number of those Dice. | |
| Life Pool | Запас життів монстра, який створюється перед бійкою з колоди карт бою. | 21 | Before the Fight, the Player controlling the Monster creates Monster’s Life Pool. | |

<details><summary>Candidates</summary>

Fight; Witcher; Monster; Level; Location; Deck; Gold; Hand; Active Player; Monster Fight; Dice Poker; Location Tokens; Quest; School; Effect; Damage; Monsters; Witchers; Potions; Following; Wager; Trophy; Fatigue; Witcher-vs-Witcher Fight; Discard; Trophies; Active; Attributes; Dice; Phase I; Pool; Meditate; Out; Explore; Cost; Move; Pile; Specialty; Attribute; Exploration Cards; Combo; Phase; Result; Top; Life; Discard Pile; RESULTS; The Witcher; The Fight; Clarifications; Life Pool; LOCATION ACTIONS; Continent; Shield; Terrain; The Active Player; Ability; Trail; Connected Location; Effects

</details>

## Rules UNO Colors Rule Mattel

Candidates 29; selected 3; accepted 3; rejected 0.
- request 1: n_candidates=15, n_fragments=6, request_tokens=2937, model=gemini-3.5-flash-lite, provider=gemini, fallback=True, retried=False, prompt_tokens=2758, completion_tokens=315
- request 2: n_candidates=14, n_fragments=6, request_tokens=3043, error=TransportError: None: ConnectError: [WinError 10061] No connection could be made because the target machine actively refused it

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | quote |
|---|---|---|---|---|
| DRAWpile |  | Це основна колода, з якої гравці беруть карти під час гри. | 1 | Помістіть залишок колоди лицьовою стороною вниз, щоб сформувати DRAWpile. |
| DISCARD |  | Стос відкинутих карт, куди гравці скидають свої карти під час ходу. | 1 | Верхня картка DRAWpile перевертається, щоб почати купу DISCARD. |
| DrawTwo |  | Спеціальна карта, яка змушує наступного гравця взяти дві додаткові карти та пропустити хід. | 2 | Картка DrawTwo - Коли ви граєте в цю карту, наступний гравець повинен витягнути 2 карти і пропустити свій хід. |

### Manual check sample (10 random accepted terms)

| term | definition_uk | page | quote | правильно? (заповнить перевіряючий) |
|---|---|---|---|---|
| DISCARD | Стос відкинутих карт, куди гравці скидають свої карти під час ходу. | 1 | Верхня картка DRAWpile перевертається, щоб почати купу DISCARD. | |
| DrawTwo | Спеціальна карта, яка змушує наступного гравця взяти дві додаткові карти та пропустити хід. | 2 | Картка DrawTwo - Коли ви граєте в цю карту, наступний гравець повинен витягнути 2 карти і пропустити свій хід. | |
| DRAWpile | Це основна колода, з якої гравці беруть карти під час гри. | 1 | Помістіть залишок колоди лицьовою стороною вниз, щоб сформувати DRAWpile. | |

<details><summary>Candidates</summary>

DRAWpile; Mattel; Оцінка; Color; DrawTwo; UNO; DISCARD; Draw; Дикий; Давай грати; Об’єкт гри; Перемога у грі; Функції карт дій; Color Power; Wild Draw; пропускається; червоним; Виходить; Inc; Дикий колір; одну; можна грати; наступний гравець; початку гри; від дилера; гравець повинен; гравець який; зворотного ходу; колір який

</details>
