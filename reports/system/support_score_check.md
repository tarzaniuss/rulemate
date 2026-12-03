# Support score check (meaning-based, no LLM)

Script: `scripts/system_support_check.py`. Data: 95 answers with verified citations from runs `2026-10-18_two_stage_ab`, `2026-10-20_demo_final_v10`, `2026-10-19_demo_v10_35`, `2026-10-19_demo_v10_31`, `2026-10-19_demo_after_cap16k`, `2026-10-19_demo_cov_on2`; 284 sentences that carry a marker. Score = max cosine (bge-m3) between the answer sentence and the `quote_translation` (else the verbatim quote, cross-lingual) of the citations attached to it.

## Limits (read first)

- This is an APPROXIMATE meaning check: embedding similarity measures topical closeness, not logical entailment. A sentence with a wrong number, a negation flipped or an invented consequence about the same topic still scores high; a correct but heavily reworded explanation of a long quote can score low.
- The existing answers are v10/v11 (close to the rulebook wording), so the distribution is the baseline for near-copy sentences. Paraphrased v12 answers will score lower, so the threshold is deliberately low (an alarm for sentences that are off-topic w.r.t. their citation), not a proof of faithfulness.
- Attachment of citation to sentence is itself approximate (cite_align); a wrong attachment lowers the score.
- Result is diagnostic: stored in `answer_json.support` only; not in the API response, no UI.

## Percentiles of support

| pct | score |
|---|---|
| 1 | 0.620 |
| 5 | 0.661 |
| 10 | 0.700 |
| 25 | 0.763 |
| 50 | 0.829 |
| 75 | 0.898 |
| 90 | 0.937 |

## Negative baseline (sentence vs a random citation from ANOTHER answer, same games)

| pct | score |
|---|---|
| 50 | 0.485 |
| 90 | 0.598 |
| 95 | 0.655 |
| 99 | 0.739 |

## Share below a threshold

| threshold | sentences flagged | share |
|---|---|---|
| 0.35 | 0 | 0.0% |
| 0.40 | 0 | 0.0% |
| 0.45 | 0 | 0.0% |
| 0.50 | 0 | 0.0% |
| 0.55 | 0 | 0.0% |
| 0.60 | 1 | 0.4% |
| 0.65 | 8 | 2.8% |
| 0.70 | 28 | 9.9% |

Threshold used (`SUPPORT_THRESHOLD`): **0.6**. Rationale: 0.60 is the 90th percentile of the negative baseline (unrelated citation) and just under the 1st percentile of the real sentences, i.e. it flags about 90% of unrelated pairs and <1% of existing near-copy sentences. Paraphrased v12 sentences will sit lower, so expect more flags there; judge by eye.

## 10 lowest sentences

### 1. score 0.598 - `2026-10-20_demo_final_v10:qd_arknova_05:`
- sentence: Кіоск коштує 2 гроші.
- citation (p.8): Build exactly 1 building of your choice with
a maximum size of on your zoo map. Pay
2 money per space. Available: Kiosk, pavilion,
standard enclosure, and Petting Zoo.
- translation: Збудуйте рівно 1 будівлю на ваш вибір з максимальним розміром на вашій мапі зоопарку. Платіть 2 гроші за клітинку. Доступно: кіоск, павільйон, стандартний вольєр та контактний зоопарк.

### 2. score 0.607 - `2026-10-20_demo_final_v10:qd_wingspan_02:`
- sentence: Киньте кубики їжі в кормушку (birdfeeder dice tower) [wingspan 2].
- citation (p.2): 1 .  Bird cards. Shuffle the bird cards into a deck. Place it next to
the bird tray, then populate the tray with 3 face-up bird cards.
2. Supply. Place all food and egg tokens in the supply. These are
tokens accessible to all players.
3. Birdfeeder. Toss the food dice into the birdfeeder dice tower.
4. Goal board. Choose which type of goals you will play with,
and place the goal board on the table
- translation: -

### 3. score 0.612 - `2026-10-20_demo_final_v10:qd_carcassonne_03:`
- sentence: Правила базової гри вказують, що абати (abbots) не використовуються в першій партії, а при підготовці їх потрібно повернути в коробку.
- citation (p.2): Start by distributing 7 meeples of the color of their choice to each player (don’t forget to give yourself some as well). These meeples constitute each player’s personal supply.
Then, each of you takes the remaining meeple in their color and sets it on space 0 of the scoreboard. Return to the box any unused meeples and, for your first game, the abbots.
- translation: Почніть з роздачі 7 міплів обраного кольору кожному гравцю (не забудьте дати й собі). Ці міплі становлять особистий запас кожного гравця. Потім кожен із вас бере міпл, що залишився його кольору, і ставить його на поле 0 планшета для підрахунку очок. Поверніть у коробку будь-які невикористані міплі та, для вашої першої партії, абатів.

### 4. score 0.622 - `2026-10-18_two_stage_ab:qd_pandemic_02:on`
- sentence: Відкласти картки епідемій (Epidemic cards) окремо до кроку 5 нижче.
- citation (p.2): Give each player cards and a pawn ... Remove from the game the remaining Role cards and pawns. Take the Epidemic cards out the Player Deck and set them aside until Step 5. Shuffle the other Player cards (City and Event cards). Deal cards to the players to form their initial hands. Give cards according to the number of players: 3-player game 3
- translation: -

### 5. score 0.637 - `2026-10-18_two_stage_ab:qd_dominion_01:off`
- sentence: Dominion — це гра, у якій кожен гравець будує свою колоду (Dominion) з карток, купуючи та добуваючи їх під час гри, а перемога визначається за кількістю переможних очок у колоді в кінці.
- citation (p.1): The player with the most victory points in his Deck at game end wins.
- translation: Гравець з найбільшою кількістю переможних очок у своїй колоді в кінці гри виграє.

### 6. score 0.638 - `2026-10-18_two_stage_ab:qd_dominion_02:off`
- sentence: Фаза дії (action phase) – граєте одну (або більше, якщо отримали додаткові) дію‑картку.
- citation (p.9): As you have no action cards to start the game, you skip the action phase and go directly to the buy phase
- translation: Оскільки у вас на початку гри немає карт дії, ви пропускаєте фазу дії і переходите безпосередньо до фази купівлі

### 7. score 0.641 - `2026-10-18_two_stage_ab:qd_catan_05:off`
- sentence: Ти скидаєш 6 карт, а сусід нічого не скидає.
- citation (p.5): If you roll a “7,” no one receives any resources. Instead, every player who has more than 7 resource cards must select half (rounded down) of his resource cards and return them to the bank.
- translation: Якщо ви кидаєте «7», ніхто не отримує ресурси. Замість цього кожен гравець, у якого більше 7 карт ресурсів, має вибрати половину (округлену вниз) своїх карт і повернути їх у банк.

### 8. score 0.649 - `2026-10-20_demo_final_v10:qd_dominion_04:`
- sentence: **Милиця.** Опонент не скидає жодної карти.
- citation (p.14): Militia – The attacked players discard cards until they have only 3 cards in hand. Players who had 3 or fewer cards in hand when Militia was played do not discard any cards.
- translation: Милиця — Атаковані гравці скидають карти, доки в них не залишиться лише 3 карти в руці. Гравці, які мали 3 або менше карт у руці, коли було зіграно Милицю, не скидають жодних карт.

### 9. score 0.650 - `2026-10-20_demo_final_v10:qd_carcassonne_02:`
- sentence: Поверніть у коробку всі невикористані міплі та абатів (abbots).
- citation (p.2): Then, each of you takes the remaining meeple in their color and sets it
on space 0 of the scoreboard. Return to the box any unused meeples
and, for your first game, the abbots.
- translation: Потім кожен із вас бере міпл, що залишився у його кольорі, і ставлять його на клітинку 0 планшета для підрахунку очок. Поверніть до коробки будь-які невикористані міплі та, для першої гри, абатів.

### 10. score 0.652 - `2026-10-20_demo_final_v10:qd_wingspan_02:`
- sentence: Випадково виберіть першого гравця та дайте йому жетон першого гравця (first-player token) [wingspan 2].
- citation (p.2): A. Each player receives:
• 1 player mat
• 8 action cubes of one color
• 2 random bonus cards
• 5 random bird cards
• 5 food tokens (1 of each type: , , , , )
You may keep your hand of cards private or public throughout
the game.
B.  Keep up to 5 bird cards and discard the others. For each
bird card you keep, you must discard 1 food token. You will
probably want to keep food tokens shown in the upp
- translation: A. Кожен гравець отримує: • 1 планшет гравця • 8 жетонів дій одного кольору • 2 випадкові бонусні карти • 5 випадкових карт птахів • 5 жетонів їжі (по 1 кожного типу: , , , , ) Ви можете тримати свою руку карт відкритою або закритою протягом усієї гри. B. Залиште до 5 карт птахів і скиньте решту. За кожну карту птаха, яку ви залишаєте, ви повинні скинути 1 жетон їжі. Ви, ймовірно, захочете залишит
