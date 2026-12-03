# Cite-align check (threshold 0.45)

Pool: 189 real answers with citations. Markers [n] = quote n supports the sentence before it. Embedder: bge-m3 (cuda). Weights: emb 0.6, stems 0.3, numbers 0.1.

## Threshold sweep (all answers of the pool)

| thr | citations attached | sentences with marker | avg markers/attached cit |
|---|---|---|---|
| 0.35 | 407/414 (98%) | ~426/547 | 1.10 |
| 0.4 | 391/414 (94%) | ~411/547 | 1.10 |
| 0.45 | 367/414 (89%) | ~373/547 | 1.10 |
| 0.5 | 333/414 (80%) | ~336/547 | 1.08 |
| 0.55 | 270/414 (65%) | ~282/547 | 1.07 |
| 0.6 | 219/414 (53%) | ~231/547 | 1.07 |
| 0.65 | 178/414 (43%) | ~188/547 | 1.06 |

## Examples

### ab:qd_catan_05:off  Q: Випала 7. У мене 13 карт ресурсів, а в сусіда рівно 7. Скільки карт скидаємо ми обоє?

```
Ти скидаєш 6 карт, а сусід нічого не скидає.[1]
```
- [1] attached to sentences [0]; best scores [0.46] (sent [0])
  - translation: Якщо ви кидаєте «7», ніхто не отримує ресурси. Замість цього кожен гравець, у якого більше 7 карт ресурсів, має вибрати половину (округлену вниз) своїх карт і повернути їх у банк.
  - original: If you roll a “7,” no one receives any resources. Instead, every player who has more than 7 resource cards must select half (rounded down) of his resource cards and return them to the bank.
- [2] attached to sentences NONE; best scores [0.43] (sent [0])
  - translation: Будь‑який гравець, у якого більше 7 карт ресурсів (тобто 8 і більше), має вибрати і скинути половину їх.
  - original: Any player with more than 7 resource cards (i.e., 8 or more) must choose and discard half of them.

### ab:qd_pandemic_05:on  Q: Нас троє, граємо на рівні складності Standard. Скільки карт отримує кожен на початку і скільки карт Epidemic іде в колоду гравців?

```
У грі з трьома гравцями кожному роздають по 3 карти, а до колоди гравців додають 5 карт епідемії (рівень Standard).[1][2]
```
- [1] attached to sentences [0]; best scores [0.66] (sent [0])
  - translation: Кожному гравцю роздаються карти відповідно до кількості гравців: 2‑гравці – 4 карти, 3‑гравці – 3 карти, 4‑гравці – 2 карти.
  - original: Give each player cards and a pawn ... Give cards according to the number of players:
# of players Cards
2-player game 4
3-player game 3
4-player game 2
- [2] attached to sentences [0]; best scores [0.61] (sent [0])
  - translation: Встановлюють рівень складності, використовуючи 4, 5 або 6 карт епідемії для Introductory, Standard або Heroic гри відповідно.
  - original: Set the game’s difficulty level, by using either 4, 5, or 6 Epidemic cards, for an Introductory, Standard, or Heroic game.

### db:158  Q: -

```
У грі Ark Nova (арк нова) кінець гри настає тоді, коли маркери привабливості та захисту природи зустрічаються або перетинають один одного на шкалах.
```
- [1] attached to sentences NONE; best scores [0.35] (sent [0])
  - original: These two tracks progress in opposite directions – if your counters meet, the game ends.
- [2] attached to sentences NONE; best scores [0.37] (sent [0])
  - original: if your counters meet, the game ends.

### db:78  Q: -

```
Згідно з базовою грою Catan, якщо у вас більше 7 ресурсних карт (тобто 8 або більше), ви повинні обрати та скинути половину з них (округлюючи в меншу сторону), тобто у вашому випадку треба скинути 4 карти.[1][2]
```
- [1] attached to sentences [0]; best scores [0.53] (sent [0])
  - original: Any player with more than 7 resource cards (i.e., 8 or more) must choose and discard half of them.
- [2] attached to sentences [0]; best scores [0.47] (sent [0])
  - original: If you hold an odd number of cards, round down (e.g., if you have 9 resource cards, you discard 4).

### db:36  Q: -

```
Правила гри розраховані також на гру вдвох? У наданих правилах зазначено особливості для гри вдвох відсутні, проте згадується гра для 3 гравців: якщо грають троє, червона позиція на початковій карті не використовується (або червоні фішки прибираються).[1][2]
```
- [1] attached to sentences [1]; best scores [0.52, 0.32] (sent [1, 0])
  - original: Note: If you are playing a 3-player game, nobody plays the red position indicated on the starting map.
- [2] attached to sentences [1]; best scores [0.49, 0.32] (sent [1, 0])
  - original: If only 3 are playing, remove the red pieces.

### db:501  Q: -

```
Щоб почати гру, кожен гравець отримує мапа зоопарку (zoo map), набір карти дій (action cards) і набирає 8 карти зоопарку (zoo cards), з яких залишає на руці 4.[1][2] Під час партії ви розігруєте карти, будуєте вольєри та просуваєтеся на трек привабливості (Appeal track) і лічильник охорони природи (Conservation counter), прагнучи набрати якомога більше балів.
```
- [1] attached to sentences [0]; best scores [0.58, 0.36] (sent [0, 1])
  - translation: Візьміть по одному набору карт дій, що складаються з типів карт «Будівництво», «Карти», «Тварини», «Асоціація» та «Спонсори».
  - original: Take one set of Action cards each, consisting of the card types Build , Cards , Animals , Association , and Sponsors .
- [2] attached to sentences [0]; best scores [0.8, 0.37] (sent [0, 1])
  - translation: Візьміть 8 карт зоопарку. Виберіть 4 з них, щоб залишити як карти в руці, а решту 4 карти скиньте на стопку скидання обличчям догори на місці скидання на ігровому полі.
  - original: F Draw 8 Zoo cards. Choose 4 of them to keep as hand cards and discard the remaining 4 cards to a face-up discard pile on the discard space on the board.

### db:269  Q: -

```
The goal of the game is to settle the island of Catan. To set up, players assemble the frame, place terrain hexes and number tokens, and take their color's settlements, cities, and доріг (roads), placing their initial settlements and roads on the board.[1] On your turn, you complete three phases in order: rolling for виробництво ресурсів (resource production), trading, and building or buying карти розвитку (development cards).[2] The game continues until a player achieves victory.
```
- [1] attached to sentences [1]; best scores [0.69, 0.5] (sent [1, 0])
  - original: First, assemble the frame as shown. Second, create Catan by placing the 19 terrain hexes on the table—again as shown. Third, place the circular number tokens on top of the designated terrain hexes. Finally, place your settlements and roads.
- [2] attached to sentences [2]; best scores [0.78, 0.39] (sent [2, 3])
  - original: On your turn, you complete these 3 phases in order:
• Roll for Resource Production (the roll applies to all players)
• Trade
• Build

### db:505  Q: -

```
У настільній грі Ark Nova вашою метою є спланувати та побудувати сучасний зоопарк, збираючи тварин і підтримуючи проєкти з охорони природи.[1] Під час підготовки розмістіть ігрове поле в центрі столу, викладіть жетон перерви (Break token), перемішайте колоду карти зоопарку (Zoo cards) і створіть відкритий рядок карт (дисплей), а також розкладіть бонусні жетони (Bonus tiles). Кожен гравець отримує мапу зоопарку (zoo map), гроші та стартові карти в руку. Гра не поділяється на формальні раунди: гравці ходять по черзі за годинниковою стрілкою, виконуючи по одній дії у свій хід за допомогою п'яти карт дій (Action cards), після чого проходять періодичні фази перерви з прибутком та адміністративними етапами.[2] Гра закінчується, коли лічильник привабливості (Appeal track) та лічильник охорони природи зустрічаються або перетинаються, після чого гравці підраховують переможні очки.
```
- [1] attached to sentences [0]; best scores [0.58, 0.38] (sent [0, 2])
  - translation: У грі Ark Nova ви плануєте та будуєте сучасний зоопарк під науковим управлінням.
  - original: In Ark Nova you plan and build a modern, scientifically managed zoo.
- [2] attached to sentences [3]; best scores [0.56, 0.37] (sent [3, 0])
  - translation: У грі Ark Nova немає формальних раундів; натомість гравці просто ходять по черзі (за годинниковою стрілкою), роблячи по одному ходу за раз, доки не спрацює умова закінчення гри.
  - original: Ark Nova does not play in formal rounds; instead, players simply take turns (in clockwise order) taking one turn at a time until the end of the game is triggered.

### db:110  Q: -

```
Згідно з правилами гри Carcassonne, щоб розпочати гру, покладіть стартовий тайл (той, що має темну сорочку) посередині столу, перемішайте решту тайлів і укладіть їх у кілька стопок сорочкою донизу. Роздайте кожному гравцю по 7 меплів обраного кольору, а ще по одному меплу поставте на нульову поділку лічильника очок.[2] Після цього визначте першого гравця.
```
- [1] attached to sentences NONE; best scores [0.42, 0.34] (sent [0, 1])
  - original: Place the start tile (the one with a dark back) in the middle of the table. Shuffle the remaining tiles and set them as different facedown stacks that are easily accessible to all players.
- [2] attached to sentences [1]; best scores [0.54, 0.35] (sent [1, 0])
  - original: Start by distributing 7 meeples of the color of their choice to each player (don’t forget to give yourself some as well). These meeples constitute each player’s personal supply.
- [3] attached to sentences NONE; best scores [0.42, 0.37] (sent [1, 2])
  - original: Then, each of you takes the remaining meeple in their color and sets it on space 0 of the scoreboard.

### ab:qd_dominion_01:off  Q: Про що гра Dominion і як у ній перемогти та коли гра закінчується?

```
Dominion — це гра, у якій кожен гравець будує свою колоду (Dominion) з карт у загальній поставці, купуючи скарби, переможні карти та дії. Гра закінчується, коли в кінці чийогось ходу спорожніє купка провінцій або будь‑які три купки в поставці.[2] Після цього підраховують переможні очки на всіх картах у колоді, і перемога належить гравцю з найбільшою кількістю переможних очок (при нічиїх – виграє той, хто зробив менше ходів).[1][3]
```
- [1] attached to sentences [2]; best scores [0.61, 0.4] (sent [2, 0])
  - translation: Гравець з найбільшою кількістю переможних очок у своїй колоді в кінці гри виграє.
  - original: The player with the most victory points in his Deck at game end wins.
- [2] attached to sentences [1]; best scores [0.48, 0.36] (sent [1, 2])
  - original: The game ends at the end of any player’s turn when either : 1) the Supply pile of Province cards is empty or 2) any 3 Supply piles are empty.
- [3] attached to sentences [2]; best scores [0.66, 0.37] (sent [2, 0])
  - translation: Гравець з найбільшою кількістю переможних очок виграє. Якщо найвищі бали рівні, перемога переходить до гравця з найменшою кількістю ходів.
  - original: The player with the most victory points wins. If the highest scores are tied at the end of the game, the tied player who has had the fewest turns wins the game.

### db:331  Q: -

```
Для підготовки до гри встановіть рівень складності за допомогою 4, 5 або 6 карток епідемій (Epidemic cards) та приберіть решту.[1][3] Розділіть інші картки гравців (Player cards) на якомога рівніші закриті стопки за кількістю епідемій, перемішайте по одній картці епідемії в кожну та складіть стопки у колоду гравців (Player Deck), поклавши менші стопки знизу.[2] У базовій грі (з 4 епідеміями) тримайте картки відкритими перед собою.[3]

Це лише перші кроки; підготовка продовжується в правилах (с. 4–8).
```
- [1] attached to sentences [0]; best scores [1.0, 0.61] (sent [0, 2])
  - translation: Встановіть рівень складності гри, використовуючи 4, 5 або 6 картки епідемій (Epidemic cards) для вступної, стандартної чи героїчної партії. Приберіть з гри всі невикористані картки епідемій (Epidemic cards).
  - original: Set the game’s difficulty level, by using either 4, 5, or 6 Epidemic cards, for an Introductory, Standard, or Heroic game. Remove any unused Epidemic cards from the game.
- [2] attached to sentences [1]; best scores [0.93, 0.77] (sent [1, 0])
  - translation: Розділіть решту карток гравців на стопки обличчям донизу, якомога рівніші за розміром, щоб кількість стопок відповідала кількості карток епідемій (Epidemic cards), які ви використовуєте. Перемішайте 1 картку епідемії (Epidemic cards) у кожну стопку обличчям донизу. Складіть ці стопки, щоб сформувати
  - original: Divide the remaining player cards into face down piles, as equal in size as you can, so that the number of piles matches the number of Epidemic cards you are using. Shuffle 1 Epidemic card into each pile, face down. Stack these piles to form the Player Deck, placing smaller piles on the bottom.
- [3] attached to sentences [0, 2]; best scores [0.74, 0.69] (sent [2, 0])
  - translation: Граючи у вступну гру (4 картки епідемій (Epidemic cards)), викладайте свої картки обличчям догори перед собою, щоб усі гравці могли їх бачити.
  - original: When playing the Introductory game (4 Epidemic cards), place your cards face up in front of you, for all players to see.

### ab:qd_dominion_02:off  Q: Що робити у свій хід у Dominion і в якому порядку?

```
У свій хід ви проходите три фази у такому порядку:
1. Фаза дії – граєте одну (або більше, якщо отримали додаткові) дію, використовуючи карти дії у руці.[2]
2. Фаза купівлі – граєте карти скарбів, підраховуєте монети і купуєте одну (або більше) карту з постачання, розміщуючи її у стопці скидання.
3. Фаза прибирання – усі зіграні карти та залишки карт у руці кладете у стопку скидання, потім добираєте 5 карт; якщо колода порожня, перемішуєте стопку скидання у нову колоду перед добором.[1][3]

Це лише перші кроки; підготовка продовжується в правилах (с. 13–16).
```
- [1] attached to sentences [3]; best scores [0.58, 0.45] (sent [3, 2])
  - translation: Наприкінці ходу гравець розкладає всі зіграні карти та ті, що залишилися в руці, у свою стопку скидання.
  - original: At the end of a player’s turn, he places all the cards he played and those still in his hand on his Discard pile.
- [2] attached to sentences [1]; best scores [0.51, 0.45] (sent [1, 2])
  - translation: Під час кожного ходу гравець має право на 1 дію і 1 купівлю, але може отримати більше завдяки картам дії.
  - original: During each turn, a player is allowed 1 Action and 1 Buy, but may be entitled to more based on Action cards played.
- [3] attached to sentences [3]; best scores [0.56, 0.43] (sent [3, 2])
  - translation: Якщо колода вичерпується і гравцю потрібно добрати або відкрити карти, він перемішує свою стопку скидання, щоб сформувати нову колоду.
  - original: If his Deck is exhausted and the player needs to draw or reveal cards from his Deck, he shuffles his Discard pile to reform his Deck.

### db:325  Q: -

```
Щоб підготувати партію, виконайте такі кроки:
1. Розкладіть ігрове поле, покладіть поруч шість наукова станція (research station) та розділіть кубики хвороб (disease cubes) на чотири запаси за кольорами, а також поставте одну наукову станцію в Атланті.[1][3]
2. Поставте маркер спалахів (outbreaks marker) на нуль на треку спалахів і чотири маркери ліків (cure markers) біля індикаторів знайдених ліків.[2]
3. Роздайте ролі та відповідні пешки, а решту карт ролей та пешок приберіть із гри.
4. Відкладіть картки епідемій, перемішайте решту карт із колода гравців (Player Deck) та роздайте їх гравцям залежно від кількості учасників.
5. Покладіть маркер темпу зараження на початкове значення та послідовно розкрийте дев'ять карт зараження, виклавши на відповідні міста загалом вісімнадцять кубиків хвороб.

Це лише перші кроки; підготовка продовжується в правилах (с. 4–8).
```
- [1] attached to sentences [1]; best scores [0.66, 0.42] (sent [1, 4])
  - original: Place the board within easy reach of all players. Put the 6 research stations and disease cubes nearby. Separate the cubes by color into 4 supply piles. Place 1 research station in Atlanta.
- [2] attached to sentences [2]; best scores [0.95, 0.4] (sent [2, 1])
  - translation: Покладіть маркер спалахів на поділку «0» треку спалахів. Покладіть чотири маркери ліків стороною із зображенням флакона догори біля індикаторів знайдених ліків.
  - original: Place the outbreaks marker on the “0” space of the Outbreaks Track. Place the 4 cure markers, “vial” side up, near the Discovered Cure Indicators.
- [3] attached to sentences [1]; best scores [0.55, 0.42] (sent [1, 5])
  - original: Place the infection rate marker on the left-most “2” space of the Infection Rate Track. Shuffle the Infection cards and flip over 3 of them. Put 3 disease cubes of the matching color on each of these cities. Flip over 3 more cards: put 2 disease cubes on each of these cities. Flip over 3 more cards:

### db:337  Q: -

```
Для підготовки до партії виконайте такі кроки згідно з правилами базової гри:
1. Розмістіть ігрове поле на столі у межах досяжності всіх гравців, покладіть поруч кубики хвороб (disease cubes), розділивши їх на 4 стоси постачання за кольорами, а також 6 наукових станцій (research stations).[1] Розмістіть 1 наукова станція (research station) в Атланті.
2. Покладіть маркер спалахів (outbreaks marker) на нульову позначку треку спалахів, а 4 маркери ліків (cure markers) «пляшечкою» догори біля індикаторів знайдених ліків.[2]
3. Роздайте кожному гравцю картки та фішку (pawn) відповідно до кількості учасників та ролей, приберіть зайві ролі та фішки, а картки епідемій (Epidemic cards) відкладіть. Перетасуйте інші картки гравців і роздайте початкові руки залежно від кількості гравців.
4. Покладіть маркер темпу зараження на ліву позначку «2» треку темпу зараження, перетасуйте картки зараження та викладіть 9 карток у три етапи, виставляючи на відповідні міста по 3, 2 та 1 кубику хвороб.[3] Складіть ці 9 карток у стос скидання зараження, а решту сформулюють колоду зараження.
5. Підготуйте колоду гравців (Player Deck), обравши кількість карток епідемій залежно від складності, розділивши решту карток на рівні стоси, замішавши по 1 картці епідемії в кожен і склавши стоси разом.
```
- [1] attached to sentences [1]; best scores [1.1, 0.96] (sent [1, 2])
  - translation: Розмістіть ігрове поле в межах легкого досяжності для всіх гравців. Покладіть поруч 6 наукових станцій та кубики хвороб. Розділіть кубики за кольором на 4 стоси постачання. Покладіть 1 наукову станцію в Атланті.
  - original: Place the board within easy reach of all players. Put the 6 research
stations and disease cubes nearby. Separate the cubes by color into
4 supply piles. Place 1 research station in Atlanta.
- [2] attached to sentences [3]; best scores [1.05, 0.47] (sent [3, 1])
  - translation: Покладіть маркер спалахів на поле «0» треку спалахів. Покладіть 4 маркери ліків стороною з «пляшечкою» вгору біля індикаторів знайдених ліків.
  - original: Place the outbreaks marker on the “0” space of the
Outbreaks Track. Place the 4 cure markers, “vial” side up,
near the Discovered Cure Indicators.
- [3] attached to sentences [6]; best scores [0.75, 0.62] (sent [6, 8])
  - translation: Підготуйте колоду гравців 5 Покладіть маркер темпу зараження 3 та заражте 9 міст Покладіть маркер темпу зараження на крайню ліву клітинку «2» треку темпу зараження. Перетасуйте картки зараження та переверніть 3 з них.
  - original: Prepare the Player Deck
5
Place the infection rate marker
3 and infect 9 cities
Place the infection rate marker on the left-most “2” space of the
Infection Rate Track. Shuffle the Infection cards and flip over 3 of them.

### db:521  Q: -

```
Хід гравця складається з трьох послідовних етапів: фази дії (Action phase), фази купівлі (Buy phase) та фази прибирання (Clean-up phase).[1][2]

1. Фаза дії — гравець може зіграти карту дії з руки, виклавши її обличчям догори в ігрову зону та виконуючи написані на ній інструкції.
2. Фаза купівлі — гравець може придбати одну карту з резерву (Supply), сплативши її вартість за допомогою монет від зіграних скарбів (Treasure) та ефекту попередніх дій.[4]
3. Фаза прибирання — гравець повинен скинути і зіграти, і незіграні карти у свою стопку скидання (Discard pile), а потім дотягнути п'ять нових карт.[3]
```
- [1] attached to sentences [0]; best scores [0.55, 0.32] (sent [0, 1])
  - translation: Кожен хід складається з трьох фаз (A, B та C) у показаному порядку:
  - original: Each turn has three phases (A, B, and C) in the order shown:
- [2] attached to sentences [0]; best scores [0.6, 0.54] (sent [0, 1])
  - translation: A) Фаза дії (Action phase) — гравець може зіграти дію.
  - original: A) Action phase - the player may play an Action.
- [3] attached to sentences [3]; best scores [0.8, 0.54] (sent [3, 0])
  - translation: C) Фаза прибирання (Clean-up phase) — гравець повинен скинути як зіграні, так і незіграні карти та дотягнути п'ять нових карт.
  - original: C) Clean-up phase - the player must discard both played and unplayed cards and draws five new cards.
- [4] attached to sentences [2]; best scores [0.74, 0.59] (sent [2, 0])
  - translation: У фазі купівлі (Buy phase) гравець може отримати одну карту з резерву (Supply), сплативши її вартість.
  - original: In the Buy phase, the player can gain one card from the Supply by paying its cost.
