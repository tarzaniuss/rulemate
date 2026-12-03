# Card support check (card_support_check_before_full)

No LLM. Score = cosine(bge-m3) between a sentence and the citations of its own section/item (quote_translation, else quote); threshold 0.6 (`cite_align.SUPPORT_THRESHOLD`, the chat's weak_support). Rows: latest stored `uk` row per game and kind (24 rows).

## Summary

- sentences judged: 200; below threshold: 11 (5.5%); unchecked (no verified quote / too short): 12
- sentence score quantiles (all judged): p5=0.595, p10=0.647, p25=0.732, p50=0.804, p75=0.869, p90=0.916
- share of sentences below the threshold per card: p10=0.0%, p25=0.0%, p50=0.0%, p75=9.3%, p90=12.1%, max=33.3%
- sensitivity (share of judged sentences below): 0.45: 0.5%, 0.5: 1.0%, 0.55: 1.5%, 0.6: 5.5%, 0.65: 10.5%, 0.7: 17.5%

## Per row

| row | prompt | model | sentences | judged | below | share below | unchecked |
|---|---|---|--:|--:|--:|--:|--:|
| ark-nova:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 12 | 11 | 0 | 0.0% | 1 |
| ark-nova:overview | app-overview-v8 | gemini-3.5-flash-lite | 6 | 6 | 0 | 0.0% | 0 |
| carcassonne:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 7 | 7 | 0 | 0.0% | 0 |
| carcassonne:overview | app-overview-v7 | gemini-3.1-flash-lite | 10 | 9 | 2 | 22.2% | 1 |
| catan:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 8 | 8 | 0 | 0.0% | 0 |
| catan:overview | app-overview-v8 | gemini-3.5-flash-lite | 6 | 6 | 0 | 0.0% | 0 |
| dominion:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 6 | 6 | 0 | 0.0% | 0 |
| dominion:overview | app-overview-v7 | gemini-3.5-flash-lite | 4 | 3 | 0 | 0.0% | 1 |
| game:checklist | app-checklist-v8 | gemini-3.1-flash-lite | 8 | 8 | 0 | 0.0% | 0 |
| game:overview | app-overview-v7 | gemini-3.5-flash-lite | 10 | 7 | 0 | 0.0% | 3 |
| game-of-thrones-hbo:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 8 | 7 | 0 | 0.0% | 1 |
| game-of-thrones-hbo:overview | app-overview-v7 | gemini-3.1-flash-lite | 8 | 8 | 0 | 0.0% | 0 |
| pandemic:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 8 | 8 | 0 | 0.0% | 0 |
| pandemic:overview | app-overview-v7 | gemini-3.5-flash-lite | 9 | 9 | 3 | 33.3% | 0 |
| rules-uno-colors-rule-mattel:checklist | app-checklist-v8 | gemini-3.1-flash-lite | 9 | 9 | 0 | 0.0% | 0 |
| rules-uno-colors-rule-mattel:overview | app-overview-v7 | gemini-3.1-flash-lite | 10 | 10 | 1 | 10.0% | 0 |
| scythe:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 11 | 11 | 1 | 9.1% | 0 |
| scythe:overview | app-overview-v7 | gemini-3.5-flash-lite | 11 | 9 | 1 | 11.1% | 2 |
| terraforming-mars:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 11 | 11 | 0 | 0.0% | 0 |
| terraforming-mars:overview | app-overview-v7 | gemini-3.5-flash-lite | 12 | 11 | 1 | 9.1% | 1 |
| the-witcher-old-world:checklist | app-checklist-v8 | gemini-3.5-flash-lite | 8 | 8 | 0 | 0.0% | 0 |
| the-witcher-old-world:overview | app-overview-v7 | gemini-3.1-flash-lite | 10 | 10 | 1 | 10.0% | 0 |
| wingspan:checklist | app-checklist-v9 | gemini-3.5-flash-lite | 10 | 10 | 0 | 0.0% | 0 |
| wingspan:overview | app-overview-v7 | gemini-3.1-flash-lite | 10 | 8 | 1 | 12.5% | 2 |

## Worst sentences (up to 10 per row, lowest support first)

### carcassonne:overview

- 0.553 (section 3): Основними компонентами є 84 тайли земель та 40 міплів.
  - citation: You may place your meeples on these tiles, where they will become highwaymen, knights, monks, and farmers and hopefully allow you to score as many points as possible.
- 0.587 (section 2): Під час свого ходу гравець спочатку виконує викладання тайла (placing a tile), потім може розмістити на ньому міпл (meeple), а наприкінці — підрахунок очок (scoring a feature) за завершений об'єкт.
  - citation: A game of Carcassonne is played in clockwise order. Starting with the first player, the current player does the following actions in the order listed below, after which it is the next player’s turn, and so on and so forth.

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

- 0.548 (section 4): Витрачати можна лише ресурси з контрольованих територій.
  - citation: You control a territory if you have at least one unit there (a character, worker, or mech) OR
if you have a structure there with no enemy characters, workers, or mechs.

### terraforming-mars:overview

- 0.595 (section 3): На своєму ходу у фазі дій гравці можуть розігрувати карти, використовувати стандартні проєкти чи здійснювати інші доступні дії.
  - citation: The central game board has tracks for temperature, oxygen level, terraform rating, and generations. There is a surface map where you add ocean tiles, greenery tiles, and city tiles as the game progresses. There is also a list of standard projects available to all players, as well as milestones and a

### the-witcher-old-world:overview

- 0.491 (section 3): Кожен гравець починає з унікальною колодою карт дій (Action Cards).
  - citation: To Move: Discard a Card from your hand to move your miniature to a Connected Location.

### wingspan:overview

- 0.591 (section 1): Гра закінчується після завершення 4 раундів.
  - citation: The winner is the player with the most points accumulated from birds, bonus cards, end-of-round goals, eggs, cached food, and tucked birds.

