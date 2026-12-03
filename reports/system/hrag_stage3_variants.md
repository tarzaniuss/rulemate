# HRAG stage 3 and 4: variants V0-V3, automatic screening

Run dir `runs/2026-11-02_hrag`; answers `answers/<variant>.jsonl`; script `scripts/hrag_run_variants.py` (answers) and `scripts/hrag_screen.py` (this report; numbers in `screening.json`). Questions complete in all variants: 18. Protocol: `experiments/hierarchical_rag.yaml` incl. amendment_1 (product answer path, mode system, normal context budget, equal total context). Answers are NOT cached between variants.

## Budget equality (measured on the real first answer request)

Context = everything before `Question:` in the user message (excerpts, context lines, game notes, BGG line). The longer instruction of V1-V3 is system prompt, not context; the 16000-token request cap is binding for long contexts, so a variant can keep slightly fewer excerpt tokens than V0 (never more).

| variant | context tokens / V0 (mean) | min | max | mean prompt tokens (API) | mean excerpts kept |
|---|---|---|---|---|---|
| V0 | 1.000 | 1.000 | 1.000 | 13450 | 26.7 |
| V1 | 0.974 | 0.923 | 0.997 | 13713 | 22.6 |
| V2 | 0.973 | 0.942 | 0.999 | 12273 | 19.7 |
| V3 | 0.972 | 0.942 | 0.999 | 14870 | 19.7 |

## Screening table

| variant | language | mixed script | foreign Latin | truncation | parse failed | refusals (flag or no citation) | gold facts recalled | weak support | verified quotes | mean chars | mean sentences | mean latency s | answers from fallback model |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| V0 | 0 | 0 | 0 | 0 | 0 | 1 | 13/15 | 7/67 (10%) | 55/55 (100%) | 565 | 4.9 | 5.5 | 0 |
| V1 | 0 | 0 | 0 | 0 | 0 | 1 | 13/15 | 2/58 (3%) | 58/58 (100%) | 539 | 4.1 | 5.5 | 0 |
| V2 | 0 | 0 | 0 | 0 | 0 | 1 | 12/15 | 4/54 (7%) | 51/51 (100%) | 506 | 4.0 | 4.2 | 0 |
| V3 | 0 | 0 | 0 | 0 | 0 | 1 | 12/15 | 4/70 (6%) | 58/58 (100%) | 580 | 4.9 | 5.3 | 0 |

Numbers in the anomaly columns are counts of answers (of 18). Gold facts: the 5 Wingspan questions with `key_facts` (semantic cosine >= 0.66, scripts/system_answer_fact_recall.py). A BGG line can make a fact like the player count 'recalled' in V2/V3 without the rulebook (see bgg columns below).

## Verdict against V0

- **V1: PASS**
- **V2: FAIL** - gold recall 12 < V0 13
- **V3: FAIL** - gold recall 12 < V0 13

Passing: ['V1']. Proxy score (lower is better; unexplained terms + duplicate-term pairs + tautology + one-sentence answers): {'V1': 18, 'V2': 13, 'V3': 10}. **BEST = V1** (chosen by the screening rules).

## Automatic PROXIES of the qualitative failure modes (approximations, not the user's reading)

| variant | game terms mentioned | of them not explained | duplicate bold-term pairs | tautology (<= 2 sentences, >= 60% of stems from the question) | one-sentence answers | BGG named in answer | BGG as citation | label leaks | answers with [bracket] markers | plan present |
|---|---|---|---|---|---|---|---|---|---|---|
| V0 | 50 | 11 | 0 | 0 | 4 | 0 | 0 | 0 | 1 | 0 |
| V1 | 54 | 13 | 0 | 1 | 4 | 0 | 0 | 0 | 1 | 0 |
| V2 | 47 | 9 | 0 | 1 | 3 | 2 | 0 | 0 | 2 | 0 |
| V3 | 52 | 9 | 0 | 0 | 1 | 2 | 0 | 0 | 0 | 18 |

Proxy definitions: a key concept of the game model is 'mentioned' when all stems of its name occur in the answer; 'not explained' when the first mentioning sentence plus the next one has bge-m3 cosine < 0.60 with the concept's definition text; duplicate pair = two different bold terms with cosine >= 0.85 and no shared stem; tautology = <= 2 sentences and >= 60% of the answer's word stems occur in the question. Misread intent (mode 1) has no automatic proxy: read the duration questions below.

## Per question

| question | V0 chars/cits/weak/flags | V1 chars/cits/weak/flags | V2 chars/cits/weak/flags | V3 chars/cits/weak/flags |
|---|---|---|---|---|
| hr_wingspan_01 | 1222/2/5/- | 894/9/0/- | 772/3/0/- | 1475/10/0/- |
| hr_wingspan_02 | 2011/2/1/- | 1866/7/1/- | 2381/2/0/- | 1444/1/0/- |
| hr_wingspan_03 | 247/1/0/- | 236/1/0/- | 206/1/0/- | 205/1/0/- |
| hr_wingspan_04 | 156/3/0/- | 264/2/1/- | 437/3/1/- | 292/2/0/- |
| hr_wingspan_05 | 171/1/0/- | 207/1/0/- | 171/1/0/- | 205/1/0/- |
| hr_wingspan_06 | 162/1/0/- | 91/1/0/- | 71/1/0/- | 274/1/0/- |
| hr_wingspan_07 | 207/2/0/- | 262/2/0/- | 227/1/0/- | 210/1/0/- |
| hr_wingspan_08 | 1259/9/0/- | 1062/5/0/- | 1516/14/3/- | 818/7/1/- |
| hr_munchkin_01 | 1133/6/0/- | 933/5/0/- | 724/5/0/- | 659/3/0/- |
| hr_munchkin_02 | 904/4/1/- | 1199/7/0/- | 796/3/0/- | 1654/9/2/- |
| hr_munchkin_03 | 756/6/0/- | 312/2/0/- | 407/5/0/- | 941/6/0/- |
| hr_munchkin_04 | 261/3/0/- | 234/4/0/- | 251/3/0/- | 346/3/0/- |
| hr_munchkin_05 | 98/3/0/- | 85/2/0/- | 160/2/0/- | 172/2/0/- |
| hr_munchkin_06 | 627/5/0/- | 1158/4/0/- | 365/3/0/- | 673/4/0/- |
| hr_munchkin_07 | 195/1/0/- | 367/1/0/- | 222/1/0/- | 440/2/0/- |
| hr_munchkin_08 | 620/4/0/- | 357/3/0/- | 251/2/0/- | 463/4/1/- |
| hr_wingspan_09 | 82/2/0/- | 101/2/0/- | 85/1/0/- | 93/1/0/- |
| hr_munchkin_09 | 64/0/0/R | 76/0/0/R | 74/0/0/R | 67/0/0/R |

Flags: L language, M mixed script, F foreign Latin, T truncation, P parse failed, R refusal.

## Gold facts per question (recalled/facts)

| question | V0 | V1 | V2 | V3 |
|---|---|---|---|---|
| hr_wingspan_01 | 4/4 | 4/4 | 3/4 | 4/4 |
| hr_wingspan_03 | 2/3 | 2/3 | 2/3 | 1/3 |
| hr_wingspan_04 | 3/3 | 3/3 | 3/3 | 3/3 |
| hr_wingspan_06 | 2/2 | 2/2 | 2/2 | 2/2 |
| hr_wingspan_07 | 2/3 | 2/3 | 2/3 | 2/3 |

Gold facts NOT recalled (miss class: RETRIEVAL = quote not in the context the model saw, GENERATION = in context but not in the answer, REFUSAL):

- V0 hr_wingspan_03: Платити за птахів можна лише їжею поруч із матом, а не кешованою на картах. | GENERATION | cos 0.659
- V0 hr_wingspan_07: У першому стовпчику яєць платити не треба. | GENERATION | cos 0.585
- V1 hr_wingspan_03: Якщо жетони їжі закінчилися, кешувати можна карти (скинуті). | GENERATION | cos 0.654
- V1 hr_wingspan_07: У першому стовпчику яєць платити не треба. | GENERATION | cos 0.585
- V2 hr_wingspan_01: Першого гравця обирають навмання і дають йому жетон першого гравця. | GENERATION | cos 0.656
- V2 hr_wingspan_03: Платити за птахів можна лише їжею поруч із матом, а не кешованою на картах. | GENERATION | cos 0.658
- V2 hr_wingspan_07: У першому стовпчику яєць платити не треба. | GENERATION | cos 0.574
- V3 hr_wingspan_03: Якщо жетони їжі закінчилися, кешувати можна карти (скинуті). | GENERATION | cos 0.654
- V3 hr_wingspan_03: Платити за птахів можна лише їжею поруч із матом, а не кешованою на картах. | GENERATION | cos 0.622
- V3 hr_wingspan_07: У першому стовпчику яєць платити не треба. | GENERATION | cos 0.585

## Four example questions, full answers of all variants

### Munchkin: Як почати гру? (`hr_munchkin_01`)

Question: Як почати гру?

**V0** (1133 chars, 6 citations, model gemini-3.5-flash-lite)

Щоб почати гру, підготуйте необхідні компоненти та роздайте початкові карти кожному гравцеві.

1. Підготуйте гравців та лічильники: у грі можуть брати участь від трьох до шести осіб, і кожному знадобиться по 10 фішок (монет, жетонів чи ще яких однакових предметів) для підрахунку рівнів.
2. Підготуйте колоди карт: розділіть карти на дві колоди – дверей та скарбів, перемішай кожну з них окремо та роздайте гравцям по чотири карти з кожної колоди.
3. Створіть персонажів: кожен починає гру людиною 1-го рівня без класу.
4. Зіграйте початкові карти: подивись на вісім карт, отримані при роздачі, і якщо у тебе є карти раси чи класу, можеш за бажанням зіграти по одній кожного виду, виклавши їх перед собою, а якщо у тебе є манатки, також можеш їх зіграти.
5. Визначте першого гравця та стать: визначте, хто ходитиме першим: киньте кубик, посперечайтеся про результат, значення цього речення, і чи значення те, що тут нібито не вистачає одного слова, причому на початку гри стать твого героя така сама, як і в тебе, а надалі гравці ходять по черзі, коли перший гравець закінчує хід, наступним ходить гравець зліва від нього і так далі.

**V1** (933 chars, 5 citations, model gemini-3.5-flash-lite)

Щоб розпочати гру, підготуйте необхідні компоненти та розподіліть стартові карти між гравцями. У грі можуть брати участь від трьох до шести осіб, і кожному знадобиться по 10 фішок (монет, жетонів чи ще яких однакових предметів) для підрахунку рівнів.

1. Підготуйте карти: розділіть їх на дві колоди — дверей та скарбів, окремо перемішайте кожну з них і роздайте кожному гравцеві по чотири карти з кожної колоди.
2. Визначте першого гравця: киньте кубик і посперечайтеся про результат, а гравці потім ходитимуть по черзі, коли наступним ходить гравець зліва від того, хто закінчив хід.
3. Створіть персонажа: кожен починає гру людиною 1-го рівня без класу, після чого подивіться на вісім карт, отриманих при роздачі, і якщо у вас є карти раси чи класу, можете за бажанням зіграти по одній кожного виду, виклавши їх перед собою, або зіграти манатки (предмети екіпірування).

Визначте кидком кубика або суперечкою, хто ходитиме першим.

**V2** (724 chars, 5 citations, model gemini-3.5-flash-lite)

Щоб розпочати гру, спершу підготуйте необхідні компоненти та розподіліть ролі. Грати можуть від трьох до шести осіб, і кожному знадобиться 10 фішок для підрахунку рівнів. Розділіть карти на дві колоди — дверей та скарбів — та окремо перемішайте кожну з них. Роздайте всім гравцям по чотири карти з кожної колоди, після чого визначте кидком кубика або суперечкою, хто ходитиме першим. Кожен гравець починає гру людиною 1-го рівня без класу. Подивіться на свої вісім отриманих карт, і якщо серед них є карти раси чи класу, ви можете за бажанням викласти по одній кожного виду перед собою, а також зіграти манатки — карти спорядження, що дають бонуси. Якщо ви сумніваєтеся, чи можна зараз грати певну карту, просто зіграйте її.

**V3** (659 chars, 3 citations, model gemini-3.5-flash-lite)

Щоб розпочати гру, підготуйте необхідні компоненти та створіть своїх перших персонажів.

У грі можуть брати участь від трьох до шести осіб, і кожному знадобиться 10 фішок (монет, жетонів чи ще яких однакових предметів) для підрахунку рівнів. Розділіть усі карти на дві колоди — дверей та скарбів, перемішайте кожну з них окремо та роздайте кожному гравцеві по чотири карти з кожної колоди.

Кожен гравець починає гру людиною 1-го рівня без класу. Подивіться на вісім отриманих при роздачі карт: якщо серед них є карти раси чи класу, ви можете за бажанням зіграти по одній кожного виду, виклавши їх перед собою, а також викласти манатки (предмети спорядження).

_Hidden plan of V3 (never shown to the user):_ Опишіть підготовку до гри у правильній послідовності: кількість гравців, роздача фішок рівнів, поділ колод карт і початкова роздача, а також створення персонажа з початковими картами на руці.

### Munchkin: Скільки триває партія? (`hr_munchkin_09`)

Question: Скільки триває партія?

**V0** (64 chars, 0 citations, model gemini-3.5-flash-lite, refusal)

Правила гри не містять інформації про те, скільки триває партія.

**V1** (76 chars, 0 citations, model gemini-3.5-flash-lite, refusal)

На жаль, надані правила не містять інформації про те, скільки триває партія.

**V2** (74 chars, 0 citations, model gemini-3.5-flash-lite)

Надані правила не містять інформації про те, скільки триває партія у часі.

**V3** (67 chars, 0 citations, model gemini-3.5-flash-lite)

Надані правила не містять інформації про те, скільки триває партія.

_Hidden plan of V3 (never shown to the user):_ State plainly that the provided rules do not state how long a game lasts, and answer what is missing.

### Wingspan: поясни мені ігрові терміни (`hr_wingspan_08`)

Question: поясни мені ігрові терміни

**V0** (1259 chars, 9 citations, model gemini-3.5-flash-lite)

Цей список знайомить вас із ключовими поняттями та термінами гри.

**Кормушка (birdfeeder)** — пристрій для кидання кубиків їжі, з якого гравці беруть жетони їжі.

**Жетон їжі (food token)** — жетон, що використовується переважно для розігрування карт птахів.

**Планшет гравця (player mat)** — ігрове поле з лівого боку якого показано чотири можливі дії на ваш хід.

**Жетони дій (action cubes)** — ігрові жетони, по одному на кожен хід, які гравці розміщують на планшеті гравця для виконання дій та позначають ними результати на планшеті цілей.

**Бонусні карти (bonus cards)** — карти, які приносять додаткові очки наприкінці гри.

**Карти птахів (bird cards)** — карти унікальних птахів, які можна розігрувати у своєму вольєрі.

**Лоток для птахів (bird tray)** — спеціальне місце, де розміщуються відкриті карти птахів.

**Планшет цілей (goal board)** — планшет із цілями на кінець раунду, який має зелений та синій боки для різних режимів змагання.

**Жетони цілей (goal tiles)** — двосторонні жетони, які розміщуються на планшеті цілей на початку гри.

**Запас яєць (egg supply)** — місце, де зберігаються всі яйця, доступні для гравців.

**Кешувати (Cache)** — дія чи стан, коли жетон їжі розміщується на карті птаха для отримання очок наприкінці гри.

**V1** (1062 chars, 5 citations, model gemini-3.5-flash-lite)

Цей список пояснює ключові терміни та поняття, які зустрічаються в грі.

* **планшет гравця (player mat)** — ігровий простір гравця з різними середовищами існування та слотами для дій.
* **жетони дій (action cubes)** — маркери одного кольору, які гравці використовують для виконання ходів і позначення результатів на цілях.
* **бонусні карти (bonus cards)** — карти, які приносять додаткові бали наприкінці гри за виконання певних умов.
* **карти птахів (bird cards)** — карти унікальних птахів, яких можна залучати до свого заповідника.
* **жетони їжі (food tokens)** — ресурси, необхідні для розіграшу карт птахів.
* **планшет цілей (goal board)** — планшет із цілями раундів, що має зелену та голубу сторони для підрахунку балів.
* **жетони цілей (goal tiles)** — двосторонні жетони, які випадковим чином розміщуються на планшеті цілей для кожного раунду.
* **кормушка (birdfeeder)** — спеціальна вежа з кубиками їжі, з якої гравці беруть жетони їжі.
* **запас яєць (egg supply)** — місце, де зберігаються мармурові мініатюри яєць, які використовуються в грі.

**V2** (1516 chars, 14 citations, model gemini-3.5-flash-lite)

Ось перелік ключових ігрових термінів та їхнє пояснення для новачків.

Планшет гравців (player mat) — це особисте ігрове поле, де ви розміщуєте птахів та виконуєте дії.

Жетони дій (action cubes) — це фішки, які гравці розміщують на планшеті гравця для виконання ходів, а також на планшеті цілей для фіксації результатів.

Бонусні карти (bonus cards) — карти, що дають додаткові очки за виконання певних умов наприкінці гри.

Карти птахів (bird cards) — карти з унікальними птахами, яких ви можете залучити до свого заповідника, сплативши їхню вартість.

Запас (supply) — це загальнодоступні для всіх гравців жетони їжі та яєць.

Лоток для птахів (bird tray) — місце на столі, де лежать відкриті карти птахів, доступні для добору.

Планшет цілей (goal board) — ігрове поле, на якому розміщуються жетони цілей для підрахунку очок наприкінці кожного раунду.

Кормушка (birdfeeder) — спеціальна вежа для кубиків їжі, з якої гравці беруть жетони їжі під час відповідної дії.

Жетони їжі (food tokens) — ресурси, необхідні переважно для розіграшу карт птахів.

Кешувати (Cache) — збирати та зберігати жетони їжі на карті птаха.

Жетон їжі (food token) — окремий жетон, що відповідає іконам на кубиках їжі та використовується як ресурс.

Карта птаха (bird card) — окрема карта із зображенням птаха, його вимогами та властивостями.

Запас яєць (egg supply) — загальний простір, куди повертаються або звідки беруться яйця.

Жетони цілей (goal tiles) — жетони, що визначають завдання раундів і розміщуються на планшеті цілей.

**V3** (818 chars, 7 citations, model gemini-3.5-flash-lite)

Ось список основних ігрових термінів, які вам знадобляться під час гри:

• **Карти птахів (bird cards)** — карти унікальних птахів, які ви збираєте та розігруєте у своєму заповіднику.
• **Жетони їжі (food tokens)** — ресурси, доступні всім гравцям, які переважно використовуються для розігрування карт птахів.
• **Кормушка (birdfeeder)** — спеціальна вежа для кубиків їжі, за допомогою якої гравці отримують жетони їжі.
• **Планшет цілей (goal board)** — ігрове поле, на якому розміщуються цілі раундів для оцінювання досягнень гравців.
• **Кубики дій (action cubes)** — маркери одного кольору, які гравці по черзі розміщують на планшеті для виконання ходів і підрахунку очок.
• **Планшет гравця (player mat)** — особисте ігрове поле гравця, розділене на середовища існування, де розігруються птахи та виконуються дії.

_Hidden plan of V3 (never shown to the user):_ List and explain key game terms from the rulebook in a structured glossary format, starting with setup and turn vocabulary.

### Wingspan 03: cache (`hr_wingspan_03`)

Question: Що таке 'cache' (кешувати) їжу у Wingspan і чи можна цю їжу потім витратити?

**V0** (247 chars, 1 citations, model gemini-3.5-flash-lite)

Кешувати (cache) їжу означає класти жетон їжі (food token) на карту птаха, ніби птах заощаджує їжу на потім. Цю жеребковану їжу не можна витрачати протягом гри. Натомість кожен жетон їжі, збережений на карті птаха наприкінці гри, приносить 1 очко.

**V1** (236 chars, 1 citations, model gemini-3.5-flash-lite)

Кешувати (Cache) означає покласти жетон їжі на карту птаха, ніби зберігаючи його на потім. Такий жетон не можна витратити під час гри. Натомість кожен жетон їжі, збережений у такий спосіб на карті птаха, наприкінці гри приносить 1 очко.

**V2** (206 chars, 1 citations, model gemini-3.5-flash-lite)

Кешувати (cache) їжу означає покласти жетон їжі на карту птаха, щоб птах нібито зберіг її на потім. Заборонено витрачати цю їжу під час гри, а натомість кожен жетон на карті приносить 1 очок наприкінці гри.

**V3** (205 chars, 1 citations, model gemini-3.5-flash-lite)

У грі Wingspan кешувати (cache) їжу означає покласти жетон їжі на карту птаха (птах заощаджує їжу на потім). Цю їжу не можна витрачати, натомість кожен такий жетон на карті приносить 1 очко наприкінці гри.

_Hidden plan of V3 (never shown to the user):_ Explain that caching food means placing a food token on a bird card, state that you cannot spend cached food, and explain that each cached food token is worth 1 point at the end of the game.

<!-- ANALYSIS --><!-- ANALYSIS -->

## Analysis (hand-written from the numbers above; no LLM judge)

- Protocol amendment 1 (experiments/hierarchical_rag.yaml): stage 3 ran through the product path in system mode with the normal context budget (about 8-10k tokens of excerpts per question), V0 = the current system. Layers count inside the V0 context; measured context of V1-V3 is 0.97 of V0 on average (0.92-1.00). The shortfall comes from the longer instruction of V1-V3 (the 16000-token request cap is binding) and from whole chunks being dropped.
- Calls: 103 real LLM calls in total (93 on the answer path including product repair/retry calls, 10 planner calls; 9 planner calls came from the router cache; 0 failed attempts). The 4 variants of a question share the planner result, so retrieval is identical. Answers were not cached.
- Screening by the pre-registered rules: V1 passes; V2 and V3 fail on ONE gold fact (12 vs 13 of 15). The missed facts have cosines 0.654-0.658 against the 0.66 threshold (V2 wingspan_01, V3 wingspan_03), i.e. they are borderline, not clear losses, but the rule is strict, so the BEST variant by the rules is V1. V3 and V2 have the better proxies (fewer unexplained game terms, fewer one-sentence answers); `annotations/hrag_pairs_alt_V3.json` holds the same blind pairs for V3 if the owner prefers to test it (decision for the evaluator/owner, not made here).
- Both Wingspan duration questions: V2 and V3 add the BoardGameGeek playing time (70 minutes) with the label "за даними BoardGameGeek" and never as a citation; V0 and V1 only give the 4 rounds. Munchkin has no BGG match in the library, so its duration question gets the same plain "the rules do not say" in all variants (V2/V3 did not add a "what determines it" part).
- Internal markers: V0 (wingspan_04), V1 (wingspan_09) and V2 (wingspan_02 and wingspan_04) leave a bracket label such as `[wingspan, 4, 5]` or `[BoardGameGeek data]` in the answer text; V3 has none. V0 shows it too, so it is an existing product weakness (strip_internal_refs does not catch every shape).
- V1 munchkin_01 ends with a repeated sentence (the coverage step appended a missing item); V0 munchkin_01 contains a garbled retelling ("значення цього речення ..."); V2/V3 are shorter and cleaner there. These are single-answer observations; the blind pairs decide.
- Proxies are approximations (see definitions above); intent misreading has no automatic proxy.


## Evaluator blind judgement (2026-11-02)
Judge: the evaluator (a different model family from the Gemini generator), reading all 72 answers blind (variants shuffled per question as letters A-D, seed 20261102; key kept outside the repo until after judging). Criteria: answers exactly what was asked, understandable for a newcomer (terms explained through their role, no retold fragments or rulebook jokes), correct per the cited quotes, no junk (internal markers, repetition, odd words). One best and one worst per question; ties allowed.

| variant | best | worst |
|---|---|---|
| V0 current | 3 | 6 |
| V1 contextual chunks | 4 | 1 |
| V2 + game model | 3 | 5 |
| V3 + game model + plan | 7 | 3 |

17 decided questions (hr_munchkin_09 identical in all variants). Reading: V3 is most often best and V0 most often worst; the improvement is real but moderate. Problems present in ALL variants: weak Munchkin terms overview (2-4 terms, key concepts missing), odd words and typos from the generator ('жеребковану', 'награбіжить', 'Карп птахів', 'кормушка'), internal markers left in text ([wingspan, 4, 6], [BoardGameGeek data]), repeated sentences in short answers, Munchkin duration answer without 'the game lasts until someone reaches level 10'. Single judge; a confirmation by the user on a subset would strengthen it.
