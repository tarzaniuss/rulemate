# Terms on demand (experiment outside the product)

Run: `runs/2026-10-11_term_on_demand/`. Criteria: `experiments/term_on_demand.yaml`. Model: gemini-3.5-flash-lite (no fallback). Quality is NOT assessed here.

## Numbers (computed by the script)

- games: ['Catan', 'Dominion', 'Scythe']
- questions: 30
- refusals: 6
- flagged terms (with repeats): 58
- unique terms explained: 36
- terms in fragments: 58/58
- translation visible in answer: 39/58
- explanations by status: {'confirmed': 36, 'not_confirmed': 0, 'not_defined': 0, 'error': 0}
- confirmed share: 100.0%
- explain total s p50/p95 (retrieval+LLM, no cache): 1.44/22.66
- explain LLM-only s p50/p95: 0.95/4.38
- explain models: ['gemini-3.5-flash-lite']
- answer latency s p50/p95: 1.28/4.11
- tokens main run (answers+explanations): 154050
- tokens answers only: 70278
- tokens explanations only: 83772
- consistency WITH memory: repeated concepts 16, modal-variant share 0.947, concepts with >1 variant 2 (after crude stemming 2)
- tokens per game: {'Catan': 51152, 'Dominion': 37138, 'Scythe': 65760}
- share of repeated concepts with ONE variant (memory): 87.5%
- DEVIATIONS: бюджет токенів у yaml (120 тис.) перевищено: 154 050 токенів на 3 гри - мою помилку оцінки зафіксовано; критерій д не вважається провалом ідеї, лише експерименту; 3 решта ігор не дораховано.

## Verifier sample: 30 pairs (10 per game, seed 20261013)

| game | term | translation_uk | explanation | quote | page | status | correct+useful? | real game term? |
|---|---|---|---|---|---|---|---|---|
| Catan | knight card | карта лицаря | Карта лицаря (knight card) — це карта розвитку, зігравши яку ви маєте одразу перемістити розбійник (robber) і поцупити ресурс у сусіда. | If you play a knight card, you must immediately move the robber. | 5 | confirmed | | |
| Catan | settlement | поселення | Поселення (settlement) — це будівля, яка приносить переможні очки та ресурси з сусідніх гексів. Її можна звести на перетині дорогами за певними правилами. | A settlement is worth 1 victory point. | 11 | confirmed | | |
| Catan | victory point card | карта переможного очка | Картка переможних очок (victory point card) — це особлива карта розвитку, яка приносить одне очко та тримається в таємниці до кінця партії. | Each victory point card is worth 1 victory point. | 14 | confirmed | | |
| Catan | bank | банк | Це сховище, з яким ви можете здійснювати морську торгівлю (maritime trade) під час свого ходу. Проте інколи там може не вистачати ресурсів для всіх гравців. | It is possible that during the game there will not be enough resources in the bank to supply all of the yields. | 10 | confirmed | | |
| Catan | Longest Road | Найдовша дорога | Найдовша дорога (Longest Road) — це спеціальна карта, яку отримує гравець за першу безперервну дорогу принаймні з 5 відрізків. Вона дає 2 переможні очки. | If you are the first player to build a continuous road of at least 5 individual road pieces, you take this special card and place it face up in front of you. | 9 | confirmed | | |
| Catan | harbor | гавань | Гавані (harbors) допомагають вигідніше обмінюватися ресурсами. Щоб контролювати гавань, вам потрібно збудувати поселення на прибережній перетині біля неї. | Harbors allow you to trade resources more favorably. | 8 | confirmed | | |
| Catan | victory points | переможні очки | Переможні очки (victory points) показують ваш успіх у грі, і гравець, який першим назбирає 10 таких очок у свій хід, одразу перемагає. | The first player to reach (be at) 10 victory points (VPs) on his/her turn wins the game. | 14 | confirmed | | |
| Catan | development card | карта розвитку | Картка розвитку (development card) — це спеціальна картка, яку ви купуєте та тримаєте приховано до моменту її використання. | When you buy a development card, take the top card of the draw pile into your hand. | 7 | confirmed | | |
| Catan | robber | розбійник | Розбійник (robber) блокує видобуток ресурсів на гексах, куди його переміщують. Гравці з поселеннями чи містами біля цього гекса не отримують ресурси. | If the robber is moved to any other terrain hex, he prevents that hex from producing resources. | 11 | confirmed | | |
| Catan | maritime trade | морська торгівля | Морська торгівля (maritime trade) дозволяє вам обмінювати ресурси з банком (bank) у свій хід, віддаючи однакові карти ресурсів в обмін на будь-яку іншу карту на ваш вибір. | On your turn, you can trade resources using maritime trade during the trade phase even without involving another player. | 9 | confirmed | | |
| Dominion | action | дія | Під час фази дії (Action phase) гравець може викласти карту дії (Action card) зі своєї руки та виконати написані на ній інструкції. | In the Action phase, the player may play one Action card. | 6 | confirmed | | |
| Dominion | moat | рів | Рів (Moat) — це карта атаки (Attack), яку можна показати з руки, щоб захиститися від чужих атак, а також зіграти у свій хід як дію (Action), щоб взяти дві карти. | Moat can also be played on your turn as an Action to draw 2 cards. | 14 | confirmed | | |
| Dominion | Throne Room | тронний зал | Карта Throne Room дозволяє вам зіграти іншу карту дії з руки два рази підряд. | Throne Room – You pick another Action card in your hand, play it, and play it again. | 15 | confirmed | | |
| Dominion | victory points | очко | Очки перемоги (victory points) показують кількість балів гравця, і гравець із найбільшою їх кількістю перемагає в грі. | Most victory points wins. | 8 | confirmed | | |
| Dominion | Feast | бенкет | Бенкет (Feast) дозволяє отримати карту з запасу та покласти її до скиду. | The gained card goes into your Discard pile. | 13 | confirmed | | |
| Dominion | attack | атака | Атаka (attack) — це властивість карти, яка вказує відповідне слово на нижній лінії та впливає на інших гравців, проте її ефект можна заблокувати за допомогою рову (moat). | An Attack card is one that says "Attack" on the bottom line | 14 | confirmed | | |
| Dominion | Discard pile | стопка скидання | Стопка скидання (Discard pile) — це місце, куди гравець кладе свої карти після скидання або завершення ходу. Верхня карта цієї стопки завжди відкрита для перегляду. | The top card of a player’s Discard pile is always visible. | 7 | confirmed | | |
| Dominion | Smithy | Smithy | Карта Smithy (Smithy) дозволяє вам взяти три нові карти з колоди. | Smithy – Draw three cards. | 15 | confirmed | | |
| Scythe | combat card | карта бою | Бойова карта (combat card) — це ресурс, який можна отримати під час гри та використати в бою для тимчасового посилення своєї сили. | Combat cards are used to augment the power you spend in combat | 12 | confirmed | | |
| Scythe | worker | робітник | Робітник (worker) виробляється на селах та залишається на ігровому полі назавжди, не повертаючись на планшет гравця. | Once produced, workers may never return to your Player Mat. | 31 | confirmed | | |
| Scythe | territory | територія | Територія (territory) — це шестикутник на ігровому полі, який має певну категорію місцевості. | A territory is a hex on the board labeled with one of the following terrain types | 4 | confirmed | | |
| Scythe | encounter | зустріч | Зустріч (encounter) — це подія, яка відбувається, коли ваш персонаж (character) переходить на територію з жетоном зустрічі. Вибираючи один із варіантів на карті зустрічі, ви отримуєте певні бонуди чи сплачуєте витрати. | As your character treks across Eastern Europa, they will encounter a number of local people and situations. | 24 | confirmed | | |
| Scythe | technology cube | кубик технології | Кубики технологій (technology cube) лежать на вашому планшеті (Player Mat) і використовуються для виконання дії покращення (upgrade). Коли ви її робите, то берете один такий кубик з зеленого поля та переміщуєте його на червоне. | To upgrade, pay the cost, pick up a technology cube from any green box on your Player Mat, and place it on any empty red box with bracketed borders. | 14 | confirmed | | |
| Scythe | deploy | розгортати | Дія розгортати (deploy) дозволяє розміщувати мех (mech) на контрольованій території з робітником (worker) за допомогою металу, щоб розширити свої володіння. | To deploy a mech, pay the cost, choose any mech on your Faction Mat, and place that mech on a territory you control with at least one worker on it. | 15 | confirmed | | |
| Scythe | mech | мех | Мех (mech) — це бойова одиниця у грі, яка може пересуватися територіями та перевозити ресурси й ваших робітників. | Mechs can engage in combat and , when moving, can transport any number of workers. | 5 | confirmed | | |
| Scythe | oil | нафта | Нафта (oil) — це один із ресурсів у грі, який використовується для виконання покращення (upgrade) вашої інфраструктури. | The resource used to upgrade is oil. | 14 | confirmed | | |
| Scythe | character | персонаж | Персонаж (character) представляє вас на ігровому полі та виконує місію на територіях навколо Фабрики. | You are represented on the board by your character. | 5 | confirmed | | |
| Scythe | move | пересування | Дія пересування (move) дозволяє вам перемістити до двох різних контрольованих юнітів на сусідню територію. | MOVE: Move up to 2 different units you control (character, worker, or mech) from one territory (or home base) to one adjacent territory. | 11 | confirmed | | |

## Concept -> different Ukrainian variants (with memory; same original, different translation_uk)

| game | original | variants (occurrences) | one variant per verifier? |
|---|---|---|---|
| Catan | resourcecard | {'карта ресурсу': 3, 'ресурсна карта': 1} | |
| Dominion | smithy | {'smithy': 1, 'сміті': 1} | |

## All flagged terms (for criterion b: is it a real game term?)

| game | original | translation_uk | in fragments | real game term? |
|---|---|---|---|---|
| Catan | harbor | гавань | True | |
| Catan | resource card | карта ресурсу | True | |
| Catan | maritime trade | морська торгівля | True | |
| Catan | victory point card | карта переможного очка | True | |
| Catan | development card | карта розвитку | True | |
| Catan | bank | банк | True | |
| Catan | resource card | ресурсна карта | True | |
| Catan | robber | розбійник | True | |
| Catan | settlement | поселення | True | |
| Catan | city | місто | True | |
| Catan | knight card | карта лицаря | True | |
| Catan | Longest Road | Найдовша дорога | True | |
| Catan | victory points | переможні очки | True | |
| Dominion | victory points | очко | True | |
| Dominion | Smithy | Smithy | True | |
| Dominion | Discard pile | стопка скидання | True | |
| Dominion | action | дія | True | |
| Dominion | smithy | Сміті | True | |
| Dominion | Throne Room | тронний зал | True | |
| Dominion | Feast | бенкет | True | |
| Dominion | moat | рів | True | |
| Dominion | attack | атака | True | |
| Scythe | mech | мех | True | |
| Scythe | move | пересування | True | |
| Scythe | deploy | розгортати | True | |
| Scythe | worker | робітник | True | |
| Scythe | combat card | карта бою | True | |
| Scythe | popularity | популярність | True | |
| Scythe | star | зірка | True | |
| Scythe | territory | територія | True | |
| Scythe | factory | фабрика | True | |
| Scythe | upgrade | покращення | True | |
| Scythe | oil | нафта | True | |
| Scythe | technology cube | кубик технології | True | |
| Scythe | player mat | планшет гравця | True | |
| Scythe | encounter | зустріч | True | |
| Scythe | character | персонаж | True | |
| Scythe | encounter token | жетон зустрічі | True | |

## Answers and explanations (full)

### Catan

**Q1.** Жодне з моїх поселень не стоїть на гавані. Чи можу я все одно обмінювати карти з банком?

Ви можете обмінювати карти з банком (maritime trade) навіть без поселення на гавані (harbor), скориставшись базовим курсом 4 до 1. Для цього просто покладіть 4 однакові карти ресурсів (resource card) назад до стопки й віріть натомість будь-яку 1 карту ресурсу на свій вибір.

Terms: harbor -> гавань; resource card -> карта ресурсу; maritime trade -> морська торгівля

**Q2.** Я купив карту розвитку, і вона виявилася картою переможного очка. Чи можу я відкрити її одразу, чи треба чекати хід, як з іншими новими картами?

Ви можете одразу відкрити карту переможного очка (victory point card), якщо це дозволить вам досягти 10 переможних очок для перемоги в грі, оскільки на карті зазначено, що її можна відкрити у свій хід, якщо вона дає необхідну для перемоги кількість очок, як описано в правилах гри Catan (catan, стор. 5, 7, 14).

Terms: victory point card -> карта переможного очка; development card -> карта розвитку

**Q3.** У банку залишилася лише 1 руда, а за цим кидком мені належить 2, бо в мене там місто, і більше ніхто руди цього разу не видобуває. Чи отримаю я щось?

Згідно з правилами базової гри (catan), якщо через нестачу ресурсів у банку неможливо забезпечити видобуток лише для одного гравця, ви отримаєте стільки ресурсів, скільки залишилося (тобто 1 руду), а решта згорає.

Terms: bank -> банк; resource card -> ресурсна карта

**Q4.** Зараз хід суперника. Чи можемо ми з ним обмінятися картами, чи я можу втиснути обмін з банком?

Згідно з правилами базової гри (catan), під час ходу іншого гравця ви можете обмінюватися ресурсами з ним, але лише за умови, що він сам погодиться на обмін з вами. Водночас здійснювати морську торгівлю (maritime trade) або будь-який інший обмін із банком (bank) у чужий хід заборонено.

Terms: maritime trade -> морська торгівля; bank -> банк

**Q5.** У Seafarers я викинув 7. Чи можу я перемістити пірата замість розбійника і в кого можна красти?

У наданих правилах з базової гри Catan нічого не сказано про пірата з доповнення Seafarers. Правила описують лише переміщення розбійника (robber) та крадіжку карти ресурсу (resource card) у гравця, чиє поселення (settlement) або місто (city) межує з новим гексом.

Terms: robber -> розбійник; resource card -> карта ресурсу; settlement -> поселення; city -> місто

**Q6.** Нас шестеро. Як підготувати Catan до гри вшістьох?

У наданих правилах не згадується можливість чи порядок підготовки гри для шести гравців.

Terms: 

**Q7.** Коли я граю карту Лицаря, чи робить вона те саме, що й кидок 7, тобто всі скидають половину карт?

Ні, карта лицаря (knight card) не змушує всіх гравців скидати карти ресурсів (resource card). Коли ви її розігруєте, ви зобов'язані лише перемістити розбійник (robber) на новий гекс місцевості (terrain hex) та вкрасти випадкову карту ресурсу в сусіда, тоді як кидок «7» спершу змушує кожного гравця з понад 7 картами скинути половину в банк (bank).

Terms: knight card -> карта лицаря; robber -> розбійник; bank -> банк; resource card -> карта ресурсу

**Q8.** Чи можна зіграти карту Лицаря до того, як я кину кубики на початку ходу?

У грі Catan ви можете зіграти карту розвитку (development card) у будь-який момент свого ходу, зокрема й до того, як кинете кубики.

Terms: development card -> карта розвитку; knight card -> карта Лицаря

**Q9.** Якщо суперник побудує поселення на вільному місці посеред моєї найдовшої дороги, чи втрачаю я карту «Найдовша дорога»?

Згідно з правилами гри Catan, якщо суперник будує поселення (settlement) на вільному перетині вашої дороги, це розриває її на дві частини. Якщо після цього у вас усе ще найдовша дорога або ви маєте нічию за довжиною дороги, ви залишаєте карту «Найдовша дорога» (Longest Road) у себе; проте якщо інший гравець побудував довший шлях і тепер володіє найдовшою дорогою, він негайно забирає цю карту та бонусні очки.

Terms: settlement -> поселення; Longest Road -> Найдовша дорога

**Q10.** Який у Catan тай-брейк, якщо двоє гравців одночасно досягають 10 переможних очок?

Згідно з правилами базової гри Catan, гравець стає переможцем, якщо на своєму ходу набирає 10 або більше переможних очок (victory points) (catan, с. 5). Якщо ви набрали 10 очок не під час власного ходу, доведеться зачекати до свого наступного ходу, щоб оголосити про перемогу (catan, с. 7). Правила не містять інформації про тай-брейк або ситуацію, коли кілька гравців одночасно досягають 10 очок.

Terms: victory points -> переможні очки

| term | status | explanation | page | quote | total s |
|---|---|---|---|---|---|
| harbor | confirmed | Гавані (harbors) допомагають вигідніше обмінюватися ресурсами. Щоб контролювати гавань, вам потрібно збудувати поселення на прибережній перетині біля неї. | 8 | Harbors allow you to trade resources more favorably. | 1.35 |
| resource card | confirmed | Картки ресурсів (resource cards) — це спеціальні картки, які приносять гравцям прибуток під час виробництва ресурсів. | 10 | These resources are represented by “resource cards.” | 1.02 |
| maritime trade | confirmed | Морська торгівля (maritime trade) дозволяє вам обмінювати ресурси з банком (bank) у свій хід, віддаючи однакові карти ресурсів в обмін на будь-яку іншу карту на ваш вибір. | 9 | On your turn, you can trade resources using maritime trade during the trade phase even without involving another player. | 1.29 |
| victory point card | confirmed | Картка переможних очок (victory point card) — це особлива карта розвитку, яка приносить одне очко та тримається в таємниці до кінця партії. | 14 | Each victory point card is worth 1 victory point. | 1.21 |
| development card | confirmed | Картка розвитку (development card) — це спеціальна картка, яку ви купуєте та тримаєте приховано до моменту її використання. | 7 | When you buy a development card, take the top card of the draw pile into your hand. | 35.95 |
| bank | confirmed | Це сховище, з яким ви можете здійснювати морську торгівлю (maritime trade) під час свого ходу. Проте інколи там може не вистачати ресурсів для всіх гравців. | 10 | It is possible that during the game there will not be enough resources in the bank to supply all of the yields. | 5.07 |
| robber | confirmed | Розбійник (robber) блокує видобуток ресурсів на гексах, куди його переміщують. Гравці з поселеннями чи містами біля цього гекса не отримують ресурси. | 11 | If the robber is moved to any other terrain hex, he prevents that hex from producing resources. | 1.44 |
| settlement | confirmed | Поселення (settlement) — це будівля, яка приносить переможні очки та ресурси з сусідніх гексів. Її можна звести на перетині дорогами за певними правилами. | 11 | A settlement is worth 1 victory point. | 1.34 |
| city | confirmed | Місто (city) приносить у два рази більше ресурсів, ніж поселення (settlement), і дає 2 переможні очки. Його можна звести лише шляхом покращення вже наявного поселення. | 5 | Cities produce twice as many resources as settlements. | 1.49 |
| knight card | confirmed | Карта лицаря (knight card) — це карта розвитку, зігравши яку ви маєте одразу перемістити розбійник (robber) і поцупити ресурс у сусіда. | 5 | If you play a knight card, you must immediately move the robber. | 1.96 |
| Longest Road | confirmed | Найдовша дорога (Longest Road) — це спеціальна карта, яку отримує гравець за першу безперервну дорогу принаймні з 5 відрізків. Вона дає 2 переможні очки. | 9 | If you are the first player to build a continuous road of at least 5 individual road pieces, you take this special card and place it face up in front of you. | 1.35 |
| victory points | confirmed | Переможні очки (victory points) показують ваш успіх у грі, і гравець, який першим назбирає 10 таких очок у свій хід, одразу перемагає. | 14 | The first player to reach (be at) 10 victory points (VPs) on his/her turn wins the game. | 1.37 |

### Dominion

**Q1.** Гра закінчилася на моєму ході, я був першим гравцем, і ми з другом маємо порівну очок. Хто виграє?

У грі Dominion перемагає гравець із найменшою кількістю ходів, якщо є нічия за очками; якщо ж кількість ходів однакова, оголошується спільна перемога. Оскільки ви були першим гравцем і гра закінчилася на вашому ході, ви зробили на один хід більше, ніж ваш друг, тому переможе він.

Terms: victory points -> очко

**Q2.** Я щойно купив Smithy на останні монети. Чи потрапляє вона мені в руку, щоб я міг зіграти її зараз?

Згідно з правилами базової гри (dominion), щойно куплена карта Smithy (Smithy) вирушає до стопки скидання (Discard pile), а не одразу в руку.

Terms: Smithy -> Smithy; Discard pile -> стопка скидання

**Q3.** У мене на руці дві Smithy і більше жодних карт дій. Чи можу я зіграти обидві?

Згідно з базовою грою, ви можете зіграти обидві карти Сміті (Smithy), якщо у вас є достатньо дій (Actions) для кожної з них, адже розіграш однієї карти дії зазвичай витрачає одну дію.

Terms: action -> дія; smithy -> Сміті

**Q4.** Якщо я граю Throne Room на Market, скільки карт я витягну, скільки додаткових купівель отримаю і скільки дій у мене залишиться?

Коли ви розігруєте Тронний зал (Throne Room) на Ринок (Market), ви повністю виконуєте цю карту двічі: берете по 1 карті за кожен раз (загалом 2 карти), отримуєте додаткові дії та купуєте (Market дає їх двічі) і зрештою маєте 2 дії (Actions) і 2 покупки.

Terms: action -> дія

**Q5.** Чи можна зіграти Nobles як дію, і чи вона при цьому все одно рахується картою перемоги для очок наприкінці гри?

У наданих правилах нічого не сказано про карту Nobles, тому правила не дають відповіді на це запитання.

Terms: 

**Q6.** Як працює карта Possession? Чи керую я ходом іншого гравця, коли її граю?

На жаль, надані правила не містять інформації про карту Possession та про те, чи керуєте ви ходом іншого гравця.

Terms: 

**Q7.** Якщо я граю Throne Room на Feast, чи справді я отримаю дві карти, хоча Feast можна знищити лише раз?

Згідно з правилами базової гри (dominion), якщо ви зіграєте тронний зал (Throne Room) на бенкет (Feast), ви дійсно отримаєте дві карти, хоча знищити бенкет можна лише один раз.

Terms: Throne Room -> тронний зал; Feast -> бенкет

**Q8.** Якщо за один раунд на мене діють дві атаки, чи можу я обидва рази показати той самий Moat?

Так, ви можете показати рів (Moat) у відповідь на кожну атаку, оскільки ви щоразу повертаєте його до руки.

Terms: moat -> рів; attack -> атака

**Q9.** Що саме змінилося в ерраті та правилах Dominion 2019 року для базових карт?

Надані правила не містять інформації про зміни в ерраті та правилах Dominion 2019 року для базових карт.

Terms: 

**Q10.** Скільки Provinces та інших стосів карт перемоги використовувати в грі вшістьох з Intrigue?

Надані правила не містять інформації про те, скільки карт Province та інших карт перемоги слід використовувати в грі вшістьох або з доповненням Intrigue.

Terms: 

| term | status | explanation | page | quote | total s |
|---|---|---|---|---|---|
| victory points | confirmed | Очки перемоги (victory points) показують кількість балів гравця, і гравець із найбільшою їх кількістю перемагає в грі. | 8 | Most victory points wins. | 1.44 |
| Smithy | confirmed | Карта Smithy (Smithy) дозволяє вам взяти три нові карти з колоди. | 15 | Smithy – Draw three cards. | 1.03 |
| Discard pile | confirmed | Стопка скидання (Discard pile) — це місце, куди гравець кладе свої карти після скидання або завершення ходу. Верхня карта цієї стопки завжди відкрита для перегляду. | 7 | The top card of a player’s Discard pile is always visible. | 25.01 |
| action | confirmed | Під час фази дії (Action phase) гравець може викласти карту дії (Action card) зі своєї руки та виконати написані на ній інструкції. | 6 | In the Action phase, the player may play one Action card. | 4.35 |
| Throne Room | confirmed | Карта Throne Room дозволяє вам зіграти іншу карту дії з руки два рази підряд. | 15 | Throne Room – You pick another Action card in your hand, play it, and play it again. | 1.58 |
| Feast | confirmed | Бенкет (Feast) дозволяє отримати карту з запасу та покласти її до скиду. | 13 | The gained card goes into your Discard pile. | 1.13 |
| moat | confirmed | Рів (Moat) — це карта атаки (Attack), яку можна показати з руки, щоб захиститися від чужих атак, а також зіграти у свій хід як дію (Action), щоб взяти дві карти. | 14 | Moat can also be played on your turn as an Action to draw 2 cards. | 1.7 |
| attack | confirmed | Атаka (attack) — це властивість карти, яка вказує відповідне слово на нижній лінії та впливає на інших гравців, проте її ефект можна заблокувати за допомогою рову (moat). | 14 | An Attack card is one that says "Attack" on the bottom line | 1.16 |

### Scythe

**Q1.** Що таке мех і що він робить у грі?

Мехи (mechs) — це пластикові бойові мініатюри, які разом із персонажами беруть участь у боях і не можуть пересуватися по озері за замовчуванням, якщо немає спеціальних здібностей (scythe, сторінка 5, 11). Під час дії пересування (move) мех може перевозити будь-яку кількість ваших робітників, але не може переносити вашого персонажа (scythe, сторінка 5, 11). Мехи також розгортаються на контрольованій території з робітником за допомогою металу, щоб захищати робітників, розширювати імперію та давати нові здібності (scythe, сторінка 15).

Terms: mech -> мех; move -> пересування; deploy -> розгортати

**Q2.** Чим відрізняються робітники від мехів?

Згідно з правилами базової гри Scythe, робітники (worker) та мехи (mech) мають різні властивості. Робітники виробляють ресурси та нових робітників, розгортають мехи (deploy) і будують споруди. Мехи беруть участь у бою, а також під час пересування (move) можуть перевозити будь-яку кількість робітників.

Terms: worker -> робітник; mech -> мех; move -> пересування; deploy -> розгортати

**Q3.** Як працює бойова потужність у бою?

У бою ви вибираєте кількість сили за допомогою шкали сили (Power Dial), орієнтуючись на поточне значення на треку сили (Power Track), причому максимальна витрата обмежена сімома одиницями. Додатково можна залучити карти бою (combat card), сховавши їх за шкалою сили з розрахунку по одній карті на кожен ваш юніт у бою (мех або персонаж). Після одночасного відкриття шкали сили та карт додаються бонуси від цих карт, і гравець із найбільшою загальною потужністю перемагає. Після цього обидва гравці сплачують обрану на шкалі силу, а використані карти скидають.

Terms: mech -> мех; combat card -> карта бою

**Q4.** Що таке популярність і на що вона впливає?

Популярність (popularity) — це ресурс, який використовується під час зіткнень (encounters) та визначає ваш множник підрахунку очок наприкінці гри. Правила гри з базової гри (scythe) зазначають, що чим вища ваша популярність, тим більше монет ви заробите у трьох категоріях підрахунку очок: за кожну розміщену зірку, за кожну контрольовану територію та за кожні 2 контрольовані ресурси.

Terms: popularity -> популярність

**Q5.** Для чого потрібні зірки і як їх отримують?

Гра завершується одразу після того, як хтось розмістить свою шосту зірку (star), які наприкінці гри приносять монети згідно з правилами документа Scythe (стор. 27). Зірку можна отримати за досягнення певних цілей: покращити всі 6 покращень, розгортати (deploy) всі 4 мехи (mech), збудувати всі 4 структури, завершити набір всіх 4 рекрутів, виставити всіх 8 робітників (worker) на поле, розкрити 1 виконану карту цілі, виграти бій до 2 разів, а також досягти 18 популярності (popularity) або 16 сили.

Terms: star -> зірка; mech -> мех; worker -> робітник; popularity -> популярність

**Q6.** Що таке територія і чим особливі території з фабрикою?

Територія (territory) — це гекс на ігровому полі, позначений певним типом місцевості, наприклад, фермою, лісом, горою, тундрою, селом, озером або фабрикою (factory). Особливість фабрики полягає в тому, що вона не виробляє жодних ресурсів, а наприкінці гри контролюючий її гравець отримує за неї цілих 3 території замість 1.

Terms: territory -> територія; factory -> фабрика

**Q7.** Як отримати покращення і що воно дає?

Щоб отримати покращення (upgrade) у грі Scythe, сплатите вартість у вигляді нафти, візьміть кубик технології (technology cube) із будь-якого зеленого поля на вашому планшеті гравця (player mat) та перемістіть його на будь-яке порожнє червоне поле з рамкою у вигляді дужок. Це покращує ефективність інфраструктури вашої імперії.

Terms: upgrade -> покращення; oil -> нафта; technology cube -> кубик технології; player mat -> планшет гравця

**Q8.** Що таке зустріч і коли її можна взяти?

Зустріч (encounter) — це подія, коли ваш персонаж (character) подорожує Східною Європою та взаємодіє з місцевими жителями та ситуаціями. Ви можете взяти зустріч, коли переміщуєте свого персонажа на територія (territory) з жетоном зустрічі (encounter token). Рух персонажа на цьому завершується, і він більше не може рухатися цього ходу. Саму карту зустрічі витягують тоді, коли ваша дія пересування (move) повністю завершена і розв'язано всі бої, але перед тим, як виконувати дію нижнього ряду.

Terms: encounter -> зустріч; character -> персонаж; territory -> територія; encounter token -> жетон зустрічі

**Q9.** Яка мета гри і коли вона закінчується?

Мета гри полягає в тому, щоб наприкінці мати найбільше багатство (fortune), яке складається з монет, зароблених протягом партії та під час фінального підрахунку очок за зірки (star), підконтрольні території (territory) та ресурси (Scyme, стор. 1). Гра одразу завершується щойно хтось із гравців викладає свою 6-ту зірку на трек тріумфу (Scyme, стор. 28, 31).

Terms: star -> зірка; territory -> територія

**Q10.** Що таке фракція і чим вона відрізняється від планшета гравця?

Схейт (Scythe) ойынында берілген ережелер фракция мен планшеттің айырмашылығын түсіндірмейді, тек әр фракцияның өз планшетінде (Faction Mat) көрсетілген ерекше қабілеттері мен бастапқы жағдайлары болатынын айтады.

Terms: 

| term | status | explanation | page | quote | total s |
|---|---|---|---|---|---|
| mech | confirmed | Мех (mech) — це бойова одиниця у грі, яка може пересуватися територіями та перевозити ресурси й ваших робітників. | 5 | Mechs can engage in combat and , when moving, can transport any number of workers. | 4.33 |
| move | confirmed | Дія пересування (move) дозволяє вам перемістити до двох різних контрольованих юнітів на сусідню територію. | 11 | MOVE: Move up to 2 different units you control (character, worker, or mech) from one territory (or home base) to one adjacent territory. | 4.87 |
| deploy | confirmed | Дія розгортати (deploy) дозволяє розміщувати мех (mech) на контрольованій території з робітником (worker) за допомогою металу, щоб розширити свої володіння. | 15 | To deploy a mech, pay the cost, choose any mech on your Faction Mat, and place that mech on a territory you control with at least one worker on it. | 1.3 |
| worker | confirmed | Робітник (worker) виробляється на селах та залишається на ігровому полі назавжди, не повертаючись на планшет гравця. | 31 | Once produced, workers may never return to your Player Mat. | 1.29 |
| combat card | confirmed | Бойова карта (combat card) — це ресурс, який можна отримати під час гри та використати в бою для тимчасового посилення своєї сили. | 12 | Combat cards are used to augment the power you spend in combat | 15.95 |
| popularity | confirmed | Популярність (popularity) — це показник, який використовується під час зустрічей (encounter) та визначає множник ваших нагород наприкінці гри. | 12 | Popularity is a commodity used in Encounters, and it determines your scoring multiplier at the end of the game. | 5.15 |
| star | confirmed | Зірка (star) — це спеціальна відзнака, яку гравці отримують за досягнення певних цілей в імперії. Гра одразу завершується, коли хтось розміщує свою шосту зірку. | 28 | The game immediately ends when a player places their 6th star token | 1.26 |
| territory | confirmed | Територія (territory) — це шестикутник на ігровому полі, який має певну категорію місцевості. | 4 | A territory is a hex on the board labeled with one of the following terrain types | 1.01 |
| factory | confirmed | Фабрика (The Factory) — це особлива територія в центрі ігрового поля, яка не виробляє ресурсів, але наприкінці гри зараховується як три території гравцю, що її контролює. | 25 | At the end of the game, the Factory is worth a total of 3 territories (instead of just 1) to the player who controls it. | 1.2 |
| upgrade | confirmed | Покращення (upgrade) робить інфраструктуру ефективнішою завдяки використанню нафти (oil). Для цього потрібно перемістити кубик технології з зеленого поля на планшеті на порожнє червоне поле з рамкою. | 14 | Upgrading improves the efficiency of the infrastructure in your growing empire. | 22.66 |
| oil | confirmed | Нафта (oil) — це один із ресурсів у грі, який використовується для виконання покращення (upgrade) вашої інфраструктури. | 14 | The resource used to upgrade is oil. | 8.56 |
| technology cube | confirmed | Кубики технологій (technology cube) лежать на вашому планшеті (Player Mat) і використовуються для виконання дії покращення (upgrade). Коли ви її робите, то берете один такий кубик з зеленого поля та переміщуєте його на червоне. | 14 | To upgrade, pay the cost, pick up a technology cube from any green box on your Player Mat, and place it on any empty red box with bracketed borders. | 1.61 |
| player mat | confirmed | Планшет гравця (player mat) — це місце, де ви обираєте дії під час ходу та бачите свої стартові ресурси і налаштування. | 8 | Your Player Mat is where you’ll be choosing actions during the game. | 1.14 |
| encounter | confirmed | Зустріч (encounter) — це подія, яка відбувається, коли ваш персонаж (character) переходить на територію з жетоном зустрічі. Вибираючи один із варіантів на карті зустрічі, ви отримуєте певні бонуди чи сплачуєте витрати. | 24 | As your character treks across Eastern Europa, they will encounter a number of local people and situations. | 1.21 |
| character | confirmed | Персонаж (character) представляє вас на ігровому полі та виконує місію на територіях навколо Фабрики. | 5 | You are represented on the board by your character. | 1.1 |
| encounter token | confirmed | Жетон зустрічі (encounter token) розміщується на певних територіях дошки, щоб ваш персонаж міг взаємодіяти з місцевими жителями. | 6 | Place 1 encounter token on each territory marked with an encounter symbol on the board (11 total tokens). | 2.16 |
