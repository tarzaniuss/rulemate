# Routing check (no LLM)

Set: `annotations/questions/routing_check.jsonl`, 108 questions written by hand (general 24, setup 24, turn 24, terms 10, specific 26); uk/en/pl, chatty, typos, no question mark, hard negatives (specific questions that mention start / turn / rules). Prototypes of `qa/routing.py` were written separately and NOT tuned on this set (exact overlap with prototypes: 0). Thresholds (MIN_SIM 0.45, MARGIN 0.03, STRONG_MARGIN 0.06) were fixed before the first run. Honest note: after the first run (accuracy 0.896) the number / counting / condition guard was widened from 'embedding says specific' to 'specific, setup or turn' and the bare word 'when' was removed from it (rules, not prototypes; the set is therefore not a clean hold-out for those two rules).

## Accuracy and recall

| | old rules | new routing |
|---|---|---|
| accuracy | 0.32 | 0.96 |
| recall general | 0.17 | 1.00 |
| recall setup | 0.25 | 0.92 |
| recall turn | 0.12 | 0.92 |
| recall terms | 0.00 | 1.00 |
| recall specific | 0.85 | 1.00 |
| precision general | 0.36 | 1.00 |
| precision setup | 0.55 | 0.92 |
| precision turn | 0.75 | 0.96 |
| precision terms | 0.00 | 1.00 |
| precision specific | 0.27 | 0.96 |
| recall setup-or-turn (either) | 0.23 | 0.98 |

## Confusion, old rules

| true \ predicted | general | setup | turn | terms | specific |
|---|---|---|---|---|---|
| **general** | 4 | 1 | 0 | 0 | 19 |
| **setup** | 3 | 6 | 1 | 0 | 14 |
| **turn** | 2 | 1 | 3 | 0 | 18 |
| **terms** | 1 | 0 | 0 | 0 | 9 |
| **specific** | 1 | 3 | 0 | 0 | 22 |

## Confusion, new routing

| true \ predicted | general | setup | turn | terms | specific |
|---|---|---|---|---|---|
| **general** | 24 | 0 | 0 | 0 | 0 |
| **setup** | 0 | 22 | 1 | 0 | 1 |
| **turn** | 0 | 2 | 22 | 0 | 0 |
| **terms** | 0 | 0 | 0 | 10 | 0 |
| **specific** | 0 | 0 | 0 | 0 | 26 |

## Errors of the new routing

| id | true | new | old | source | text |
|---|---|---|---|---|---|
| s07 | setup | specific | specific | default | з чого починається партія і як роздаються початкові карти |
| s10 | setup | turn | general | embedding | Опиши початковий етап, коли ми ще не почали ходити |
| t07 | turn | setup | setup | rules | Поясни як ходити в цій грі, крок за кроком |
| t17 | turn | setup | specific | embedding | so what happens on a player's turn from start to finish |

## Errors of the old rules

| id | true | old | text |
|---|---|---|---|
| g01 | general | specific | Ні разу не грав в цю гру. поясни зрозумілою мовою основні правила |
| g02 | general | specific | привіт, ми з друзями вирішили зіграти, але ніхто не знає правил. розкажи, як це все працює |
| g03 | general | specific | Можеш пояснити гру з нуля, для людини яка вперше бачить коробку? |
| g04 | general | specific | розкажи в двох словах суть гри та як вона закінчується |
| g06 | general | specific | що треба робити в цій грі щоб перемогти і як проходить партія |
| g07 | general | specific | дай загальне уявлення про правила |
| g08 | general | specific | я новачок, поясни мені основи цієї гри будь ласка |
| g09 | general | specific | стисло перекажи правила щоб я міг пояснити друзям |
| g10 | general | specific | Про що ця гра і в чому її сенс |
| g11 | general | specific | Допоможи розібратися в правилах, ми зовсім ніколи не грали в подібне |
| g13 | general | specific | Як взагалі грають в цю настолку |
| g14 | general | specific | розкажи про правила цієї гри простими словами, я зовсім не розуміюся на настільних іграх |
| g15 | general | setup | I've never played this before, could you walk me through the rules in plain language? |
| g16 | general | specific | Explain how this game works, I'm brand new to it |
| g17 | general | specific | give me the basics of the game |
| g18 | general | specific | What's the gist of this game and what are we trying to achieve? |
| g19 | general | specific | can you teach me this game |
| g20 | general | specific | Quick rules summary for first-time players please |
| g21 | general | specific | Nigdy nie grałem w tę grę, wytłumacz mi proszę podstawowe zasady |
| g23 | general | specific | Jak się w to gra, jestem początkującym |
| s01 | setup | specific | Ми щойно відкрили коробку. З чого почати розкладати гру? |
| s02 | setup | specific | Як правильно підготувати стіл до партії на трьох гравців |
| s03 | setup | general | розкажи про підготовку до гри |
| s04 | setup | specific | Що кожен гравець бере собі перед першим ходом? |
| s05 | setup | specific | яка стартова позиція та що де лежить на початку |
| s06 | setup | general | Пояснюй по порядку, як ми розкладаємо компоненти перед грою |
| s07 | setup | specific | з чого починається партія і як роздаються початкові карти |
| s09 | setup | specific | що треба викласти на стіл до початку гри |
| s10 | setup | general | Опиши початковий етап, коли ми ще не почали ходити |
| s11 | setup | turn | які кроки перед тим як зробити перший хід в партії |
| s12 | setup | specific | хто і які ресурси отримує в самому початку |
| s13 | setup | specific | We just opened the box, how do we lay everything out? |
| s16 | setup | specific | what does each person start the game with |
| s18 | setup | specific | before the first turn what do we put on the table |
| s20 | setup | specific | co trzeba zrobić na samym początku partii |
| s22 | setup | specific | як підготувти гру до партії |
| s23 | setup | specific | які карти і жетони кожен гравець отримує на старті, і як їх розкласти |
| s24 | setup | specific | Налаштування гри на двох? |
| t01 | turn | specific | Коли приходить моя черга, що саме мені треба робити? |
| t02 | turn | general | розкажи, з яких частин складається один хід |
| t03 | turn | specific | Які дії доступні гравцеві під час його ходу, і чи є обмеження на їх порядок? |
| t04 | turn | specific | Як виглядає раунд від першого до останнього гравця |
| t05 | turn | general | опиши послідовність фаз в одному ході |
| t06 | turn | specific | що я можу зробити у свій хід |
| t07 | turn | setup | Поясни як ходити в цій грі, крок за кроком |
| t08 | turn | specific | що відбувається по черзі коли ходить кожен учасник |
| t09 | turn | specific | які є варіанти дій на ході |
| t12 | turn | specific | перелічи що можна робити в хід |
| t13 | turn | specific | Can you describe what a player does during one turn? |
| t14 | turn | specific | what are the stages of my turn in order |
| t15 | turn | specific | Which actions am I allowed to choose from when it's my go? |
| t16 | turn | specific | explain the round structure |
| t17 | turn | specific | so what happens on a player's turn from start to finish |
| t19 | turn | specific | Co mogę zrobić, kiedy przychodzi moja kolej? |
| t20 | turn | specific | opisz przebieg jednej tury po kolei |
| t21 | turn | specific | jakie akcje ma do wyboru gracz w swojej turze |
| t22 | turn | specific | що робить гравець на своєму ході |
| t23 | turn | specific | як ходять гравці, що відбувається коли я закінчив свій хід і наступний починає |
| t24 | turn | specific | хід гравця: фази? |
| c04 | specific | setup | Правила кажуть про початок гри, але чи можна обміняти карту після роздачі? |
| c12 | specific | general | Якщо у двох гравців однаково очок, хто перемагає? |
| c14 | specific | setup | Підготовка гри на двох: чи потрібно прибирати частину карт з колоди і скільки саме? |
| c21 | specific | setup | Can the starting player look at the top card of the deck during setup? |
| w01 | terms | specific | поясни мені ігрові терміни |
| w02 | terms | specific | що означають терміни |
| w03 | terms | specific | поясни терміни цієї гри для новачка |
| w04 | terms | specific | потрібен глосарій по грі |
| w05 | terms | specific | glossary |
| w06 | terms | specific | explain the terminology |
| w07 | terms | general | explain the game terms |
| w08 | terms | specific | what are the key terms I should learn before playing? |
| w09 | terms | specific | wytłumacz mi terminy z gry |
| w10 | terms | specific | Розкажи, що означають усі ці слова з правил, я нічого не розумію |
