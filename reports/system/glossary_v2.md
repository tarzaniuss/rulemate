# Glossary experiment v2 (outside the product)

Run: `runs/2026-10-10_glossary_v2/`. Criteria: `experiments/glossary.yaml`. Pipeline: batches of ~3000 tokens over all chunks -> extraction (role content) -> quote check (>= 80%) -> merge/dedup -> proofreading pass (ok/fix/drop) -> noise filter. Quality is NOT assessed here; a verifier rates the sample.

| game | chunks | batches | extracted | quote ok | after merge | after proofreading (dropped) | accepted (final) | noise removed | requests | tokens prompt+completion |
|---|---|---|---|---|---|---|---|---|---|---|
| Catan | 192 | 12 | 73 | 73 | 50 | 50 (0) | 48 | 2 | 16 | 50304+9225 |
| Dominion | 113 | 11 | 71 | 71 | 57 | 57 (0) | 54 | 3 | 14 | 41173+10035 |
| Scythe | 115 | 9 | 58 | 58 | 56 | 56 (0) | 55 | 1 | 12 | 36416+7964 |
| Pandemic | 130 | 8 | 55 | 52 | 43 | 43 (0) | 43 | 0 | 12 | 33358+6030 |
| Wingspan | 73 | 6 | 26 | 26 | 21 | 21 (0) | 18 | 3 | 9 | 25387+3503 |
| The Witcher: Old World | 87 | 6 | 40 | 40 | 33 | 33 (0) | 31 | 2 | 8 | 23607+5607 |

Total tokens: prompt 210245, completion 42364, sum 252609 (target <= 250000).

## Catan

Proofreading verdicts: ok 17, fix 33, drop 0, unreviewed 0 (2 requests). Models: {'gemini-3.5-flash-lite': 16}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| Booster | Прискорювач | Елемент покращення, який додає швидкості кораблям під час пересування космосом. | 5 | ok | Each booster increases the speed of each of your ships by 1. |
| Cannon | Гармата | Покращення для материнського корабля, яке збільшує бойову міць кораблів гравця. | 5 | ok | Each cannon increases the combat strength Y of each of your ships by 1. |
| Catan Chit |  | Жетон, який отримують при зароблятті спеціального переможного очка. | 5 | fix | When you earn a Special Victory Point, you receive a Catan Chit. |
| Coast | Узбережжя | Місце, де гекс рельєфу межує з морем. | 6 | fix | When a terrain hex borders on the sea (i.e., a frame piece), it is called a “coast.” |
| Colony Ship | Корабель-колонія | Корабель, який утворюється поєднанням транспортного корабля та колонії, щоб заснувати нові поселення. | 2 | ok | Transport Ship + Colony = Colony Ship |
| Colony site |  | Перетин між двома планетами, на якому можна заснувати колонію. | 7 | fix | Colony site Y : You can only establish a colony on an intersection between 2 planets. |
| Desert | Пустеля | Єдиний гекс рельєфу, що не приносить ресурсів і де починає гра розбійник. | 7 | ok | The desert is the only terrain hex that does not produce resources. |
| Distance Rule | Правило відстані | Правило, згідно з яким поселення можна будувати лише на тих перетинах, де всі сусідні перетини є вільними. | 5 | ok | you may only build a settlement at an intersection if all 3 of the adjacent intersections are vacant |
| Docking point |  | Кругова точка в центрі аванпосту, куди має приземлитися торговий корабель. | 7 | fix | Docking Point Y : Your trade ship must land on the circular docking point in the center of the outpost. |
| Domestic Trade | Внутрішня торгівля | Можливість обмінюватися ресурсами з іншими гравцями у свій хід. | 7 | fix | On your turn, you may trade resources with the other players |
| Encounter card |  | Картка, яку потрібно розіграти під час зіткнення. | 8 | fix | Resolve an Encounter Card Y |
| Fame medal |  | Медаль, яка вартує 1 переможне очко. | 7 | fix | It is now a fame medal worth 1 victory point. |
| Fame medal pieces |  | Частини медалі слави, які можна отримати в разі успішного проходження зіткнення. | 8 | fix | Fame medal pieces: If you successfully complete an encounter, you may receive fame medal pieces. |
| Fog Island | Острів Туману | Нова земля, яку відкривають мореплавці і яку називають «Островом Туману». | 12 | fix | Other Catanian seafarers discover a new land they call “Fog Island.” |
| Forgotten Tribe | Забуте Плем'я | Члени «Забутого Племені», які живуть на чотирьох малих островах у центрі карти, де номерні жетони є їхніми поселеннями. | 18 | fix | The members of the "Forgotten Tribe" live on the 4 small islands in the center of the map (the number tokens are their villages). |
| Freight Pod | Вантажний відсік | Покращення материнського корабля, що збільшує місткість вантажу. | 5 | ok | Each freight pod increases the freight capacity of each of your ships by 1. |
| Friendship card |  | Картка цивілізації інопланетян, яку можна переглянути після заснування торговельної станції. | 7 | fix | Friendship card Y : After establishing a trade station, you may look at all of the available friendship cards from that alien’s civilization. |
| Friendship marker |  | Маркер інопланетян, який отримує перший гравець, що заснував торговельну станцію на аванпості. | 7 | fix | Victory points Y : If you are the first player to establish a trade station at an outpost, you receive the respective aliens’ friendship marker Y . |
| Gold Field | Золотий гекс | Гекс золота, який дозволяє гравцям, що мають право на ресурси, обрати будь-які з п'яти ресурсів. | 5 | fix | Players who are eligible for resources from a gold field hex may select ANY of the five resources (grain, lumber, ore, brick, or wool). |
| harbor token | жетон гавані | Жетон гавані, який перемішують і випадково викладають обличчям догори згідно зі сценарієм. | 7 | fix | Unless stated other- wise, the harbor tokens used in each scenario are shuffled with their blank sides face up, and then placed randomly face up as shown in the scenario map. |
| Harbors | Гавані | Спеціальні місця на узбережжі, що дозволяють вигідніше обмінювати ресурси. | 8 | ok | Harbors allow you to trade resources more favorably. |
| Homeport |  | Поселення або місто, прилегле до першого корабля в маршруті. | 4 | fix | The homeport is the settlement or city adjacent to the first ship in the route. |
| Intersections | Перетини | Точки на дошці, де сходяться три гекси і де дозволено будувати поселення. | 8 | ok | Intersections are the points where 3 hexes meet. |
| Knight Cards | Картки лицарів | Картки розвитку із зображенням лицаря, під час розіграшу яких потрібно одразу пересунути розбійника. | 8 | fix | When you play a “Knight” development card during your turn, you must immediately move the robber. |
| Largest Army | Найбільше військо | Спеціальна картка, яку отримує гравець, зібравши щонайменше 3 карти лицарів. | 5 | ok | The first player to have 3 knight cards in front of himself receives the special card “Largest Army,” which is worth 2 victory points. |
| Longest Road | Найдовший шлях | Спеціальна картка, яку отримує гравець за перший безперервний шлях із щонайменше 5 дорожніх сегментів. | 4 | ok | The first player to build a continuous road (not counting forks) of at least 5 road segments receives the special card “Longest Road Y ”. |
| Longest Trade Route | Найдовший торговельний шлях | Найдовша безперервна лінія з доріг та кораблів, яка дає переможні очки. | 5 | ok | The player with the longest continuous line of roads and/or ships receives the special card for the longest road, and the 2 victory points for it. |
| Maritime Trade | Морська торгівля | Можливість торгувати без інших гравців. | 4 | fix | You can also trade without the other players! |
| Mothership |  | Корабель, який бере кожен гравець на початку. | 2 | fix | Mothership: Each player takes their mothership |
| Paths | Шляхи | Межі, де зустрічаються два гекси або гекси та рамка. | 10 | fix | Paths are defined as the edges where 2 hexes and/or hexes and the frame meet. |
| Pirate | Пірат | Пірат, який діє на морських шляхах. | 6 | fix | The dreaded Pirate works the sea lanes for rich profit! |
| Pirate Fleet |  | Флот, який обходить два пустельні острови за годинниковою стрілкою. | 22 | fix | The pirate fleet circumnavigates the two desert islands in a clockwise direction as shown in the scenario diagram. |
| pirate fortress | піратська фортеця | Фортеця піратів, побудована на узбережжі західних островів. | 20 | fix | Four pirate fortresses are built on the coast of the western islands , as illustrated. |
| Progress Cards | Картки прогресу | Спеціальні картки, інструкції яких потрібно виконувати під час розіграшу. | 5 | fix | If you play a progress card, follow its instructions. |
| Reserve Pile |  | Стопка, яка складається з карт, узятих із кожної стопки ресурсів. | 3 | fix | The Reserve Pile : Take 8 cards from each of the 5 resource stacks. |
| Resource Cards | карти ресурсів | Це базові карти п'яти видів, які гравці отримують як дохід і використовують для будівництва. | 10 | ok | These resources are represented by “resource cards.” |
| Resource Production | Виробництво ресурсів | Процес, який визначається кидком кубиків на початку кожного ходу. | 10 | fix | Resource production is determined by the dice roll at the beginning of each turn. |
| Robber | Розбійник | Фігура, яку пересувають під час гри. | 5 | fix | Then you must move the robber Y . |
| Set-up Phase | фаза підготовки | Це початковий етап гри, під час якого учасники розставляють свої перші поселення та дороги. | 12 | ok | Begin the “set-up phase” after you build the game map Variable Y ). |
| Settlements | поселення | Це будівлі вартістю одне переможне очко, які зводяться на перетинах і приносять ресурси. | 11 | ok | A settlement is worth 1 victory point. |
| Ship | Корабель | Споруда, для побудови якої витрачають вовну та деревину. | 3 | fix | To build a ship, expend 1 wool resource(to make sails) and 1 lumber resource (to build hulls and masts). |
| Shipping Route | Морський шлях | Ланцюжок з'єднаних кораблів одного кольору, що діє як дорога на воді. | 4 | ok | A chain of connected ships of the same color form a “Shipping Route.” |
| Spaceport | Космопорт | Будівля, утворена комбінацією колонії та верфі. | 2 | fix | Colony + Shipyard = Spaceport |
| Special Victory Point | особливе переможне очко | Додаткове переможне очко, яке можна отримати, побудувавши поселення на одному з менших островів. | 8 | ok | If you build a settlement on one of the smaller islands, you receive a Special Victory Point! |
| Trade Ship | Торговий корабель | Корабель, який створюється з транспортного корабля та торговельної станції для побудови торгівлі. | 2 | ok | Transport Ship + Trade Station = Trade Ship |
| Victory Point Cards | Картки переможних очок | Картки переможних очок, які необхідно тримати прихованими. | 5 | fix | You must keep victory point cards hidden. |
| Warships | військовий корабель | Корабель, у який можна перетворити звичайний корабель за допомогою карти розвитку. | 20 | fix | When you reveal a Knight Card (alternatively, in a game with 4 players, a Victory Point Card), you can convert the respective hindmost (i.e., closest to your route’s starting settlement/city) “normal” ship of your route into a warship. |
| Wonder Card | карта Дива | Додатковий компонент гри, що складається з карт див. | 23 | fix | Additional Components: 5 Wonder Cards, 10 Catan chits |

### Verifier sample (15 random accepted terms)

| term | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|
| Longest Trade Route | Найдовша безперервна лінія з доріг та кораблів, яка дає переможні очки. | 5 | The player with the longest continuous line of roads and/or ships receives the special card for the longest road, and the 2 victory points for it. | | | |
| Resource Cards | Це базові карти п'яти видів, які гравці отримують як дохід і використовують для будівництва. | 10 | These resources are represented by “resource cards.” | | | |
| Docking point | Кругова точка в центрі аванпосту, куди має приземлитися торговий корабель. | 7 | Docking Point Y : Your trade ship must land on the circular docking point in the center of the outpost. | | | |
| Robber | Фігура, яку пересувають під час гри. | 5 | Then you must move the robber Y . | | | |
| Settlements | Це будівлі вартістю одне переможне очко, які зводяться на перетинах і приносять ресурси. | 11 | A settlement is worth 1 victory point. | | | |
| Catan Chit | Жетон, який отримують при зароблятті спеціального переможного очка. | 5 | When you earn a Special Victory Point, you receive a Catan Chit. | | | |
| harbor token | Жетон гавані, який перемішують і випадково викладають обличчям догори згідно зі сценарієм. | 7 | Unless stated other- wise, the harbor tokens used in each scenario are shuffled with their blank sides face up, and then placed randomly face up as shown in the scenario map. | | | |
| Homeport | Поселення або місто, прилегле до першого корабля в маршруті. | 4 | The homeport is the settlement or city adjacent to the first ship in the route. | | | |
| Fame medal pieces | Частини медалі слави, які можна отримати в разі успішного проходження зіткнення. | 8 | Fame medal pieces: If you successfully complete an encounter, you may receive fame medal pieces. | | | |
| Friendship card | Картка цивілізації інопланетян, яку можна переглянути після заснування торговельної станції. | 7 | Friendship card Y : After establishing a trade station, you may look at all of the available friendship cards from that alien’s civilization. | | | |
| Harbors | Спеціальні місця на узбережжі, що дозволяють вигідніше обмінювати ресурси. | 8 | Harbors allow you to trade resources more favorably. | | | |
| Knight Cards | Картки розвитку із зображенням лицаря, під час розіграшу яких потрібно одразу пересунути розбійника. | 8 | When you play a “Knight” development card during your turn, you must immediately move the robber. | | | |
| Colony site | Перетин між двома планетами, на якому можна заснувати колонію. | 7 | Colony site Y : You can only establish a colony on an intersection between 2 planets. | | | |
| pirate fortress | Фортеця піратів, побудована на узбережжі західних островів. | 20 | Four pirate fortresses are built on the coast of the western islands , as illustrated. | | | |
| Longest Road | Спеціальна картка, яку отримує гравець за перший безперервний шлях із щонайменше 5 дорожніх сегментів. | 4 | The first player to build a continuous road (not counting forks) of at least 5 road segments receives the special card “Longest Road Y ”. | | | |

### Removed by noise filter

| term | reason |
|---|---|
| Number Tokens | common word |
| Special Build Phase | common word |

## Dominion

Proofreading verdicts: ok 14, fix 43, drop 0, unreviewed 0 (3 requests). Models: {'gemini-3.5-flash-lite': 14}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| Ambassador |  | Карта, яка дозволяє вибрати та розкрити карту з руки. | 6 | fix | Ambassador - First you choose and reveal a card from your hand. |
| Baron |  | Карта, яка дозволяє скинути майно або залишити його в руці. | 7 | fix | Baron - You are never obligated to discard an Estate, even if you have one in your hand. |
| Bridge |  | Картка, вартість якої та інших карт зменшується на одну монету для всіх цілей. | 7 | fix | Bridge - Costs are 1 coin lower for all purposes. |
| Buy phase | фаза купівлі | Друга частина ходу, коли гравець може купувати нові карти за монети. | 6 | ok | B) Buy phase - the player may buy a card. |
| Chancellor | канцлер | Карта, ефект якої потрібно виконати на початку ходу перед іншими діями. | 13 | fix | Chancellor – You must resolve the Chancellor (decide whether or not to discard your Deck by flipping it into your Discard pile) before doing other things on your turn |
| Chapel | каплиця | Карта, яку не можна знищити саму себе, оскільки її немає на руці під час розіграшу. | 13 | fix | Chapel – You can't trash the Chapel itself since it isn't in your hand when you resolve it. |
| Clean-up phase | фаза прибирання | Заключний етап ходу, під час якого гравець прибирає свої карти та добирає нову руку. | 6 | ok | C) Clean-up phase - the player must discard both played and unplayed cards and draws five new cards. |
| Conspirator |  | Карта, ефект якої залежить від кількості розіграних карт конспіратора. | 7 | fix | Conspirator – You evaluate whether or not Conspirator gives you +1 Card and +1 Action when you play it. |
| Coppersmith |  | Карта, яка змінює кількість грошей, що ви отримуєте під час гри мідної монети. | 7 | fix | Coppersmith - This just changes how much money you get when playing Copper. |
| Council Room | ратуша | Карта, через яку інші гравці повинні добирати карту незалежно від свого бажання. | 13 | fix | Council Room – The other players must draw a card whether they want to or not. |
| Courtyard |  | Карта, яка дозволяє дотягнути карти й додати їх до руки перед тим, як покласти одну назад. | 7 | fix | Courtyard - You draw cards and add them to your hand before putting one back. |
| Deck | колода | Особистий стос карт гравця, який лежить сорочкою догори і з якого він бере карти на руку. | 4 | ok | Each player shuffles these cards and places them (his Deck) face-down in his play area |
| Discard pile | скид | Стос відіграних або скинутих гравцем карт, які лежать горілиць. | 5 | ok | Discard pile (always face-up) |
| Duke |  | Карта, яка приносить переможні очки в кінці гри за кожне герцогство, яке ви маєте. | 7 | fix | Duke - This does nothing until the end of the game, at which time it's worth 1 per Duchy you have. |
| Duration card | карта тривалості | Карти помаранчевого кольору, на яких вказано "Тривалість". | 3 | fix | This expansion introduces Duration cards. These cards are orange, and say "Duration" on the bottom line, i.e. "Action – Duration." |
| Embargo |  | Карта, яка дозволяє вибрати будь-яку стопку в запасі. | 7 | fix | Embargo - You can pick any pile in the supply. |
| Feast | бенкет | Карта, після якої отримана карта потрапляє до вашого скиду. | 13 | fix | Feast – The gained card goes into your Discard pile. |
| Festival | фестиваль | Карта, під час розігрування кількох копій якої слід ретельно рахувати свої дії. | 13 | fix | Festival – If you are playing multiple Festivals, keep a careful count of your Actions. |
| Gain | Отримання | Взяття нової карти зазвичай із запасу та переміщення її до стопки скиду. | 3 | ok | when a player gains a card, he takes the gained card (usually from the Supply) and puts it in his Discard pile |
| Gardens | сади | Карта королівства, яка є картою перемоги, а не картою дії. | 14 | fix | Gardens – This Kingdom card is a Victory card, not an Action card. |
| Great Hall |  | Карта, яка є водночас картою дії та картою перемоги. | 7 | fix | Great Hall - This is both an Action card and a Victory card. |
| Harem |  | Карта, яка є водночас картою скарбів і картою перемоги. | 8 | fix | Harem - This is both a Treasure card and a Victory card. |
| In play | у грі | Стан розіграних карт дій та скарбів, які лежать обличчям догори в ігровій зоні до переміщення в інше місце. | 5 | fix | Action cards and Treasure cards played face-up to a play area are in play until they are moved somewhere else—usually until they are discarded during a Clean-up phase. |
| Ironworks |  | Карта, яка дозволяє отримати карту із запасу та помістити її у стопку скиду. | 8 | fix | Ironworks - The card you gain must be from the Supply and is put into your discard pile. |
| Island |  | Карта, яка є водночас картою дії та картою перемоги. | 8 | fix | Island is both an Action card and a Victory card. |
| Laboratory | лабораторія | Карта, яка дозволяє взяти дві карти. | 14 | fix | Laboratory – Draw two cards. |
| Library | бібліотека | Карта, при замішуванні якої відкладені карти не потрапляють до нової колоди. | 14 | fix | Library – If you have to shuffle in the middle, the set-aside cards are not shuffled into the new Deck. |
| Lighthouse |  | Карта, яка дає дію і монету цього ходу, але лише монету наступного ходу. | 8 | fix | Lighthouse - You get an action and a coin this turn, but only a coin next turn. |
| Market | ринок | Карта, яка дозволяє взяти карту. | 14 | fix | Market – Draw a card. |
| Masquerade |  | Карта, яка спочатку дозволяє дотягнути дві карти. | 8 | fix | Masquerade - First you draw 2 cards. |
| Militia | ополчення | Атака, під час якої атаковані гравці скидають карти, доки в них не залишиться 3 карти на руці. | 14 | fix | Militia – The attacked players discard cards until they have only 3 cards in hand. |
| Native Village |  | Карта, яка дозволяє ховати карти з колоди на спеціальний планшет або забирати їх усі назад у руку. | 9 | ok | When you play Native Village, either take all of the set aside cards from your Native Village player mat and put them into your hand, or set aside the top card of your deck face down (shuffling first if needed) on the Native Village player mat. |
| Outpost |  | Карта, яка дає додатковий хід, що починається з меншою стартовою кількістю карт на руці. | 9 | fix | Outpost - The extra turn is completely normal except that your starting hand for it is only 3 cards. |
| Pass |  | Гравець передає карту іншій людині, кладучи її долілиць на стіл між собою та отримувачем. | 4 | ok | “Pass” – when a player passes a card to another player, he places that card face down on the table between himself and the other player. |
| Pirate Ship |  | Карта дії-атаки, яку можна використати заради її монетної вартості. | 9 | fix | Pirate Ship is an Action-Attack and players can reveal Secret Chamber even if you choose to use Pirate Ship for the coin value. |
| player mat | ігровий планшет | Планшети, які використовуються у грі лише разом із відповідними королівськими картами. | 2 | fix | The mats are used in the game only when playing with their corresponding Kingdom cards: Island, Pirate Ship, and Native Village. |
| Potion | зілля | Нова базова карта скарбу. | 2 | fix | Potion is a new Basic Treasure card. |
| randomizer card | карта випадкового вибору | Карти випадкового вибору, по одній для кожної королівської карти в доповненні. | 2 | fix | Seaside includes 26 randomizer cards (one for each Kingdom card in Seaside). |
| Reaction card | карта реакції | Виняток із правил, оскільки такі карти можна використовувати в інший час. | 6 | fix | Reaction cards are an exception to this rule as they can be used at other times. |
| Reveal | Розкрити | Гравець показує карту всім учасникам, а потім повертає її туди, звідки вона взялася. | 4 | ok | “Reveal” – when a player reveals a card, he shows a card to all players and then returns it to wherever it came from |
| Salvager |  | Карта, яка вимагає знищити принаймні одну карту з руки, якщо вона там є. | 10 | fix | Salvager – If you have at least one card in your hand, then you must trash one. |
| Sea Hag |  | Карта, для якої гравець без карт у колоді спершу перетасовує її, щоб отримати карту для скидання. | 10 | fix | Sea Hag - A player with no cards left in his deck shuffles first in order to get a card to discard. |
| Set Aside |  | Гравець кладе карту обличчям догори на стіл, не виконуючи жодних інструкцій із неї. | 4 | ok | “Set Aside” – when a player sets aside a card, he places it face-up on the table (unless otherwise indicated) without following any instructions on the card. |
| Smugglers |  | Карта, яка взаємодіє з найостаннішим ходом гравця праворуч від вас. | 10 | fix | Smugglers - This looks at the most recent turn of the player to your right, even if you've taken multiple turns in a row. |
| Supply | резерв | Це місце на столі, де зберігаються всі відкриті стопки карт, з яких гравці купують або беруть нові карти під час гри. | 4 | ok | place the remaining Copper cards and all of the Silver cards and Gold cards in face-up piles in the Supply. |
| Tactician |  | Карта, яка змушує чекати до початку наступного ходу, щоб взяти додаткові карти. | 10 | fix | Tactician – You wait until the start of your next turn to draw the 5 extra cards; you don’t draw them at the end of the turn you played Tactician. |
| Trash | смітник | Спеціальна стопка, куди гравці остаточно скидають карти, які вибувають з гри. | 4 | ok | The Trash card marks the place where players place cards trashed in the game. |
| Trash pile | смітник | Місце, куди гравці кладуть карти, вилучені з гри. | 7 | fix | The player may not purchase cards from the Trash pile. |
| Treasure card | карта скарбу | Карта, яка залишається в ігровій зоні до фази прибирання. | 8 | fix | The Treasure cards remain in the play area until the Clean-up phase. |
| Treasure Map |  | Карта, яку можна зіграти без іншої такої ж карти в руці, але тоді вона знищується без ефекту. | 10 | fix | Treasure Map - You can play this without another Treasure Map in your hand; if you do, you trash this and gain nothing. |
| Treasury |  | Карта скарбів або дій, яку можна повернути на верхівку колоди наприкінці ходу, якщо ви не купували карти перемоги. | 11 | ok | Treasury – If you buy multiple cards and at least one of them is a Victory card, then none of your Treasuries can be put on top of your deck. |
| Victory card | карта перемоги | Карта, яку гравець кладе наверх своєї колоди. | 12 | fix | Similarly, if another player has no cards in his Deck, the Victory card he puts on top will become the only card in his Deck. |
| Warehouse |  | Карта, яка дозволяє добирати карти з колоди, переташувавши стопку скидання за потреби. | 11 | fix | Warehouse – If you do not have 3 cards to draw in you deck, draw as many as you can, shuffle your discard pile, and draw the remaining cards. |
| Wharf |  | Карта, яка дає додаткові карти й покупки одразу під час розіграшу та ще раз на початку наступного ходу. | 11 | ok | Wharf - You draw 2 cards and get an extra Buy this turn, and then draw 2 more cards and get another extra Buy at the start of your next turn. |

### Verifier sample (15 random accepted terms)

| term | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|
| Treasure Map | Карта, яку можна зіграти без іншої такої ж карти в руці, але тоді вона знищується без ефекту. | 10 | Treasure Map - You can play this without another Treasure Map in your hand; if you do, you trash this and gain nothing. | | | |
| Duration card | Карти помаранчевого кольору, на яких вказано "Тривалість". | 3 | This expansion introduces Duration cards. These cards are orange, and say "Duration" on the bottom line, i.e. "Action – Duration." | | | |
| Great Hall | Карта, яка є водночас картою дії та картою перемоги. | 7 | Great Hall - This is both an Action card and a Victory card. | | | |
| Market | Карта, яка дозволяє взяти карту. | 14 | Market – Draw a card. | | | |
| Potion | Нова базова карта скарбу. | 2 | Potion is a new Basic Treasure card. | | | |
| Conspirator | Карта, ефект якої залежить від кількості розіграних карт конспіратора. | 7 | Conspirator – You evaluate whether or not Conspirator gives you +1 Card and +1 Action when you play it. | | | |
| randomizer card | Карти випадкового вибору, по одній для кожної королівської карти в доповненні. | 2 | Seaside includes 26 randomizer cards (one for each Kingdom card in Seaside). | | | |
| Chancellor | Карта, ефект якої потрібно виконати на початку ходу перед іншими діями. | 13 | Chancellor – You must resolve the Chancellor (decide whether or not to discard your Deck by flipping it into your Discard pile) before doing other things on your turn | | | |
| Council Room | Карта, через яку інші гравці повинні добирати карту незалежно від свого бажання. | 13 | Council Room – The other players must draw a card whether they want to or not. | | | |
| Gain | Взяття нової карти зазвичай із запасу та переміщення її до стопки скиду. | 3 | when a player gains a card, he takes the gained card (usually from the Supply) and puts it in his Discard pile | | | |
| Wharf | Карта, яка дає додаткові карти й покупки одразу під час розіграшу та ще раз на початку наступного ходу. | 11 | Wharf - You draw 2 cards and get an extra Buy this turn, and then draw 2 more cards and get another extra Buy at the start of your next turn. | | | |
| Militia | Атака, під час якої атаковані гравці скидають карти, доки в них не залишиться 3 карти на руці. | 14 | Militia – The attacked players discard cards until they have only 3 cards in hand. | | | |
| Reaction card | Виняток із правил, оскільки такі карти можна використовувати в інший час. | 6 | Reaction cards are an exception to this rule as they can be used at other times. | | | |
| Clean-up phase | Заключний етап ходу, під час якого гравець прибирає свої карти та добирає нову руку. | 6 | C) Clean-up phase - the player must discard both played and unplayed cards and draws five new cards. | | | |
| Discard pile | Стос відіграних або скинутих гравцем карт, які лежать горілиць. | 5 | Discard pile (always face-up) | | | |

### Removed by noise filter

| term | reason |
|---|---|
| Action phase | common word |
| Action card | common word |
| Discard | common word |

## Scythe

Proofreading verdicts: ok 32, fix 24, drop 0, unreviewed 0 (3 requests). Models: {'gemini-3.5-flash-lite': 12}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| Advanced variant |  | Варіант гри, за якого кожному гравцю роздають одну агресивну та одну пасивну плитку дирижабля замість того, щоб вони були однаковими для всіх. | 5 | fix | Instead of all airships sharing the same two abilities, deal 1 aggressive airship tile and 1 passive airship tile to each player. |
| Airship | Дирижабль | Новий тип юніта, який відрізняється від персонажів, мехів і робітників. | 2 | fix | An airship is a new type of unit that is distinctly different from characters, mechs, and workers. |
| Armory | Арсенал | Ця споруда дає змогу отримувати 1 одиницю сили щоразу, коли ви виконуєте дію торгівлі. | 18 | ok | ARMORY: Whenever you take the Trade action, also gain 1 power. |
| Base Camp | Базовий табір | Місце, де починають шукачі і яке діє як джерело оновлення. | 5 | fix | Your base camp is where your Seekers begin the tournament and it continues to act as a source of rejuvenation. |
| Blitzkrieg |  | Агресивна здатність, яка дозволяє влаштовувати бій між дирижаблями. | 5 | fix | This aggressive ability allows combat to happen between 2 airships. |
| BOLSTER | Зміцнення | Дія для підвищення сили на треку або отримання бойових карт. | 31 | ok | Gain power on the Power Track or draw combat card(s). |
| Bolster action | Дія Зміцнення | Дія верхнього ряду, яка дозволяє збільшити силу на треку сили або взяти бойові карти. | 12 | ok | Pay the cost ($1) and gain one of the following: POWER: Increase your power by 2 on the Power Track. |
| Burrow |  | Здібність, яка дозволяє персонажам і мехам перетинати річки через сусідні тунельні території. | 4 | ok | Your character and mechs may cross rivers into, or out of, any adjacent tunnel territory. |
| COMBAT | Бій | Зіткнення, у якому беруть участь виключно персонажі та мехи. | 31 | ok | Only characters and mechs participate in combat (moving a character or mech onto a territory containing an opponent’s worker is not combat). |
| combat card | карта бою | Карта, яку можна приховано додати під час бою для отримання додаткового бонуса до сили. | 22 | ok | you may tuck 1 combat card from your hand behind the Power Dial. |
| Delivery | Доставка | Доставка рівно чотирьох однакових ресурсів на центральне поле замку за один хід. | 4 | fix | You may deliver a total of exactly 4 gems or 4 apples onto the center Castle Everfree space in a single turn to earn the corresponding trophy. |
| Deploy action | Дія Розгортання | Дія нижнього ряду, яка дозволяє виставити меча на контрольовану територію з робітником за сплату вартості. | 15 | fix | To deploy a mech, pay the cost, choose any mech on your Faction Mat, and place that mech on a territory you control with at least one worker on it. |
| encounter card | карта пригоди | Карта, яку гравець тягне після завершення руху персонажа на клітинці з жетоном пригоди, щоб зробити вибір із кількох варіантів. | 24 | ok | discard the encounter token and draw an encounter card. |
| encounter token | жетон пригоди | Жетон на території, при потраплянні на який персонаж зупиняється та згодом може активувати пригоду. | 24 | ok | When you move your character onto a territory with an encounter token on it ( ), their movement ends and they cannot move again this turn. |
| ENCOUNTERS | Зустрічі | Події, у яких можуть брати участь лише персонажі, сплачуючи необхідну вартість за обрані варіанти. | 31 | ok | Only characters may have encounters. |
| Exalt |  | Здібність, яка дозволяє гравцю за Альбіон розмістити жетон прапора на території після завершення руху персонажа. | 4 | fix | After ending your character’s movement (post-combat and post-encounter), the Albion player may place a Flag token from their supply on the character’s territory. |
| Factory | Фабрика | Центральна локація на ігровому полі, яка при підрахунку очок в кінці гри рахується як три території. | 29 | ok | At the end of the game, the Factory is counted as 3 territories to the player who controls it. |
| Factory card | карта Фабрики | Додаткова карта дій, яку гравець отримує при першому відвіданні Фабрики та використовує як п'яту секцію свого планшета. | 25 | ok | Each Factory card is the equivalent of a fifth section of your Player Mat |
| Grand finale |  | Фінальний етап гри, який починається щойно хтось із гравців заробляє четвертий жетон трофею. | 7 | ok | When a turn ends with one or more players having earned their 4th trophy, the tournament enters its grand finale: |
| Home base | Домашня база | Це початкова точка гравця на ігровому полі та місце, куди відступають юніти після поразки в бою. | 4 | ok | You have a home base that serves as a starting point and as a place to retreat after losing combat. |
| Maifuku |  | Здібність, яка дозволяє гравцю за Тогаву розмістити жетон пастки на території після завершення руху персонажа. | 6 | fix | After ending your character’s movement (post-encounter and post-combat), the Togawa player may place an armed Trap token of their choice from their supply onto the character’s territory |
| Make | Виготовлення | Дія, під час якої гравець витрачає ресурси, щоб щось отримати. | 6 | fix | When you place your action token on an action in the Make section of your player mat, you will pay resources to gain something. |
| Meander |  | Початкова здібність фракції Поланії, що дає мінімальну користь у партіях на шість-сім гравців. | 3 | fix | The original Polania faction ability (Meander) results in a minimal benefit in 6-7 player games. |
| MECHS | Мехи | Бойові машини, які єдині можуть переносити робітників по карті. | 31 | ok | Only mechs may carry around workers (any number of workers)—not characters. |
| Mill | Млин | Це споруда, яка дозволяє вважати територію з нею додатковою під час виробництва ресурсів. | 18 | ok | MILL: Whenever you take the Produce action, the territory with the Mill may count as an extra (bonus) territory for production. |
| Mine | Шахта | Це унікальна споруда, яка діє як тунель, доступний лише для вас. | 18 | ok | MINE: The Mine acts as a tunnel that only you can use. |
| Monument | Монумент | Споруда, яка дає 1 одиницю популярності щоразу, коли ви виконуєте дію зміцнення. | 18 | fix | MONUMENT: Whenever you take the Bolster action, also gain 1 popularity. |
| Pie Fight | Пирогова битва | Зупинка руху шукача при переміщенні на клітинку з іншим шукачем. | 5 | fix | If you ever move a Seeker onto a space occupied by an opponent’s Seeker(s), your Seeker’s movement ends. |
| Player Mat | Планшет гравця | Планшет гравця містить секції з доступними діями верхнього та нижнього рядів на ваш хід. | 31 | ok | On your turn, you must choose a different section of your Player Mat than you did the previous turn. |
| Popularity | Популярність | Рівень підтримки вашої фракції, який визначає, скільки монет ви заробите наприкінці гри. | 1 | ok | The higher your popularity, the more coins you will earn. |
| Popularity Track |  | Трек популярності визначає ваш рівень підтримки серед населення та впливає на підрахунок балів в кінці гри. | 28 | ok | look at your level on the Popularity Track and pick up coins for that category |
| Portal | Портал | Клітинки з рожевими рамками, які вважаються сусідніми одна до одної для руху. | 4 | fix | The spaces with pink borders are portals and are considered adjacent to one another for movement. |
| Power | Сила | Ресурс, який гравці витрачають під час битв для покращення своїх шансів на перемогу. | 7 | ok | Power is the commodity you will spend in combat. |
| Power Dial |  | Спеціальний пристрій із циферблатом, за допомогою якого гравці таємно обирають кількість сили, що витрачається під час бою. | 22 | ok | Simultaneously and secretly select a number on your Power Dial (align the number with the icon at the top right). |
| Power Track |  | Шкала на ігровому полі, що показує поточний запас сили гравця. | 22 | ok | The track goes up to 16 but you can only spend up to 7 power on your Power Dial. |
| Power Up Tile |  | Плитка, яка назавжди покращує дію на вашому планшеті. | 6 | ok | Power Up Tiles permanently improve your actions on the Player Mat. |
| Produce action | Дія Виробництва | Дія верхнього ряду, яка дозволяє робітникам виробляти ресурси або нових робітників на контрольованих територіях. | 13 | ok | choose up to 2 different territories you control, and all workers on those territories may produce. |
| RECRUITS | Рекрути | Отримання одноразового бонусу рекрута при виконанні дії залучення. | 31 | fix | Gain a One-Time Recruit Bonus when taking the Enlist action. |
| Resolution module |  | Доповнення або модуль, який змінює стандартні умови завершення партії за допомогою спеціальних плиток. | 5 | ok | The resolution module changes the way a game of Scythe ends. |
| Resolution tile |  | Плитка, яка визначає нові умови та спосіб закінчення гри у відповідному модулі. | 5 | ok | Instead, the resolution tile for the current game will determine when and how the game ends. |
| RIVERWALK | Переправлення | Здійснені фракцією здібності, що дозволяють пересуватися через річки на визначені типи місцевості. | 31 | ok | Each faction has a slightly different version of the Riverwalk ability, allowing them to move across rivers onto two specific terrain types. |
| Riverwalk card |  | Картка, яка нагадує, які фракції можуть переправлятися на домашню територію після розблокування здібності меча. | 9 | ok | The riverwalk cards—one per player—are a reminder as to which factions have the ability to cross into each home territory if they unlock the Riverwalk mech ability |
| Seek | Пошук | Використання здібності шукачів знаходити яблука, дорогоцінні камені та квитки завдяки розміщенню жетона дії. | 5 | fix | When you place your action token on the Seek section of your player mat, you will call upon your Seekers’ innate ability to detect apples, gems, and quests throughout the 6 regions of Pomme. |
| Star token | Зірка | Жетон досягнень, який гравці виставляють на трек тріумфу для просування до завершення гри. | 1 | ok | The game progresses as players place stars (achievements) on the board |
| STRUCTURES | Споруди | Будівлі, причому лише по одній на кожній території. | 31 | fix | Only a single structure may be present on each territory. |
| Suiton |  | Властивість, яка дозволяє пересуватися на озера та з них. | 7 | fix | Your character and mechs can move to and from lakes. |
| Territory | Територія | Окремий гекс на ігровому полі, що має певний тип місцевості. | 4 | ok | A territory is a hex on the board labeled with one of the following terrain types |
| The Factory | Фабрика | Центральна територія ігрового поля. | 25 | fix | The Factory is the centerpiece of the Scythe board. |
| TRADE | Торгівля | Дія, яка дозволяє отримати два будь-які ресурси та розмістити їх на контрольованій території з робітником. | 31 | ok | When taking the Trade action, choose any 2 resource tokens (either the same or different types) and place them on a territory you control that contains a worker. |
| Trade action | Дія Торгівлі | Дія верхнього ряду для отримання ресурсів. | 12 | fix | Pay the cost ($1) and gain one of the following: RESOURCES: Gain any 2 resource tokens |
| Triumph Track |  | Трек тріумфу використовується для відстеження досягнень та розміщення зіток гравців. | 26 | ok | place 1 star token on the objective space of the Triumph Track |
| UPGRADE | Покращення | Дія, під час якої кубик технологій переноситься з зеленої комірки на планшеті в червону. | 31 | fix | Pick up a technology cube from any green box on your Player Mat and place it on any red bracketed box on your Player Mat. |
| Upgrade action | Дія Покращення | Дія нижнього ряду, яка покращує інфраструктуру, переміщуючи кубик технологій з планшета гравця за сплату вартості. | 14 | fix | To upgrade, pay the cost, pick up a technology cube from any green box on your Player Mat, and place it on any empty red box with bracketed borders. |
| Wayfare |  | Здібність кримських мехів, яка не відіграє ролі в іграх на шість або сім гравців. | 3 | fix | One of the original Crimean mech abilities (Wayfare) is a non-factor in 6-7 player games. |
| WORKERS | Робітники | Фігурки, які виробляються на селах. | 31 | fix | Workers are not resources, but they are produced on villages just like resources are produced on other terrains. |

### Verifier sample (15 random accepted terms)

| term | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|
| Riverwalk card | Картка, яка нагадує, які фракції можуть переправлятися на домашню територію після розблокування здібності меча. | 9 | The riverwalk cards—one per player—are a reminder as to which factions have the ability to cross into each home territory if they unlock the Riverwalk mech ability | | | |
| combat card | Карта, яку можна приховано додати під час бою для отримання додаткового бонуса до сили. | 22 | you may tuck 1 combat card from your hand behind the Power Dial. | | | |
| The Factory | Центральна територія ігрового поля. | 25 | The Factory is the centerpiece of the Scythe board. | | | |
| Factory | Центральна локація на ігровому полі, яка при підрахунку очок в кінці гри рахується як три території. | 29 | At the end of the game, the Factory is counted as 3 territories to the player who controls it. | | | |
| encounter token | Жетон на території, при потраплянні на який персонаж зупиняється та згодом може активувати пригоду. | 24 | When you move your character onto a territory with an encounter token on it ( ), their movement ends and they cannot move again this turn. | | | |
| Grand finale | Фінальний етап гри, який починається щойно хтось із гравців заробляє четвертий жетон трофею. | 7 | When a turn ends with one or more players having earned their 4th trophy, the tournament enters its grand finale: | | | |
| Territory | Окремий гекс на ігровому полі, що має певний тип місцевості. | 4 | A territory is a hex on the board labeled with one of the following terrain types | | | |
| UPGRADE | Дія, під час якої кубик технологій переноситься з зеленої комірки на планшеті в червону. | 31 | Pick up a technology cube from any green box on your Player Mat and place it on any red bracketed box on your Player Mat. | | | |
| Player Mat | Планшет гравця містить секції з доступними діями верхнього та нижнього рядів на ваш хід. | 31 | On your turn, you must choose a different section of your Player Mat than you did the previous turn. | | | |
| Produce action | Дія верхнього ряду, яка дозволяє робітникам виробляти ресурси або нових робітників на контрольованих територіях. | 13 | choose up to 2 different territories you control, and all workers on those territories may produce. | | | |
| Resolution module | Доповнення або модуль, який змінює стандартні умови завершення партії за допомогою спеціальних плиток. | 5 | The resolution module changes the way a game of Scythe ends. | | | |
| ENCOUNTERS | Події, у яких можуть брати участь лише персонажі, сплачуючи необхідну вартість за обрані варіанти. | 31 | Only characters may have encounters. | | | |
| COMBAT | Зіткнення, у якому беруть участь виключно персонажі та мехи. | 31 | Only characters and mechs participate in combat (moving a character or mech onto a territory containing an opponent’s worker is not combat). | | | |
| Power | Ресурс, який гравці витрачають під час битв для покращення своїх шансів на перемогу. | 7 | Power is the commodity you will spend in combat. | | | |
| Power Up Tile | Плитка, яка назавжди покращує дію на вашому планшеті. | 6 | Power Up Tiles permanently improve your actions on the Player Mat. | | | |

### Removed by noise filter

| term | reason |
|---|---|
| Move action | common word |

## Pandemic

Proofreading verdicts: ok 40, fix 3, drop 0, unreviewed 0 (2 requests). Models: {'gemini-3.5-flash-lite': 12}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| Archivist | Архіваріус | Роль, що має збільшений ліміт карт на руках та може забирати карти міст із скиду. | 8 | ok | The Archivist’s hand limit is 8 cards. |
| Bio-Terrorist | Біотерарорист | Прихована роль із доповнення, яка діє проти решти гравців. | 1 | fix | Or, even worse, if that fifth disease is being spread by a hidden Bio-Terrorist? |
| Bio-Terrorist challenge |  | Випробування, у якому один гравець грає проти всіх інших учасників. | 2 | ok | Bio-Terrorist challenge: pits one player against the others. |
| Build a Hospital |  | Дія будівництва лікарні у своєму поточному місті шляхом скидання відповідної картки. | 4 | ok | Discard the City card that matches your current city to build a hospital there. |
| Capture |  | Дія, за допомогою якої звичайні гравці можуть зловити біотерарориста, коли він перебуває з ними в одному місті. | 5 | ok | A player who moves and spots the Bio-Terrorist may, if he has any actions left, then choose to capture the Bio-Terrorist. |
| Charter Flight |  | Дія, що дозволяє перелетіти в будь-яке місто, якщо скинути карту міста, де ви зараз перебуваєте. | 4 | ok | Discard the City card that matches the city you are in to move to any city. |
| Containment Specialist | Спеціаліст з локалізації | Роль, яка автоматично прибирає зайві кубики хвороб під час входу до міста. | 8 | ok | When the Containment Specialist enters a city, if 2 or more disease cubes of the same color are present, he removes 1 of them. |
| Direct Flight |  | Дія, яка дозволяє переміститися в місто, назване на зіграній карті міста. | 4 | ok | Discard a City card to move to the city named on the card. |
| Discover a Cure |  | Дія на дослідницькій станції зі створення ліків проти певної хвороби за допомогою п'яти карт одного кольору. | 4 | ok | At any research station, discard 5 City cards of the same color from your hand to cure the disease of that color . |
| Dispatcher |  | Роль, яка може переміщувати чужі фішки так, ніби вони є його власними. | 8 | ok | The Dispatcher may, as an action, either: • move any pawn, if its owner agrees, to any city containing another pawn, or • move another player’s pawn, if its owner agrees, as if it were his own. |
| Epidemic card |  | Картка епідемії, яка притягує нові хвороби та прискорює темп поширення зарази на полі. | 6 | ok | If your draws include any Epidemic cards, immediately do the following steps in order: |
| Epidemiologist | Епідеміолог | Роль, яка може брати карту міста у іншого гравця в тому ж місті без витрати дій. | 8 | ok | The Epidemiologist, once per turn and on her turn (only), may take any City card from a player in the same city. |
| Escape |  | Дія, яку може виконати полонений біотерарорист, скинувши карту зараження, щоб переміститися до відповідного міста. | 6 | ok | Discard an Infection Card to move to its city. |
| Event card | карта події | Особлива карта, яку можна розіграти під час ходу для отримання переваги, причому це не вважається окремою дією. | 7 | ok | During a turn, any player may play Event cards. |
| Field Operative | Польовий оперативник | Роль, яка може збирати кубики хвороб як зразки на свою картку та використовувати їх для лікування. | 8 | ok | The Field Operative may, once per turn as an action, move 1 disease cube from the city he is in and place it as a sample on his role card. |
| Generalist | Генераліст | Роль, яка має змогу виконувати більше дій за один хід порівняно з іншими гравцями. | 8 | ok | The Generalist may do up to 5 actions each turn. |
| Hand limit | ліміт карт на руку | Максимальна кількість карт, яку гравець може тримати на руках у кінці свого ходу. | 6 | ok | If you ever have more than 7 cards in hand |
| hospital |  | Будівля, яку можна звести на ігровому полі для лікування хвороб та куди переміщуються пацієнти. | 8 | ok | Whenever you build a hospital, after placing the hospital onto the board, do the following: |
| Infect Locally |  | Дія біотерарориста, яка дозволяє розмістити один фіолетовий кубик у своєму поточному місті. | 6 | ok | Place 1 purple cube on your current city. |
| Infect Remotely |  | Дія біотерарориста, за якої він скидає карту зараження, щоб виставити фіолетовий кубик у відповідному місті. | 6 | ok | Discard an Infection card to place 1 purple cube (only) on that city. |
| Medic |  | Роль, яка видаляє всі кубики певного кольору з міста за один раз. | 8 | ok | The Medic removes all cubes, not 1, of the same color when doing the Treat Disease action. |
| Mutation challenge |  | Випробування, що додає п'яту фіолетову хворобу, яка поводиться інакше, ніж оригінальні чотири. | 2 | ok | Mutation challenge: adds a 5 th (purple) disease that behaves differently from the original four. |
| Mutation Event card |  | Карта події мутації, яку розігрують одразу після її витягування без витрати дій. | 3 | ok | When a Mutation Event card is drawn, follow its instructions and discard it. |
| Outbreak | спалах | Критична подія, коли хвороба поширюється на сусідні міста через перевищення ліміту кубиків. | 7 | ok | When a disease outbreak occurs, move the outbreaks marker forward |
| overrun hospital |  | Стан лікарні, коли в її місті накопичується чотири або більше пацієнтів одного кольору, через що всі тікають. | 8 | ok | If a city with a hospital ever has 4 or more patients of the same color in it, the hospital is overrun and everyone flees the city. |
| patient |  | Маркер хвороби, який називають пацієнтом. | 8 | fix | move one disease cube (referred to as a “patient” from now on) toward each hospital each turn. |
| prevention token |  | Жетон, який розміщують у сусідньому регіоні під час підготовки до гри. | 12 | fix | Place your prevention token into an adjacent region during setup. |
| purification token |  | Спеціальний жетон, який використовується для очищення води та захисту під час гри. | 8 | ok | Only 6 purification tokens are available in the supply for use at the beginning of the game. |
| Purify Water |  | Дія, яка дозволяє викладати жетони очищення води в сусідні регіони для захисту від хвороб. | 4 | ok | You can do this action two different ways to add 2 purification tokens into an adjacent region: |
| Quarantine Specialist |  | Роль, яка захищає місто та сусідні від появи нових кубиків хвороб і спалахів. | 8 | ok | The Quarantine Specialist prevents both outbreaks and the placement of disease cubes in the city she is in and all cities connected to that city. |
| railroad token |  | Жетон залізниці, який залізничник може розміщувати на полі під час дії будівництва. | 12 | ok | place two consecutive railroad tokens starting from your current city. |
| Research a Disease |  | Дія дослідження хвороби за допомогою карток, яка допомагає запобігти її поширенню. | 4 | ok | While at a city with a hospital, discard 5 City cards matching the color of the hospital from your hand to research the disease of that color. |
| Researcher |  | Роль, що дозволяє передавати картки міста іншим гравцям без потреби збігатися з містом, у якому вони перебувають. | 8 | ok | When doing the Share Knowledge action, the Researcher may give any City card from her hand to another player in the same city as her |
| Sabotage |  | Дія біотерарориста, яка дозволяє прибрати дослідницьку станцію з міста, скинувши відповідну карту зараження. | 6 | ok | Remove a Research Station in your city, discarding an Infection card whose color matches this city. |
| Scientist |  | Роль, якій потрібно менше карт для знаходження ліків від хвороби. | 8 | ok | The Scientist needs only 4 (not 5) City cards of the same disease color to Discover a Cure for that disease. |
| Share Knowledge |  | Дія передавання або отримання карти міста між гравцями, які перебувають в одному місті. | 4 | ok | give the City card that matches the city you are in to another player, or take the City card that matches the city you are in from another player. |
| Shuttle Flight |  | Переміщення між двома науковими станціями без витрати карт. | 4 | ok | Move from a city with a research station to any other city that has a research station. |
| Treat Disease |  | Дія з видалення кубика хвороби з міста. | 4 | ok | Remove 1 disease cube from the city you are in, placing it in the cube supply next to the board. |
| Troubleshooter | Усувач проблем | Роль, яка на початку свого ходу переглядає верхні карти інфекцій. | 8 | ok | The Troubleshooter, at the start of her turn, looks at as many Infection cards as the current infection rate |
| Virulent Strain |  | Це ускладнений варіант хвороби в доповненні, яка поводиться непередбачувано та має додаткові ефекти. | 2 | ok | In the Virulent Strain challenge, a disease has gone out of control in nasty, unpredictable ways. |
| Virulent Strain challenge |  | Це випробування у грі, яке робить одну з хвороб особливо небезпечною та непередбачуваною. | 2 | ok | Virulent Strain challenge: makes one disease particularly nasty in unpredictable ways. |
| Virulent Strain Epidemic card |  | Спеціальна карта епідемії, яку використовують замість звичайних карт епідемій у відповідному випробуванні. | 3 | ok | Prepare the Player Deck (step 5) using Virulent Strain Epidemic cards instead. |
| Yellow Fever | Жовта лихоманка | Історична хвороба жовтого кольору, що особливо сильно вражає портові міста. | 9 | ok | YELLOW – YELLOW FEVER |

### Verifier sample (15 random accepted terms)

| term | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|
| Virulent Strain | Це ускладнений варіант хвороби в доповненні, яка поводиться непередбачувано та має додаткові ефекти. | 2 | In the Virulent Strain challenge, a disease has gone out of control in nasty, unpredictable ways. | | | |
| Medic | Роль, яка видаляє всі кубики певного кольору з міста за один раз. | 8 | The Medic removes all cubes, not 1, of the same color when doing the Treat Disease action. | | | |
| Field Operative | Роль, яка може збирати кубики хвороб як зразки на свою картку та використовувати їх для лікування. | 8 | The Field Operative may, once per turn as an action, move 1 disease cube from the city he is in and place it as a sample on his role card. | | | |
| Scientist | Роль, якій потрібно менше карт для знаходження ліків від хвороби. | 8 | The Scientist needs only 4 (not 5) City cards of the same disease color to Discover a Cure for that disease. | | | |
| Share Knowledge | Дія передавання або отримання карти міста між гравцями, які перебувають в одному місті. | 4 | give the City card that matches the city you are in to another player, or take the City card that matches the city you are in from another player. | | | |
| Infect Remotely | Дія біотерарориста, за якої він скидає карту зараження, щоб виставити фіолетовий кубик у відповідному місті. | 6 | Discard an Infection card to place 1 purple cube (only) on that city. | | | |
| overrun hospital | Стан лікарні, коли в її місті накопичується чотири або більше пацієнтів одного кольору, через що всі тікають. | 8 | If a city with a hospital ever has 4 or more patients of the same color in it, the hospital is overrun and everyone flees the city. | | | |
| hospital | Будівля, яку можна звести на ігровому полі для лікування хвороб та куди переміщуються пацієнти. | 8 | Whenever you build a hospital, after placing the hospital onto the board, do the following: | | | |
| Epidemiologist | Роль, яка може брати карту міста у іншого гравця в тому ж місті без витрати дій. | 8 | The Epidemiologist, once per turn and on her turn (only), may take any City card from a player in the same city. | | | |
| Escape | Дія, яку може виконати полонений біотерарорист, скинувши карту зараження, щоб переміститися до відповідного міста. | 6 | Discard an Infection Card to move to its city. | | | |
| Generalist | Роль, яка має змогу виконувати більше дій за один хід порівняно з іншими гравцями. | 8 | The Generalist may do up to 5 actions each turn. | | | |
| Bio-Terrorist | Прихована роль із доповнення, яка діє проти решти гравців. | 1 | Or, even worse, if that fifth disease is being spread by a hidden Bio-Terrorist? | | | |
| Capture | Дія, за допомогою якої звичайні гравці можуть зловити біотерарориста, коли він перебуває з ними в одному місті. | 5 | A player who moves and spots the Bio-Terrorist may, if he has any actions left, then choose to capture the Bio-Terrorist. | | | |
| Treat Disease | Дія з видалення кубика хвороби з міста. | 4 | Remove 1 disease cube from the city you are in, placing it in the cube supply next to the board. | | | |
| Dispatcher | Роль, яка може переміщувати чужі фішки так, ніби вони є його власними. | 8 | The Dispatcher may, as an action, either: • move any pawn, if its owner agrees, to any city containing another pawn, or • move another player’s pawn, if its owner agrees, as if it were his own. | | | |

### Rejected: quote not verified

Malaria; Typhus; Cholera

## Wingspan

Proofreading verdicts: ok 7, fix 14, drop 0, unreviewed 0 (1 requests). Models: {'gemini-3.5-flash-lite': 9}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| action cube | маркер дії | Квадратний дерев'яний елемент, який гравці використовують для виконання дій та позначення ходів. | 4 | ok | until each player has used all of their available action cubes. |
| Automa | автома | Штучний супротивник для гри. | 1 | fix | The following rules allow for you to play Wingspan against an artificial opponent, called the Automa. |
| Automa deck | колода автоми | Колода карт автоми, які лежать сорочкою догори. | 1 | fix | Shuffle the Automa cards and place them face-down within reach. This is the Automa deck. |
| Bird tray | лоток для птахів | Лоток із відкритими картами, доступними для взяття. | 9 | fix | The cards available for you to draw are the 3 face-up cards on the bird tray and the top card of the bird deck. |
| birdfeeder | годівниця | Лоток, який використовується для утримання кубиків їжі. | 7 | fix | The birdfeeder has a tray to hold the 5 food dice. |
| Cache | запасання | Дія, коли ви кладете жетон їжі на карту птаха. | 10 | fix | Cache: This refers to putting a food token on a bird (the bird is saving the food for later). |
| caching food |  | Зберігання їжі на карті птаха на потім. | 7 | fix | The birds with these powers are known for caching extra food and saving it for later. |
| Current Round Tracker card |  | Карта відстеження поточного раунду, яку розміщують зліва. | 1 | fix | Place the Current Round Tracker card to the left of it, oriented so Round 1 is readable, and its arrow is facing to the right. |
| egg miniature | жетон яйця | Жетон, який береться з запасу, щоб викласти яйце. | 8 | fix | To lay an egg, gain an egg token from the supply |
| food token | жетон їжі | Жетон, який відповідає іконці на кубику. | 7 | fix | Gain a food token matching the icon on the die and place it next to your player mat. |
| goal board | ігрове поле цілей | Планшет, на якому відстежуються цілі в кінці кожного раунду. | 2 | ok | place the goal board on the table with that side facing up |
| habitat | середовище існування | Це область на планшеті гравця, де розміщуються птахи певного типу. | 6 | ok | The three habitats are: forest grassland wetland |
| nest symbols |  | Символи гнізд, які є універсальними і можуть використовуватися як усі типи гнізд. | 8 | fix | nest symbols are wild and can be used as all of the nest types. |
| player mat | планшет гравця | Індивідуальна дошка гравця, що містить середовища існування та треки дій. | 4 | ok | Choose a habitat on your player mat and place an action cube on the leftmost exposed slot in that row. |
| scorepad | блокнот для підрахунку очок | Паперовий блокнот для підсумовування балів наприкінці гри. | 5 | ok | Use the scorepad to add together the following: |
| Star nest | зоряне гніздо | Тип гнізда, який зараховується до цілей. | 3 | fix | Star nests count toward this goal. |
| Steal power |  | Властивість птаха, яка дозволяє красти в іншого гравця. | 11 | fix | Some of the bird powers allow you to “steal” from another player. |
| Teal power |  | Властивість наприкінці раунду, яка взаємодіє з автомою на основі кількості кубиків на тайці цілей. | 11 | fix | For any round end power that asks you to choose “1 other player” or “any 1 player (including yourself)”, the Automa has the number of items being checked equal to the number of Automa cubes on the current round goal tile. |

### Verifier sample (15 random accepted terms)

| term | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|
| habitat | Це область на планшеті гравця, де розміщуються птахи певного типу. | 6 | The three habitats are: forest grassland wetland | | | |
| Current Round Tracker card | Карта відстеження поточного раунду, яку розміщують зліва. | 1 | Place the Current Round Tracker card to the left of it, oriented so Round 1 is readable, and its arrow is facing to the right. | | | |
| Steal power | Властивість птаха, яка дозволяє красти в іншого гравця. | 11 | Some of the bird powers allow you to “steal” from another player. | | | |
| Cache | Дія, коли ви кладете жетон їжі на карту птаха. | 10 | Cache: This refers to putting a food token on a bird (the bird is saving the food for later). | | | |
| caching food | Зберігання їжі на карті птаха на потім. | 7 | The birds with these powers are known for caching extra food and saving it for later. | | | |
| egg miniature | Жетон, який береться з запасу, щоб викласти яйце. | 8 | To lay an egg, gain an egg token from the supply | | | |
| action cube | Квадратний дерев'яний елемент, який гравці використовують для виконання дій та позначення ходів. | 4 | until each player has used all of their available action cubes. | | | |
| Teal power | Властивість наприкінці раунду, яка взаємодіє з автомою на основі кількості кубиків на тайці цілей. | 11 | For any round end power that asks you to choose “1 other player” or “any 1 player (including yourself)”, the Automa has the number of items being checked equal to the number of Automa cubes on the current round goal tile. | | | |
| Automa deck | Колода карт автоми, які лежать сорочкою догори. | 1 | Shuffle the Automa cards and place them face-down within reach. This is the Automa deck. | | | |
| birdfeeder | Лоток, який використовується для утримання кубиків їжі. | 7 | The birdfeeder has a tray to hold the 5 food dice. | | | |
| scorepad | Паперовий блокнот для підсумовування балів наприкінці гри. | 5 | Use the scorepad to add together the following: | | | |
| Bird tray | Лоток із відкритими картами, доступними для взяття. | 9 | The cards available for you to draw are the 3 face-up cards on the bird tray and the top card of the bird deck. | | | |
| nest symbols | Символи гнізд, які є універсальними і можуть використовуватися як усі типи гнізд. | 8 | nest symbols are wild and can be used as all of the nest types. | | | |
| food token | Жетон, який відповідає іконці на кубику. | 7 | Gain a food token matching the icon on the die and place it next to your player mat. | | | |
| goal board | Планшет, на якому відстежуються цілі в кінці кожного раунду. | 2 | place the goal board on the table with that side facing up | | | |

### Removed by noise filter

| term | reason |
|---|---|
| bonus card | common word |
| first player token | common word |
| Round end | common word |

## The Witcher: Old World

Proofreading verdicts: ok 5, fix 28, drop 0, unreviewed 0 (2 requests). Models: {'gemini-3.5-flash-lite': 8}. Errors: none.

### Accepted terms (full list)

| term | translation_uk | definition_uk | page | proof | quote |
|---|---|---|---|---|---|
| Active Player | активний гравець | Гравець, який ініціював дію, тобто чий зараз хід. | 14 | fix | The Player who initiated the action, i.e., it’s currently their Turn. |
| Attribute | атрибут | Один із чотирьох параметрів, зображених на планшеті гравця. | 10 | fix | You have 4 Attributes depicted on your Player Board. |
| Closed Tavern Token |  | Жетон, який розміщують у локації після бою між відьмаками. | 21 | fix | After a Witcher-vs-Witcher Fight, place a Closed Tavern Token on the Location. |
| Combo | комбо | Одна або кілька з'єднаних між собою карт, викладених із руки під час бою. | 22 | fix | From your hand, place 1 or more Cards connected together to form a Combo. |
| Connected Location |  | Найближча локація уздовж шляху, до якої можна дістатися без пропуску локацій. | 12 | fix | The “very next” Location you reach along a path, i.e., you can’t skip over Locations when moving. |
| Defense Attribute | характеристика захисту | Значення, вище якого ваш рівень щита ніколи не може підійматися. | 24 | fix | Your Shield level may never go above your Defense Attribute value. |
| Dice Poker | Покер на кубиках | Мінігра в кості, в яку можна зіграти з іншим відьмаком у тій самій локації. | 13 | ok | You can choose to play Dice Poker with another Witcher at your current Location. |
| Explore | Дослідження | Дія у другій фазі ходу, під час якої можна досліджувати місто або дику місцевість за допомогою спеціальних карт. | 16 | ok | Instead of choosing to Fight or Meditate, you may choose to Explore. |
| Fatigue | втома | Відображає наслідки, які тривалі бої та подорожі справляють на здоров'я відьмака. | 29 | fix | Fatigue represents the toll that long fights and trav- els have on Witcher’s health. |
| Hand-Limit | ліміт карт на руці | Максимальна кількість карт на руці, що дорівнює семи. | 13 | fix | Your Hand-Limit is 7 Cards: if you have 7 Cards in your hand, and you are supposed to draw any number of additional Cards, stop drawing additional Cards; the effect is lost. |
| Instant Result |  | Ефект результату карти дослідження, який застосовується миттєво, якщо немає ключового слова квесту. | 17 | fix | Unless the result has a Quest keyword, the effects are applied instantly. |
| Knocked-Out | знепритомнілий | Стан гравця з порожньою рукою в бою, за якого інший відьмак перемагає. | 23 | fix | If their Hand is empty, they are immediately Knocked-Out; the other Witcher wins the Fight! |
| Life Pool | запас життя | Колода монстра, з якої скидають карти за кожне отримане пошкодження. | 23 | fix | For each Damage suffered, discard 1 Card from the Monster’s Life Pool. |
| Life Pool Deck |  | Колода, що утворюється з об'єднаних і перетасованих скинутих та основних карт дій. | 20 | fix | Combine and shuffle all of your discarded Action Cards with your entire Action Deck; place it nearby as a face-down Deck – this is your Life Pool Deck. |
| Location Action |  | Унікальна дія кожної локації, зображена поряд із нею на головному полі. | 13 | fix | Each Location has a unique Location Action, which is depicted next to it on the main Board. |
| Location Tokens | жетон локації | Жетон, який тримають обличчям донизу поблизу ігрового поля. | 11 | fix | Location Tokens are kept face-down near the Board. |
| Meditate | Медитація | Один із трьох можливих варіантів дій у другій фазі ходу, що дозволяє отримати трофей. | 15 | ok | Instead of choosing to Fight or Explore, you may Meditate. |
| Potion Deck |  | Колода карт зілля, яка лежить на вказаному місці біля ігрового поля. | 6 | fix | Shuffle all Potion Cards; place them in a face-down pile on their indicated space near the Game Board. |
| Potions | зілля | Не використані зілля, які тримають обличчям догори поблизу планшета гравця. | 11 | fix | Keep your unused Potions face up near your Player Board. |
| Quest Result |  | Результат на карті дослідження, який має ключове слово квесту. | 17 | fix | Some results depict a Quest keyword . |
| Reroll | перекидання | Можливість кинути будь-яку кількість своїх кубиків. | 14 | fix | Choose any number of your Dice; then, roll them. |
| Shield | щит | Елемент, на який першочергово застосовуються пошкодження в бою. | 23 | fix | Damage is always applied in this order: Shield, Deck, then Hand |
| Shield Marker |  | Маркер, який розміщується на треку щита. | 8 | fix | Take a Shield Marker (in your chosen color); place it on the “1” spot of the Shield Track. |
| Trail Quest | завдання з вистежування | Завдання, для якого гравець бере жетон місцевості з колоди та кладе на нього 1 золото. | 35 | fix | The Player gets a Terrain Token from the pile, that the Monster is currently occupying. The Player places it face-up (with a Location shown) and places 1 Gold on it – it’s called a Trail Quest. |
| Trail Token | жетон сліду | Жетон, пов'язаний з певною місцевістю монстра, який беруть у разі поразки. | 26 | ok | Take 1 Trail Token matching the Monster’s Terrain |
| Trash | викинути | Назавжди позбутися карти на всю гру. | 29 | fix | when you Trash a Card, you get rid of it for the entire game |
| Trophy | трофей | Нагорода, яку забирають у переможеного. | 27 | fix | Take 1 Witcher Trophy that belongs to the defeated |
| Trophy Track | трек трофеїв | Шкала, на якій гравець просувається вгору після перемоги. | 26 | fix | Move up by 1 on the Trophy Track and suffer the Fatigue |
| Witcher Level | рівень відьмака | Трек рівнів відьмака на ігровому полі. | 7 | fix | place 1 on each of the Level 1 spots of all 4 Attribute tracks and the Witcher Level track. |
| Witcher School | Школа відьмаків | Локація із відповідним символом. | 35 | fix | Locations with this symbol are Witcher Schools. |
| Witcher Specialty | Спеціалізація відьмака | Унікальне вміння відьмака, яке можна тренувати лише у тій Школі відьмаків, до якої він належить. | 35 | ok | Witcher Specialty can be trained only in the school that Witcher belongs to. |

### Verifier sample (15 random accepted terms)

| term | definition_uk | page | quote | correct+useful? | generic word? | language error? |
|---|---|---|---|---|---|---|
| Combo | Одна або кілька з'єднаних між собою карт, викладених із руки під час бою. | 22 | From your hand, place 1 or more Cards connected together to form a Combo. | | | |
| Location Action | Унікальна дія кожної локації, зображена поряд із нею на головному полі. | 13 | Each Location has a unique Location Action, which is depicted next to it on the main Board. | | | |
| Closed Tavern Token | Жетон, який розміщують у локації після бою між відьмаками. | 21 | After a Witcher-vs-Witcher Fight, place a Closed Tavern Token on the Location. | | | |
| Connected Location | Найближча локація уздовж шляху, до якої можна дістатися без пропуску локацій. | 12 | The “very next” Location you reach along a path, i.e., you can’t skip over Locations when moving. | | | |
| Trail Quest | Завдання, для якого гравець бере жетон місцевості з колоди та кладе на нього 1 золото. | 35 | The Player gets a Terrain Token from the pile, that the Monster is currently occupying. The Player places it face-up (with a Location shown) and places 1 Gold on it – it’s called a Trail Quest. | | | |
| Potions | Не використані зілля, які тримають обличчям догори поблизу планшета гравця. | 11 | Keep your unused Potions face up near your Player Board. | | | |
| Explore | Дія у другій фазі ходу, під час якої можна досліджувати місто або дику місцевість за допомогою спеціальних карт. | 16 | Instead of choosing to Fight or Meditate, you may choose to Explore. | | | |
| Shield | Елемент, на який першочергово застосовуються пошкодження в бою. | 23 | Damage is always applied in this order: Shield, Deck, then Hand | | | |
| Hand-Limit | Максимальна кількість карт на руці, що дорівнює семи. | 13 | Your Hand-Limit is 7 Cards: if you have 7 Cards in your hand, and you are supposed to draw any number of additional Cards, stop drawing additional Cards; the effect is lost. | | | |
| Reroll | Можливість кинути будь-яку кількість своїх кубиків. | 14 | Choose any number of your Dice; then, roll them. | | | |
| Dice Poker | Мінігра в кості, в яку можна зіграти з іншим відьмаком у тій самій локації. | 13 | You can choose to play Dice Poker with another Witcher at your current Location. | | | |
| Shield Marker | Маркер, який розміщується на треку щита. | 8 | Take a Shield Marker (in your chosen color); place it on the “1” spot of the Shield Track. | | | |
| Trophy Track | Шкала, на якій гравець просувається вгору після перемоги. | 26 | Move up by 1 on the Trophy Track and suffer the Fatigue | | | |
| Witcher Specialty | Унікальне вміння відьмака, яке можна тренувати лише у тій Школі відьмаків, до якої він належить. | 35 | Witcher Specialty can be trained only in the school that Witcher belongs to. | | | |
| Witcher School | Локація із відповідним символом. | 35 | Locations with this symbol are Witcher Schools. | | | |

### Removed by noise filter

| term | reason |
|---|---|
| Action Card | common word |
| Wager | common word |
