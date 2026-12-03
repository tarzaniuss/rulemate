# Card support check (card_support_check_before)

No LLM. Score = cosine(bge-m3) between a sentence and the citations of its own section/item (quote_translation, else quote); threshold 0.6 (`cite_align.SUPPORT_THRESHOLD`, the chat's weak_support). Rows: latest stored `uk` row per game and kind (22 rows).

## Summary

- sentences judged: 205; below threshold: 28 (13.7%); unchecked (no verified quote / too short): 0
- sentence score quantiles (all judged): p5=0.540, p10=0.576, p25=0.702, p50=0.794, p75=0.869, p90=0.922
- share of sentences below the threshold per card: p10=0.0%, p25=0.0%, p50=9.5%, p75=26.7%, p90=33.0%, max=35.7%
- sensitivity (share of judged sentences below): 0.45: 1.5%, 0.5: 3.4%, 0.55: 7.3%, 0.6: 13.7%, 0.65: 17.6%, 0.7: 24.4%

## Per row

| row | prompt | model | sentences | judged | below | share below | unchecked |
|---|---|---|--:|--:|--:|--:|--:|
| ark-nova:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 12 | 12 | 1 | 8.3% | 0 |
| ark-nova:overview | app-overview-v7 | gemini-3.5-flash-lite | 14 | 14 | 5 | 35.7% | 0 |
| carcassonne:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 7 | 7 | 0 | 0.0% | 0 |
| carcassonne:overview | app-overview-v7 | gemini-3.1-flash-lite | 10 | 10 | 3 | 30.0% | 0 |
| catan:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 8 | 8 | 0 | 0.0% | 0 |
| catan:overview | app-overview-v7 | gemini-3.1-flash-lite | 9 | 9 | 3 | 33.3% | 0 |
| dominion:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 6 | 6 | 0 | 0.0% | 0 |
| dominion:overview | app-overview-v7 | gemini-3.5-flash-lite | 4 | 4 | 1 | 25.0% | 0 |
| game-of-thrones-hbo:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 8 | 8 | 1 | 12.5% | 0 |
| game-of-thrones-hbo:overview | app-overview-v7 | gemini-3.1-flash-lite | 8 | 8 | 0 | 0.0% | 0 |
| pandemic:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 8 | 8 | 0 | 0.0% | 0 |
| pandemic:overview | app-overview-v7 | gemini-3.5-flash-lite | 9 | 9 | 3 | 33.3% | 0 |
| rules-uno-colors-rule-mattel:checklist | app-checklist-v8 | gemini-3.1-flash-lite | 9 | 9 | 0 | 0.0% | 0 |
| rules-uno-colors-rule-mattel:overview | app-overview-v7 | gemini-3.1-flash-lite | 10 | 10 | 1 | 10.0% | 0 |
| scythe:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 11 | 11 | 1 | 9.1% | 0 |
| scythe:overview | app-overview-v7 | gemini-3.5-flash-lite | 11 | 11 | 3 | 27.3% | 0 |
| terraforming-mars:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 11 | 11 | 0 | 0.0% | 0 |
| terraforming-mars:overview | app-overview-v7 | gemini-3.5-flash-lite | 12 | 12 | 2 | 16.7% | 0 |
| the-witcher-old-world:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 8 | 8 | 0 | 0.0% | 0 |
| the-witcher-old-world:overview | app-overview-v7 | gemini-3.1-flash-lite | 10 | 10 | 1 | 10.0% | 0 |
| wingspan:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 10 | 10 | 0 | 0.0% | 0 |
| wingspan:overview | app-overview-v7 | gemini-3.1-flash-lite | 10 | 10 | 3 | 30.0% | 0 |

## Worst sentences (up to 10 per row, lowest support first)

### ark-nova:checklist

- 0.522 (section 11): Перевірте в правилах: мапу та розкладку для партії потрібно адаптувати залежно від кількості гравців або використання просунутих карт чи соло-режиму.
  - citation: The other 4 zoo maps have Map 0 on one side (this is another identical
set of 4). This map is suitable for beginners after the first game.

### ark-nova:overview

- 0.267 (section 5): Спеціальний трек перерв відраховує час, що залишився до наступної перерви.
  - citation: Association work in different zoo associations allows you
to partner with zoos and universities around the world.
- 0.454 (section 4): Розмір будівлі вимірюється кількістю клітинок, які вона займає.
  - citation: This is where you place buildings such as
enclosures (standard or special enclosures), kiosks, pavilions,
or unique buildings.
- 0.545 (section 3): Дії включають карти, будівництво, тварин, асоціації та спонсорів.
  - citation: The most important components in Ark Nova are the 3 different types of Zoo cards. The individual card types will be explained
in detail later.
- 0.584 (section 6): Переможцем стає гравець із найвищим позитивним підсумком переможних балів.
  - citation: At the end of the game, you still get points from your
Final Scoring card(s) , as well as from all your cards with
an end-of-game icon .
- 0.591 (section 2): У свій хід ви обираєте одну з карт дій у слоті на вашому планшеті зоопарку.
  - citation: For your action this turn, you choose the Build action in card slot
4. Shift the card down, to indicate it is being used, and perform the
action a strength of 4. Then, take the Action card into your hand,
move the Action cards in slots 1–3 one slot to the right and place
The Build Action card into t

### carcassonne:overview

- 0.547 (section 0): Гравці по черзі викладають тайли земель (Land tiles), створюючи ландшафт із доріг, міст, монастирів та полів.
  - citation: In this game, players must develop the area around Carcassonne.
- 0.553 (section 3): Основними компонентами є 84 тайли земель та 40 міплів.
  - citation: You may place your meeples on these tiles, where they will become highwaymen, knights, monks, and farmers and hopefully allow you to score as many points as possible.
- 0.587 (section 2): Під час свого ходу гравець спочатку виконує викладання тайла (placing a tile), потім може розмістити на ньому міпл (meeple), а наприкінці — підрахунок очок (scoring a feature) за завершений об'єкт.
  - citation: A game of Carcassonne is played in clockwise order. Starting with the first player, the current player does the following actions in the order listed below, after which it is the next player’s turn, and so on and so forth.

### catan:overview

- 0.468 (section 2): Ваш хід складається з трьох послідовних фаз.
  - citation: On your turn, you can do the following in the order listed:
• You must roll for resource production Y (the result applies to all players).
• You may trade Y resource cards with other players and/or
use maritime trade Y .
• You may build Y roads Y , settlements Y or cities Y and/
or buy development c
- 0.555 (section 4): Ви отримуєте ресурси (resources), коли випадає число на гексі, де стоїть ваше поселення або місто.
  - citation: There are 5 different types of resources (see page 3): grain (from fields), brick (from hills), ore (from mountains), lumber (from forest), and wool (from pasture).
- 0.571 (section 3): Ігрове поле складається з гексів місцевості (terrain hexes).
  - citation: Important: Settlements and
cities may only be placed at
the corners of the terrain
hexes—never along the edges
(see Illustration C). Roads may
only be placed at the edges of the terrain hexes—1 road per
edge (see Illustration D).

### dominion:overview

- 0.538 (section 1): Победником стає гравець, який набрав найбільше очок победи у своїй колоді.
  - citation: The game ends at the end of any player’s turn when either :
1) the Supply pile of Province cards is empty or
2) any 3 Supply piles are empty.

### game-of-thrones-hbo:checklist

- 0.578 (section 4): Ретельно перетасуйте свою колоду для розігрування.
  - citation: Each player shuffles his draw deck until the cards are sufficiently randomized. It is not necessary to shuffle the plot decks.

### pandemic:overview

- 0.448 (section 3): Ви також можете відкривати ліки (discover a cure), перебуваючи на будь-якій дослідницькій станції.
  - citation: You may do up to 4 actions each turn.
Select any combination of the actions listed below.
- 0.563 (section 3): Під час свого ходу ви можете виконувати різні дії, наприклад пересуватися, будувати дослідницькі станції (research station) або лікувати хвороби (treat disease).
  - citation: You may do up to 4 actions each turn.
Select any combination of the actions listed below.
- 0.582 (section 0): Головна мета полягає в тому, щоб відкрити ліки від усіх чотирьох смертельних хвороб.
  - citation: In Pandemic , you and your fellow players are members of a disease control team. You must work together to develop cures
and prevent disease outbreaks, before 4 deadly diseases (Blue, Yellow, Black, and Red) contaminate humanity.
Pandemic is a cooperative game. The players all win or lose together.


### rules-uno-colors-rule-mattel:overview

- 0.563 (section 3): Також є картки живлення (Power Cards), які ви розміщуєте на спеціальних підставках для пластикових карт.
  - citation: 112 карт таким чином: 17
блакитних карт - 1 до 9
17 зелених карт - 1 до 9
17 Червоні картки - 1 до 9
17 Жовті картки - 1 до 9
8 карт DrawTwo - По 2 в синьому, зеленому, червоному та жовтому кольорах
4 карти зворотного ходу - По 1 в синьому, зеленому, червоному та жовтому кольорах
4 карти пропуску - 

### scythe:checklist

- 0.574 (section 6): Візьміть стартові карти бою та карти цілей згідно зі своїми планшетами.
  - citation: COMBAT CARDS: Draw the
indicated number of
combat cards. The number
of combat cards you have
is public information,
but the content of those
cards is kept secret from
opponents.

### scythe:overview

- 0.516 (section 5): У бою беруть участь лише персонажі та мехи.
  - citation: Only characters may have encounters. To choose
an option on the encounter card, you must be able to pay the
cost (if any). All resources, units, or structures gained from
an encounter card go on the territory where the encounter
occurred.
- 0.537 (section 1): Перемагає гравець із найбільшою кількістю монет.
  - citation: The game immediately ends when a player places their 6th star token, even if they have other things they could do that
turn or other things would happen afterwards.
- 0.548 (section 4): Витрачати можна лише ресурси з контрольованих територій.
  - citation: You control a territory if you have at least one unit there (a character, worker, or mech) OR
if you have a structure there with no enemy characters, workers, or mechs.

### terraforming-mars:overview

- 0.425 (section 4): До стандартних ресурсів належать мегакредити (MegaCredits, M€), сталь, титан, рослини, енергія та тепло.
  - citation: The player board keeps track of your current resources and production. Resource cubes are placed in their respective boxes, and player markers are used on the production tracks. In the game, resource icons refer to resource cubes, while resource icons inside brown boxes refer to production of that r
- 0.595 (section 3): На своєму ходу у фазі дій гравці можуть розігрувати карти, використовувати стандартні проєкти чи здійснювати інші доступні дії.
  - citation: The central game board has tracks for temperature, oxygen level, terraform rating, and generations. There is a surface map where you add ocean tiles, greenery tiles, and city tiles as the game progresses. There is also a list of standard projects available to all players, as well as milestones and a

### the-witcher-old-world:overview

- 0.491 (section 3): Кожен гравець починає з унікальною колодою карт дій (Action Cards).
  - citation: To Move: Discard a Card from your hand to move your miniature to a Connected Location.

### wingspan:overview

- 0.499 (section 2): Протягом кожного раунду гравці ходять по черзі за годинниковою стрілкою, поки не використають усі доступні кубики дій (action cubes).
  - citation: On your turn, you will take 1 of 4 actions, as shown on the left side of your player mat:
- 0.547 (section 0): Це змагальна гра зі збору птахів та побудови рушія (engine-building).
  - citation: You are bird enthusiasts—researchers, bird watchers, ornithologists, and collectors—seeking to discover and attract the best birds to your aviary.
- 0.591 (section 1): Гра закінчується після завершення 4 раундів.
  - citation: The winner is the player with the most points accumulated from birds, bonus cards, end-of-round goals, eggs, cached food, and tucked birds.

