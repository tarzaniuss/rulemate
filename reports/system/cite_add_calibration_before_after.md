# cite_add_calibration (before_after)

## Before / after on stored answers (add_missing only, with stub translation)

| measure | count |
|---|---|
| answers | 83 |
| old_added | 32 |
| old_fragment | 24 |
| old_rejected_by_new | 23 |
| new_added | 2 |
| new_attached | 12 |
| old_attached | 14 |
| old_framing_marked | 3 |
| model_cits | 257 |
| lost_model | 0 |

Sample of OLD additions: (answer, sentence, added quote, support, new rule also adds for this sentence, quote is a complete sentence)

- ('hr_wingspan_01', 'Спочатку виконайте такі дії: 1.', 'Follow these steps in order:', 0.7217, False, False)
- ('hr_wingspan_09', 'За даними сайту BoardGameGeek, партія зазвичай триває близько 70 хвилин.', 'Wingspan is played over 4 rounds. During each round, players take turns—proceedi', 0.6111, False, False)
- ('hr_munchkin_02', 'Твій хід складається з кількох послідовних етапів, починаючи з підготовки і закінчуючи пер', 'стільки карт ти і тягнеш.', 0.7286, False, False)
- ('hr_wingspan_05', 'Якщо ж у вас порівну і очок, і жетонів їжі, ви поділите перемогу між собою.', 'most food tokens wins. If still tied, victory is shared.', 0.7712, False, False)
- ('hr_munchkin_07', '«Роздача слонів» — це фаза наприкінці ходу, яка регулює кількість карт у руці гравця.', 'Роздача слонів Якщо наприкінці ходу в тебе у', 0.7279, False, False)
- ('hr_wingspan_08', '**Планшет гравця (player mat)** — особисте ігрове поле гравця, розділене на середовища існ', 'side of your player mat: Play a bird from your hand', 0.6604, False, False)
- ('hr_wingspan_04', 'Гра Wingspan розрахована на 1–5 гравців, а середня тривалість партії становить 70 хвилин, ', 'Wingspan is played over 4 rounds. During each round, players take turns—proceedi', 0.7709, True, False)
- ('qd_catan_05', 'Оскільки у вас 13 карт, ви маєте округлити в менший бік і скинути 6 карт.', 'If you hold an odd number of cards, round down (e.g., if you have 9 resource car', 0.7021, False, True)
- ('qd_catan_05', 'Ваш сусід, маючи рівно 7 карт, не скидає нічого, оскільки правило стосується лише тих, у к', 'If you roll a “7,” no one receives any resources. Instead, every player who has ', 0.7036, False, False)
- ('qd_dominion_01', 'Гра Dominion (Dominion) — це настільна гра про побудову колоди карт (колода карт — це ваш ', 'This is a game of building a deck of cards. The deck is your Dominion.', 0.8117, True, True)
- ('qd_dominion_02', 'Зіграні дії дозволяють робити додаткові дії або отримувати інші бонуси.', 'player additional actions, a player may be able and choose', 0.7885, False, False)
- ('qd_dominion_02', "Скарби та монети можна об'єднувати для купівлі кількох карток, якщо ви маєте додаткові куп", 'During your Buy phase, you may buy an additional card from the supply, and add o', 0.7859, False, False)
- ('qd_dominion_02', 'Щойно ви наберете нову руку, ваш хід завершується і право ходу переходить до наступного гр', 'then draws the rest of his new hand. Once the player has drawn a new hand of 5 c', 0.7108, False, False)
- ('qd_dominion_03', 'You do not get to use the ability of the card when you gain it.', 'The player does not get to use the card when he gains it.', 0.8879, True, True)

NEW rule: every addition / attachment on the stored answers (kind, answer, sentence, quote, support, margin)

- ('ADDED', 'hr_wingspan_04', 'Гра Wingspan розрахована на 1–5 гравців, а середня тривалість партії становить 70 хвилин, ', 'Wingspan is played over 4 rounds. During each round, players take turns—proceeding clockwise—until e', 0.7586, 0.1073)
- ('ATTACHED', 'qd_dominion_01', 'Гра Dominion (Dominion) — це настільна гра про побудову колоди карт (колода карт — це ваш ', 'This is a game of building a deck of cards. The deck is your Dominion. It contains your resources, v', 0.8117, 0.0824)
- ('ATTACHED', 'qd_dominion_03', 'You do not get to use the ability of the card when you gain it.', '"Gain" – when a player gains a card, he takes the gained card (usually from the Supply) and puts it ', 0.8879, 0.0996)
- ('ATTACHED', 'qd_dominion_06', 'Ці карти можна грати разом із картами з базової гри або окремо.', 'Intrigue adds 25 new Kingdom cards to Dominion. There are victory cards that do some new things for ', 0.9201, 0.2269)
- ('ATTACHED', 'qd_dominion_06', 'Поєднуючи карти грошей та перемоги з тими, що є в базовій грі, гравці матимуть достатньо к', 'Intrigue adds 25 new Kingdom cards to Dominion. There are victory cards that do some new things for ', 0.9161, 0.1692)
- ('ATTACHED', 'qd_pandemic_02', 'В Атланті встановіть одну наукову станцію.', 'Place the board within easy reach of all players. Put the 6 research stations and disease cubes near', 0.7967, 0.1454)
- ('ATTACHED', 'qd_pandemic_03', 'Під час ланцюгової реакції маркер спалахів знову просувається на один крок, а кубики розсі', 'When a disease outbreak occurs, move the outbreaks marker forward 1 space on the Outbreaks Track. Th', 0.715, 0.1146)
- ('ADDED', 'qd_arknova_01', 'Мета гри в Ark Nova полягає в тому, щоб побудувати найуспішніший зоопарк, досягнувши найкр', '**20**| INTRODUCTION & GOAL OF THE GAME In Ark Nova you plan and build a modern, scientifically mana', 0.8115, 0.1583)
- ('ATTACHED', 'qd_catan_02', 'У другому раунді першим ходить гравець, який робив свій хід останнім у першому раунді: він', 'Once all players have built their first settlement, the player who went last in the first round begi', 0.8472, 0.138)
- ('ATTACHED', 'qd_catan_02', 'Після нього інші гравці продовжують розкладання у зворотному напрямку проти годинникової с', 'Once all players have built their first settlement, the player who went last in the first round begi', 0.8204, 0.1229)
- ('ATTACHED', 'qd_pandemic_02', 'Поставте 1 наукову станцію в Атланті.', 'Place the board within easy reach of all players. Put the 6 research stations and disease cubes near', 0.8236, 0.1765)
- ('ATTACHED', 'qd_pandemic_05', 'Розмістіть ігрове поле в межах досяжності всіх гравців.', 'Place the board within easy reach of all players. Put the 6 research stations and disease cubes near', 0.857, 0.211)
- ('ATTACHED', 'qd_wingspan_02', 'Також із двох бонусних карт необхідно обрати та залишити лише одну, а другу скинути.', 'C.  Choose 1 bonus card to keep, and discard the other. You may look at your bonus cards while selec', 0.8136, 0.156)
- ('ATTACHED', 'qd_arknova_01', 'Гравець, який спровокував завершення гри, дограє свій хід, після чого всі інші гравці робл', 'If a player’s Conservation counter and Appeal counter are ever in the same scoring area , or if they', 0.8304, 0.1607)