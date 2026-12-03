# Contextual chunks (hierarchical RAG, stage 1)

Script `scripts/hrag_contextual_chunks.py`, protocol `experiments/hierarchical_rag.yaml`, run `runs/2026-11-02_hrag` (2026-11-02). Model `gemini-3.1-flash-lite` (router, mode=experiment, prompt `hrag-ctx-2`). Batches of <= 4 chunks, own text cut to 1100 chars, neighbours 160 chars, outline = section titles only.

Validation: language `qa/langcheck`, 8-45 words, <= 2 sentences, <= 320 chars, support = bge-m3 cosine(context, own chunk text) >= 0.6 (`SUPPORT_THRESHOLD`, `reports/system/support_score_check.md`). One repair round for failed items.

## Numbers

| game | chunks | ok first try | ok after repair | failed | support p5 / p50 | unrelated-chunk baseline p50 / p95 / max | own chunk rank 1 / top-3 (diagnostic) |
|---|---|---|---|---|---|---|---|
| Wingspan | 25 | 24 | 0 | 1 | 0.631 / 0.711 | 0.538 / 0.644 / 0.655 | 21/24 / 23/24 |
| Munchkin | 29 | 26 | 0 | 3 | 0.607 / 0.704 | 0.54 / 0.659 / 0.666 | 21/26 / 26/26 |

## LLM calls

- real calls: **17**, cached replies: 0, prompt tokens 34452, completion tokens 10882 (real calls only)
- max prompt+completion of one request: 4145 tokens (limit 6000)

## Failures

- Wingspan `wingspan:structural:0`: language_unsure - "W I N G S P A N: Цей вступ знайомить гравців із тематикою гри про колекціонування птахів та пояснює основні механіки побудови ігрового рушія"
- Munchkin `game-b3f11616:structural:0`: unsupported(0.49) - "Вступ та огляд компонентів: розділ знайомить з метою гри, переліком ігрових компонентів та пояснює, які карти вважаються активними під час п"
- Munchkin `game-b3f11616:structural:26`: unsupported(0.59) - "Класи та раси: правила визначають, коли можна викладати карти класів і рас, а також пропонують варіанти для урізноманітнення ігрового процес"
- Munchkin `game-b3f11616:structural:28`: unsupported(0.48) - "Вихідні дані: розділ містить інформацію про розробників, тестувальників та команду, що працювала над створенням і перекладом українського ви"

## Examples (first chunks that passed, every 2nd one in document order)

### Wingspan

- `wingspan:structural:1` (W I N G S P A N > Components), support 0.767
  - chunk: Components 1 rulebook 1 Appendix 1 goa l board 1 bird tray 5 player mats 1 scorepad 170 bird cards 26 bonus cards omnivore expert Birds that eat Any bird that specifically has a symbol as part of its food cost. per bird2 (10% of cards) 75 egg miniatures 40 woo...
  - context: **Components: Перелік усіх ігрових елементів, включаючи карти птахів (bird cards), жетони їжі (food tokens) та мініатюри яєць (egg miniatures), необхідних для підготовки до партії.**
- `wingspan:structural:3` (W I N G S P A N > Setup > Player Setup), support 0.767
  - chunk: Player Setup A. Each player receives: • 1 player mat • 8 action cubes of one color • 2 random bonus cards • 5 random bird cards • 5 food tokens (1 of each type: , , , , ) You may keep your hand of cards private or public throughout the game. B. Keep up to 5 bi...
  - context: **Player Setup: Процес розподілу початкових ресурсів між гравцями, включаючи вибір карт птахів (bird cards) та жетонів їжі (food tokens), що визначає стратегічний старт кожного учасника.**
- `wingspan:structural:5` (W I N G S P A N > OVERVIEW > Round Structure), support 0.696
  - chunk: Round Structure When all players have placed all of their action cubes, the round is over. Follow these steps in order: 1. Remove all action cubes from your player mat. 2. Score the end-of-round goal for the round you just completed. 3. Discard all face-up bir...
  - context: **Структура раунду (Round Structure): цей фрагмент описує дії, які гравці виконують після завершення всіх ходів, включаючи підрахунок цілей раунду та підготовку до наступного етапу гри.**
- `wingspan:structural:7` (W I N G S P A N > THE FOUR ACTIONS), support 0.741
  - chunk: THE FOUR ACTIONS Each turn, you will take 1 action. This section describes each action in more detail. OPTION 1. play a bird from your hand Before choosing to play a bird from your hand, consider its habitat, food requirements, and egg cost. Each bird has habi...
  - context: **Чотири дії (The Four Actions): цей розділ детально описує варіанти ходів гравця, починаючи з правил розіграшу карти птаха з руки та вимог до його розміщення в середовищі існування.**
- `wingspan:structural:9` (W I N G S P A N > THE FOUR ACTIONS > OPTION 1. play a bird from your hand > When you choose to play a bird, do the following:), support 0.713
  - chunk: 3. Place the bird card on the leftmost exposed slot in its corresponding habitat and move your action cube to the left side of the PLAY A BIRD row. The three habitats are: forest grassland wetland If multiple habitat symbols are shown on the bird card, you can...
  - context: **Розіграш карти птаха (play a bird from your hand): Тут пояснюється, як розмістити карту птаха у відповідному середовищі існування на планшеті гравця та коли можна використовувати властивості птахів з позначкою «ПРИ РОЗІГРАШІ» (WHEN PLAYED).**
- `wingspan:structural:11` (W I N G S P A N > THE FOUR ACTIONS > OPTION 2. Gain Food and Activate Forest Bird Powers > Managing the birdfeeder), support 0.662
  - chunk: Managing the birdfeeder The birdfeeder has a tray to hold the 5 food dice. The dice removed from the birdfeeder when a player gained food will remain outside the tray until the birdfeeder is refilled. If the birdfeeder tray is ever empty, throw all 5 dice back...
  - context: **Керування годівницею (Managing the birdfeeder): Цей розділ описує правила використання лотка з кубиками їжі, включаючи умови для повторного кидка всіх кубиків, якщо годівниця порожня або всі кубики мають однакові грані.**
- `wingspan:structural:13` (W I N G S P A N > THE FOUR ACTIONS > OPTION 3. Lay Eggs and Activate Grassland Bird Powers), support 0.729
  - chunk: OPTION 3. Lay Eggs and Activate Grassland Bird Powers Eggs are part of the cost of playing bird cards in columns 2 – 5. Also, each egg on the bird cards on your player mat is worth 1 point at the end of the game. When you choose to lay eggs, do the following: ...
  - context: **Варіант 3. Відкладання яєць та активація сил птахів луків: Цей розділ описує процес розміщення яєць на картах птахів для оплати вартості розіграшу та отримання переможних очок наприкінці гри.**
- `wingspan:structural:15` (W I N G S P A N > THE FOUR ACTIONS > OPTION 4. Draw Bird Cards and Activate Wetland Bird Powers), support 0.711
  - chunk: OPTION 4. Draw Bird Cards and Activate Wetland Bird Powers The cards available for you to draw are the 3 face-up cards on the bird tray and the top card of the bird deck. When you choose to draw cards, do the following: 1. Place an action cube in the leftmost ...
  - context: **Варіант 4. Добір карт птахів та активація сил птахів водно-болотних угідь: Цей розділ пояснює, як гравці можуть отримувати нові карти з лотка або колоди та використовувати додаткові можливості для добору.**
- `wingspan:structural:17` (W I N G S P A N > BIRD POWERS), support 0.749
  - chunk: BIRD POWERS Powers on bird cards fall into 3 categories: WHEN ACTIVATED (brown): These powers may be activated from right to left whenever you use the corresponding habitat. Cache: This refers to putting a food token on a bird (the bird is saving the food for ...
  - context: **Здібності птахів (Bird Powers): Цей розділ описує три типи здібностей на картах птахів, включаючи коричневі, рожеві та спеціальні механіки, такі як накопичення їжі або створення зграй.**
- `wingspan:structural:19` (W I N G S P A N > END OF THE ROUND), support 0.772
  - chunk: END OF THE ROUND When players have placed all their available action cubes (1 cube per turn), the round is over. At round end: 1. Remove all action cubes from your player mat. 2. Score the end-of-round goal for the round you just completed. 3. Discard all face...
  - context: **Кінець раунду (End of the Round): Цей розділ визначає послідовність дій, які гравці виконують після використання всіх своїх кубиків дій, включаючи підрахунок цілей та оновлення ігрового поля.**

### Munchkin

- `game-b3f11616:structural:1` (Підготовка до гри), support 0.749
  - chunk: Підготовка до гри Грати можуть від трьох до шести осіб. Кожному гравцеві знадобляться 10 фішок (монет, жетонів чи ще яких однакових предметів) для підрахунку рівнів. Рука: карти, що ти маєш у руці, поки що не беруть участі у грі. Але їх не можна позбутися прос...
  - context: **Підготовка до гри: цей розділ описує початкові дії гравців, включаючи підготовку фішок для підрахунку рівнів, розподіл карт на колоди та встановлення ліміту карт у руці.**
- `game-b3f11616:structural:3` (Створення персонажу), support 0.786
  - chunk: Створення персонажу Кожен починає гру людиною 1-го рівня без класу. Ги-ги... Подивись на вісім карт, отримані при роздачі. Якщо у тебе є карти раси чи класу, можеш за бажанням зіграти по одній кожного виду, виклавши їх перед собою. Якщо у тебе є манатки (с. 9)...
  - context: **Створення персонажу: цей розділ пояснює, як гравці починають гру з базовими характеристиками та як вони можуть одразу викласти на стіл свої перші карти раси, класу чи манатки.**
- `game-b3f11616:structural:5` (Фази ходу), support 0.803
  - chunk: Фази ходу На початку ходу можна зіграти карти, «вдягнути» або «зняти» манатки, помінятися ними з іншими гравцями та продати манатки за рівні. Коли ти вре- шті наведеш лад із картами, переходь до першої фази. 1) Виламуй двері Відкрий верхню карту з колоди две- ...
  - context: **Фази ходу: Описує підготовку до активних дій та першу фазу ходу, під час якої гравець відкриває двері, стикається з потворами, прокляттями або іншими картами.**
- `game-b3f11616:structural:7` (Фази ходу > 4) Роздача слонів), support 0.83
  - chunk: 4) Роздача слонів Якщо наприкінці ходу в тебе у руці більше п’яти карт, зіграй зайві або віддай їх гравцеві з найнижчим рівнем. Якщо найнижчий рівень у кількох гравців, розділи між ними карти якомога рівно, але сам виріши, кому дістанеться більше. Якщо най- ни...
  - context: **4) Роздача слонів: Регулює кількість карт у руці наприкінці ходу та пояснює базові принципи бою, де перемога залежить від порівняння бойової сили гравця та потвори.**
- `game-b3f11616:structural:9` (Втручайся у бій > Бій з кількома потворами), support 0.704
  - chunk: Бій з кількома потворами Деякі карти (зокрема «Приблудна потвора») дозволяють твоїм суперни- кам залучати інших потвор до твого бою. Тобі доведеться подолати їхню об’єднану бойову силу. Особливі зді- бності кожної потвори впливають на весь бій. Деякі карти доз...
  - context: **Бій з кількома потворами: Пояснює механіку протистояння кільком ворогам одночасно, наголошуючи, що втеча або перемога стосуються всіх потвор у бою, а не кожної окремо.**
- `game-b3f11616:structural:11` (Фази ходу > 3) Обшукай кімнату), support 0.697
  - chunk: Якщо хтось тобі успішно допоміг, потвору знищено. Скинь її у від- бій, візьми скарби та виконай осо- бливі інструкції на карті потвори. Ти отримуєш рівень за кожну вбиту потвору. Твій помічник рівнів не бере, якщо тільки він не ельф, тоді він теж отримує рівен...
  - context: **3) Обшукай кімнату: Встановлює правила отримання винагороди після спільної перемоги, визначаючи, хто забирає скарби та хто отримує рівні за вбитих потвор.**
- `game-b3f11616:structural:13` (Втручайся у бій > Накивай п’ятами), support 0.749
  - chunk: Накивай п’ятами ється… Але прочитай карту. Деякі потвори можуть скривдити тебе, на- віть якщо ти від них утік! Якщо ніхто тобі не допоміг… або хтось хотів допомогти, але інші манчкіни все так підлаштували, що ви й удвох не можете перемогти… ти маєш тікати. Якщ...
  - context: **Накивай п’ятами: Цей розділ пояснює правила втечі від потвори, коли перемога неможлива, включаючи кидок кубика та можливі негативні наслідки невдалої втечі.**
- `game-b3f11616:structural:15` (Втручайся у бій > Смерть), support 0.657
  - chunk: Смерть Скарби Коли ти вбиваєш потвору або по- збавляєшся неї за допомогою пев- ної карти, ти отримуєш її скарби. В нижній частині карти потвори вказано кількість її скарбів. Саме стільки карт ти і тягнеш. Витягуй скарби втемну, якщо убив потвору самостійно, і ...
  - context: **Смерть: Цей розділ визначає наслідки загибелі персонажа, описуючи, які карти залишаються у гравця, а які стають здобиччю інших учасників під час мародерства.**
- `game-b3f11616:structural:17` (Манатки), support 0.621
  - chunk: Раса: герої можуть бути людьми, ельфами, ґномами чи дрібнолюди- ками. Якщо в тебе нема карти раси, ти звичайна людина. У людей немає ніяких осо- бливих здібностей, для інших рас вони вказані на картах. Ти отримуєш здібності раси тоді, коли граєш карту і кладеш...
  - context: **Манатки: описує механіку вибору раси та класу, пояснюючи, як гравці отримують або втрачають спеціальні здібності, змінюючи карти перед собою під час гри.**
- `game-b3f11616:structural:19` (Манатки), support 0.711
  - chunk: Манатки Кожна манатка має свою назву, силу, розмір та вартість у золотих монетах. Карта манатки у тебе в руці не враховується допоки ти її не зіграєш, відтоді ти її «несеш». Ти можеш нести скільки завгодно дрібних манаток, але тільки одну велику. Всі манатки, ...
  - context: **Манатки: встановлює правила носіння та використання предметів, визначаючи обмеження на кількість великих манаток та процедуру їх продажу чи скидання при втраті здібностей.**

