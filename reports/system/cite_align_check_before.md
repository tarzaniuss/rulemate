# Cite-align check (threshold 0.45)

Pool: 159 real answers with citations. Markers [n] = quote n supports the sentence before it. Embedder: bge-m3 (cuda). Weights: emb 0.6, stems 0.3, numbers 0.1.

## Threshold sweep (all answers of the pool)

| thr | citations attached | sentences with marker | avg markers/attached cit |
|---|---|---|---|
| 0.35 | 314/321 (98%) | ~317/419 | 1.10 |
| 0.4 | 294/321 (92%) | ~301/419 | 1.10 |
| 0.45 | 262/321 (82%) | ~263/419 | 1.09 |
| 0.5 | 226/321 (70%) | ~227/419 | 1.06 |
| 0.55 | 162/321 (50%) | ~164/419 | 1.04 |
| 0.6 | 119/321 (37%) | ~122/419 | 1.05 |
| 0.65 | 89/321 (28%) | ~98/419 | 1.07 |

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

### ab:qd_carcassonne_01:off  Q: How many people can play Carcassonne, and how do you win?

```
Carcassonne can be played by 2 to 5 players, and you win by having the highest total score at the end of the game.[1][2]
```
- [1] attached to sentences [0]; best scores [0.54] (sent [0])
  - original: for 2 to 5 players aged 7 and up
- [2] attached to sentences [0]; best scores [0.5] (sent [0])
  - original: After the final scoring the player with the highest score is proclaimed the winner

### db:72  Q: -

```
Згідно з базовою грою Catan, щоб виграти, ви повинні першим досягти 10 або більше переможних очок (VP) і заявити про перемогу у свій хід.[1][2]
```
- [1] attached to sentences [0]; best scores [0.48] (sent [0])
  - original: If you have—or reach—10 victory points on your turn, the game ends immediately and you win!
- [2] attached to sentences [0]; best scores [0.53] (sent [0])
  - original: The first player to reach (be at) 10 victory points (VPs) on his/her turn wins the game.

### db:220  Q: -

```
У цій грі учасники по черзі викладають тайли земель (Land tiles), щоб створювати ландшафт із доріг, міст, монастирів і полів, а також розміщують на них своїх міплів (meeples) для заробляння очок.[1][2]
```
- [1] attached to sentences [0]; best scores [0.5] (sent [0])
  - original: One after the other, players will place tiles. This is how, one tile at a time, a landscape of roads, cities, monasteries,
and fields will be created and expanded.
- [2] attached to sentences [0]; best scores [0.49] (sent [0])
  - original: You may place your meeples on these tiles, where they will become
highwaymen, knights, monks, and farmers and hopefully allow you to score as many points as possible.

### db:295  Q: -

```
Карти переможного очка можна розіграти під час свого ходу навіть у той самий хід, коли ви їх придбали.[1][2] Тримайте карти розвитку в таємниці, доки не досягнете необхідної кількості переможні очки для перемоги.
```
- [1] attached to sentences [0]; best scores [0.67, 0.41] (sent [0, 1])
  - translation: Ви можете зіграти будь-яку кількість карт переможних очок під час свого ходу, навіть під час ходу, коли ви їх придбали.
  - original: You may play
any number of victory point cards during your
turn, even during the turn you purchase them.
- [2] attached to sentences [0]; best scores [0.52, 0.44] (sent [0, 1])
  - translation: Виняток: Якщо ви купуєте карту, і це карта переможного очка, яка доводить ваш рахунок до 10 очок, ви можете негайно відкрити цю карту (і всі інші карти переможних очок) та оголосити про перемогу.
  - original: Exception: If you buy a card and
it is a victory point card Y that
brings you to 10 points, you may
immediately reveal this card
(and all other VP cards) and
You only reveal victory point
victory points and declares victory.

### db:36  Q: -

```
Правила гри розраховані також на гру вдвох? У наданих правилах зазначено особливості для гри вдвох відсутні, проте згадується гра для 3 гравців: якщо грають троє, червона позиція на початковій карті не використовується (або червоні фішки прибираються).[1][2]
```
- [1] attached to sentences [1]; best scores [0.52, 0.32] (sent [1, 0])
  - original: Note: If you are playing a 3-player game, nobody plays the red position indicated on the starting map.
- [2] attached to sentences [1]; best scores [0.49, 0.32] (sent [1, 0])
  - original: If only 3 are playing, remove the red pieces.

### ab:qd_dominion_05:off  Q: Я граю Remodel і викидаю з руки Estate. Карту якої максимальної вартості я можу взяти? А якщо в мене ще є 3 Gold в руці, можу доплатити й узяти дорожчу карту?

```
Максимальна вартість карти, яку можна отримати, — 4 монети (Estate коштує 2, а Remodel дозволяє отримати карту вартістю до 2 монет більше).[1] Ви не можете використати Gold у руці, щоб доплатити і взяти дорожчу карту, бо правила явно забороняють використовувати монети з Treasure‑карт для підвищення вартості карти, яку ви отримуєте.[2]
```
- [1] attached to sentences [0]; best scores [0.61, 0.38] (sent [0, 1])
  - translation: Отримана карта може коштувати не точно на 2 монети більше, а будь‑яку суму до цього включно.
  - original: The gained card need not cost exactly 2 coins more than the trashed card; it can cost that much or any amount less.
- [2] attached to sentences [1]; best scores [0.65, 0.46] (sent [1, 0])
  - translation: Ви не можете використати монети з Treasure‑карт або попередніх дій, щоб підвищити вартість карти, яку отримуєте.
  - original: You cannot use coins from Treasures or previous Actions (like the Market) to increase the cost of the card you may gain.

### ab:qd_pandemic_03:on  Q: Що таке спалах (outbreak) у Pandemic і що таке ланцюгова реакція?

```
Спалах (outbreak) – це коли в місті вже є 3 кубики хвороби певного кольору і треба розмістити ще один; замість четвертого кубика переміщується маркер спалахів і на кожне суміжне місто кладеться по одному кубику цього кольору.[1] Якщо в якомусь з цих міст вже є 3 кубики, замість четвертого кубика виникає ланцюгова реакція спалаху – ще раз пересувається маркер спалахів і кубики поширюються далі, причому міста, які вже мали спалах у цьому кроці, більше не отримують кубики.[2]
```
- [1] attached to sentences [0]; best scores [0.59, 0.5] (sent [0, 1])
  - original: When a disease outbreak occurs, move the outbreaks marker forward 1 space on the Outbreaks Track. Then, place 1 cube of the disease color on every city connected to the city. If any of them already has 3 cubes of the disease color, do not place a 4 th cube in those cities. Instead, in each of them, 
- [2] attached to sentences [1]; best scores [0.61, 0.5] (sent [1, 0])
  - translation: Коли відбувається ланцюгова реакція спалаху, спочатку переміщують маркер спалахів на 1 клітинку. Потім кладуть кубики, як описано вище, за винятком того, що в міста, які вже мали спалах (або ланцюгову реакцію спалаху) під час розв’язання поточної карти інфекції, більше не додають кубик.
  - original: When a chain reaction outbreak occurs, first move the outbreaks marker forward 1 space. Then, place cubes as above, except do not add a cube to cities that have already had an outbreak (or a chain rea ction outbreak) as part of resolving the current Infection card.

### ab:qd_catan_02:on  Q: Як почати гру в Catan: хто і в якому порядку розставляє перші поселення та дороги?

```
Першим розташовує поселення та дорогу той, хто отримав найвищий результат на двох кубиках – це стартовий гравець. Він ставить одне поселення на вільному перетині за своїм вибором і прилеглу дорогу. Інші гравці потім йдуть за годинниковою стрілкою, кожен розміщує по одному поселення та прилеглій дорозі, дотримуючись правила відстані.

Після того, як усі гравці поставили перше поселення і дорогу, починається другий раунд.[2] Останній гравець першого раунду (той, хто ставив останнє перше поселення) будує друге поселення і прилеглу дорогу.[2] Далі інші гравці йдуть проти годинникової стрілки, кожен ставляючи друге поселення і дорогу. Друге поселення може бути на будь‑якому вільному перетині, якщо дотримано правила відстані, і не обов’язково має бути з’єднане з першим поселенням; дорога повинна бути прикріплена до другого поселення в будь‑якому з трьох можливих напрямків.
```
- [1] attached to sentences NONE; best scores [0.44, 0.42] (sent [0, 3])
  - original: Each player rolls both dice. The player who rolls highest is the starting player and begins. The starting player places a settlement on an unoccupied intersection Y of his choice. He places a road adjacent to this settlement. The other players then follow clockwise. Everyone places 1 settlement and 
- [2] attached to sentences [3, 4]; best scores [0.47, 0.46] (sent [3, 4])
  - original: Once all players have built their first settlement, the player who went last in the first round begins round two: he builds his second settlement and its adjacent road. ... The second settlement can be placed on any unoccupied intersection, as long as the Distance Rule is observed. It doesn’t have t

### ab:qd_dominion_01:on  Q: Про що гра Dominion і як у ній перемогти та коли гра закінчується?

```
Dominion — це гра, у якій кожен гравець будує свою колоду з карток, купуючи та отримуючи їх під час гри, і в кінці підраховує переможні очки; переможець – той, у кого їх найбільше (при рівності виграє гравець, який зробив найменше ходів).[1][3] Гра закінчується, коли або купа провінційних карток порожня, або порожні будь‑які три купи постачання.[2]
```
- [1] attached to sentences [0]; best scores [0.56, 0.31] (sent [0, 1])
  - translation: Це гра у створення колоди карт. Колода – це ваш Dominion. Вона містить ваші ресурси, переможні очки та те, що ви можете робити.
  - original: This is a game of building a deck of cards. The deck is your Dominion. It contains your resources, victory points, and the things you can do.
- [2] attached to sentences [1]; best scores [0.5, 0.32] (sent [1, 0])
  - original: The game ends at the end of any player’s turn when either : 1) the Supply pile of Province cards is empty or 2) any 3 Supply piles are empty.
- [3] attached to sentences [0]; best scores [0.51, 0.34] (sent [0, 1])
  - translation: Гравець з найбільшою кількістю переможних очок виграє. Якщо найвищі бали рівні, переможець – гравець, який зробив найменше ходів.
  - original: The player with the most victory points wins. If the highest scores are tied at the end of the game, the tied player who has had the fewest turns wins the game.

### ab:qd_dominion_01:off  Q: Про що гра Dominion і як у ній перемогти та коли гра закінчується?

```
Dominion — це гра, у якій кожен гравець будує свою колоду (Dominion) з карт у загальній поставці, купуючи скарби, переможні карти та дії. Гра закінчується, коли в кінці чийогось ходу спорожніє купка провінцій або будь‑які три купки в поставці.[2] Після цього підраховують переможні очки на всіх картах у колоді, і перемога належить гравцю з найбільшою кількістю переможних очок (при нічиїх – виграє той, хто зробив менше ходів).[1][3]
```
- [1] attached to sentences [2]; best scores [0.6, 0.4] (sent [2, 0])
  - translation: Гравець з найбільшою кількістю переможних очок у своїй колоді в кінці гри виграє.
  - original: The player with the most victory points in his Deck at game end wins.
- [2] attached to sentences [1]; best scores [0.48, 0.36] (sent [1, 2])
  - original: The game ends at the end of any player’s turn when either : 1) the Supply pile of Province cards is empty or 2) any 3 Supply piles are empty.
- [3] attached to sentences [2]; best scores [0.65, 0.37] (sent [2, 0])
  - translation: Гравець з найбільшою кількістю переможних очок виграє. Якщо найвищі бали рівні, перемога переходить до гравця з найменшою кількістю ходів.
  - original: The player with the most victory points wins. If the highest scores are tied at the end of the game, the tied player who has had the fewest turns wins the game.

### ab:qd_dominion_02:off  Q: Що робити у свій хід у Dominion і в якому порядку?

```
У свій хід ви проходите три основні фази у такому порядку:
1. Фаза дії (action phase) – граєте одну (або більше, якщо отримали додаткові) дію‑картку.[1]
2. Фаза купівлі (buy phase) – використовуєте монети, щоб купити карти з постачання.[1]
3. Фаза прибирання (clean-up phase) – кладете всі зіграні та залишені в руці карти у стопку скидання, потім добираєте 5 нових карт у руку.[3]
Після фази прибирання починається новий хід з новою рукою.[2]

Це лише перші кроки; підготовка продовжується в правилах (с. 13–16).
```
- [1] attached to sentences [1, 2]; best scores [0.47, 0.45] (sent [2, 1])
  - translation: Оскільки у вас на початку гри немає карт дії, ви пропускаєте фазу дії і переходите безпосередньо до фази купівлі
  - original: As you have no action cards to start the game, you skip the action phase and go directly to the buy phase
- [2] attached to sentences [4]; best scores [0.55, 0.46] (sent [4, 3])
  - translation: Після завершення купівлі ви переходите до фази прибирання
  - original: After completing your Buy, you go to the Clean-up phase
- [3] attached to sentences [3]; best scores [0.59, 0.36] (sent [3, 2])
  - translation: Наприкінці ходу гравець кладе всі зіграні карти та ті, що залишилися в руці, у свою стопку скидання
  - original: At the end of a player’s turn, he places all the cards he played and those still in his hand on his Discard pile

### ab:qd_dominion_02:off  Q: Що робити у свій хід у Dominion і в якому порядку?

```
У свій хід ви проходите три фази у такому порядку:
1. Фаза дії – граєте одну (або більше, якщо отримали додаткові) дію, використовуючи карти дії у руці.[2]
2. Фаза купівлі – граєте карти скарбів, підраховуєте монети і купуєте одну (або більше) карту з постачання, розміщуючи її у стопці скидання.
3. Фаза прибирання – усі зіграні карти та залишки карт у руці кладете у стопку скидання, потім добираєте 5 карт; якщо колода порожня, перемішуєте стопку скидання у нову колоду перед добором.[1][3]

Це лише перші кроки; підготовка продовжується в правилах (с. 13–16).
```
- [1] attached to sentences [3]; best scores [0.57, 0.45] (sent [3, 2])
  - translation: Наприкінці ходу гравець розкладає всі зіграні карти та ті, що залишилися в руці, у свою стопку скидання.
  - original: At the end of a player’s turn, he places all the cards he played and those still in his hand on his Discard pile.
- [2] attached to sentences [1]; best scores [0.51, 0.45] (sent [1, 2])
  - translation: Під час кожного ходу гравець має право на 1 дію і 1 купівлю, але може отримати більше завдяки картам дії.
  - original: During each turn, a player is allowed 1 Action and 1 Buy, but may be entitled to more based on Action cards played.
- [3] attached to sentences [3]; best scores [0.55, 0.43] (sent [3, 2])
  - translation: Якщо колода вичерпується і гравцю потрібно добрати або відкрити карти, він перемішує свою стопку скидання, щоб сформувати нову колоду.
  - original: If his Deck is exhausted and the player needs to draw or reveal cards from his Deck, he shuffles his Discard pile to reform his Deck.

### ab:qd_pandemic_02:on  Q: Покроково: як підготувати Pandemic до гри втрьох?

```
Підготовка Pandemic для 3‑гравців:
1. Розкласти ігрове поле та всі фішки.
2. Розмістити 6 наукових станцій і кубики хвороб у запасі, розділивши їх за кольорами.[1]
3. Поставити маркер спалахів на «0» на смузі спалахів.
4. Поставити 4 маркери ліків («флакон» вгору) біля індикаторів відкритих ліків.
5. Дати кожному гравцю фішку‑пішку та рольову картку, залишивши зайві рольові картки та пішки в стороні.
6. Взяти картки епідемій з колоди гравців і відкласти їх до кроку 5 (пізніше).[2]
7. Перетасувати решту карток гравців (міські та подієві), роздати кожному гравцю по 3 карти (для 3‑гравців) і залишити колоду гравців.[2]
8. Поставити маркер інфекції на найлівіше «2» на смузі інфекції.[3]
9. Перетасувати інфекційні картки, відкрити перші 3, на кожне місто покласти 3 кубики хвороби відповідного кольору; відкрити ще 3, покласти по 2 кубика; відкрити ще 3, покласти по 1 кубику (всього 9 міст).[3]
```
- [1] attached to sentences [2]; best scores [0.53, 0.44] (sent [2, 4])
  - original: Place the board within easy reach of all players. Put the 6 research stations and disease cubes nearby. Separate the cubes by color into 4 supply piles. Place 1 research station in Atlanta.
- [2] attached to sentences [6, 7]; best scores [0.56, 0.52] (sent [7, 6])
  - original: Give each player cards and a pawn ... Remove from the game the remaining Role cards and pawns. Take the Epidemic cards out the Player Deck and set them aside until Step 5. Shuffle the other Player cards (City and Event cards). Deal cards to the players to form their initial hands. ... 3-player game 
- [3] attached to sentences [8, 9]; best scores [0.55, 0.49] (sent [9, 8])
  - original: Place infection rate marker on the left-most “2” space of the Infection Rate Track. Shuffle the Infection cards and flip over 3 of them. Put 3 disease cubes of the matching color on each of these cities. Flip over 3 more cards: put 2 disease cubes on each of these cities. Flip over 3 more cards: put

### db:337  Q: -

```
Для підготовки до партії виконайте такі кроки згідно з правилами базової гри:
1. Розмістіть ігрове поле на столі у межах досяжності всіх гравців, покладіть поруч кубики хвороб (disease cubes), розділивши їх на 4 стоси постачання за кольорами, а також 6 наукових станцій (research stations).[1] Розмістіть 1 наукова станція (research station) в Атланті.
2. Покладіть маркер спалахів (outbreaks marker) на нульову позначку треку спалахів, а 4 маркери ліків (cure markers) «пляшечкою» догори біля індикаторів знайдених ліків.[2]
3. Роздайте кожному гравцю картки та фішку (pawn) відповідно до кількості учасників та ролей, приберіть зайві ролі та фішки, а картки епідемій (Epidemic cards) відкладіть. Перетасуйте інші картки гравців і роздайте початкові руки залежно від кількості гравців.
4. Покладіть маркер темпу зараження на ліву позначку «2» треку темпу зараження, перетасуйте картки зараження та викладіть 9 карток у три етапи, виставляючи на відповідні міста по 3, 2 та 1 кубику хвороб.[3] Складіть ці 9 карток у стос скидання зараження, а решту сформулюють колоду зараження.
5. Підготуйте колоду гравців (Player Deck), обравши кількість карток епідемій залежно від складності, розділивши решту карток на рівні стоси, замішавши по 1 картці епідемії в кожен і склавши стоси разом.
```
- [1] attached to sentences [1]; best scores [0.94, 0.81] (sent [1, 2])
  - translation: Розмістіть ігрове поле в межах легкого досяжності для всіх гравців. Покладіть поруч 6 наукових станцій та кубики хвороб. Розділіть кубики за кольором на 4 стоси постачання. Покладіть 1 наукову станцію в Атланті.
  - original: Place the board within easy reach of all players. Put the 6 research
stations and disease cubes nearby. Separate the cubes by color into
4 supply piles. Place 1 research station in Atlanta.
- [2] attached to sentences [3]; best scores [0.89, 0.47] (sent [3, 1])
  - translation: Покладіть маркер спалахів на поле «0» треку спалахів. Покладіть 4 маркери ліків стороною з «пляшечкою» вгору біля індикаторів знайдених ліків.
  - original: Place the outbreaks marker on the “0” space of the
Outbreaks Track. Place the 4 cure markers, “vial” side up,
near the Discovered Cure Indicators.
- [3] attached to sentences [6]; best scores [0.72, 0.61] (sent [6, 7])
  - translation: Підготуйте колоду гравців 5 Покладіть маркер темпу зараження 3 та заражте 9 міст Покладіть маркер темпу зараження на крайню ліву клітинку «2» треку темпу зараження. Перетасуйте картки зараження та переверніть 3 з них.
  - original: Prepare the Player Deck
5
Place the infection rate marker
3 and infect 9 cities
Place the infection rate marker on the left-most “2” space of the
Infection Rate Track. Shuffle the Infection cards and flip over 3 of them.

## Decision (read by hand, no model as judge)

Borderline sample (random 9 per band from the whole pool, best sentence vs. quote): band 0.45-0.50 - 9/9 sentences
really are the ones the quote supports (e.g. 13 cards -> discard 6; game end condition; start player); band 0.40-0.45 -
about 6/9 right, errors are generic sentences or citations that do not match the answer (Atlanta setup vs. infection-rate
quote); band 0.35-0.40 - mostly wrong or only topical. THRESHOLD = 0.45: ~82% of the citations get a marker, practically
no misleading markers; the rest stay in the list under the answer. A wrong marker is worse than a missing one.
