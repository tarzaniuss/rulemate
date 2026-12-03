# Answer composition v14 (app-answer-v14)

Direction (Vadym, 2026-10-22): an answer is a REPLY to the asker, not a retyped rulebook. Citations only on sentences that state a rule; framing, transitions and plain-word explanations need none.

## Changed prompt rules (v13 -> v14), `app/backend/rulesapp/qa/generation.py`

- Rule 3 (citations): was 'EVERY factual sentence supported, one citation per step' -> a sentence or group of sentences that states something TAKEN FROM THE RULES needs a citation (one may back a group); introducing/connecting/explaining sentences need none; never cite a passage that does not state what the sentence says.
- Rule 7 (facts): was 'every such sentence must be backed by a citation' -> rules/numbers/conditions need a citation; the model may add own framing, transitions, short term explanations and a closing remark without citation, but no rule, number or exception that the excerpts do not state.
- Rule 8 / 8a (style/format): was 'retell in own words, lead with the direct answer' + 'steps in a numbered list, one per line' -> COMPOSE A REPLY TO THE ASKER: one-sentence direct answer first, order by what the asker needs, grouped steps (not one item per rulebook sentence), natural transitions, drop jokes/asides/remarks about the book, explain unfamiliar terms in the same sentence using only the excerpts.
- Rule 12 (order): was 'keep the source order and numbering, do not reorder' -> document order is for reference only; a rule-prescribed sequence must stay correct and complete, but numbering/item boundaries are not copied.
- SEQUENCE_ADDENDUM (14): was 'EVERY step in the order of the document, one item per step, merge nothing, one citation per step' -> (1) framing sentence, (2) what is needed first, (3) actions grouped in the order the asker does them, (4) how play starts / what to watch out for; keep EVERY fact that matters, not the document's structure; cover the sequence from beginning to end; never one block of text.
- GENERAL_ADDENDUM (7), TERMS_ADDENDUM (16), 10a (same/different language): opening sentence + natural order; term explanation only from the excerpts ('do not guess if they do not say'); terms list: citation per term kept, the explanation may be own plain words.
- COVERAGE_ADDENDUM (15, hidden inventory): now asks to cover the whole span the question asks about. The inventory/repair fact check is unchanged.
- Kept: language rules, term rules (same/different language), refusal rule, verbatim quote rule, no fixed section templates. Versions: app-answer-v14, -v14-term, -v14-terms.

## Checks

- `cite_align.support_scores` / `weak_support`: already judged only sentences that carry a marker (pairs come from `citation_sentences`); now documented and covered by a test. Unmarked sentences are never scored or flagged. No check in qa/ (coverage, langcheck, truncation, origterms) drops or flags uncited sentences of answers (read through; coverage compares inventory facts with the answer text, not sentences with citations).
- `cite_align.align_full`: a citation whose quote has several sentences may now carry markers on up to 5 answer sentences (each >= 0.80 of its best score; before: max 2 sentences, ratio 0.90). Reason: with grouped steps one citation backs a group, and markers appeared on only 2 of ~10 sentences. Short quotes behave as before.
- Content cards (`content/support.py`): rule statements without support are still repaired/dropped. New generic rule `is_framing`: a sentence below the support threshold is NOT judged (so not dropped) if it contains no digit, no game term (a capitalised word inside the sentence, a quoted or bold phrase) and shares fewer than 2 content stems with the citations of its section. Trade-off: a hallucinated claim with no number, no term and no lexical overlap would pass; sentences with numbers, terms or overlap are still judged. One existing test sentence was changed to a rule-like claim with a number for this reason.
- Display-only hyphen cleanup: `qa/hyphen.py` (letter + '-' + whitespace + LOWERCASE letter are joined). New optional API field `Citation.quote_display` (my addition, null when unchanged); `quote` stays raw for verification and highlighting. The UI (AskPanel) shows `quote_display || quote`; the link to the rules still uses `quote`.

## Real runs (gemini-3.5-flash-lite, no cache, via rulesapp.qa.service.ask)

Runs: `runs/2026-10-22_demo_v14_custom` (first v14 draft, kept for the record), `runs/2026-10-22_demo_v14_custom2` (final prompt: Munchkin x2 + Wingspan), `runs/2026-10-22_demo_final_v14_9` (Catan + 4 more ids: 5 of the 9, because of the 20-call cap).

### Munchkin (game 13) - Як почати гру? (v14)

> Грати можуть від трьох до шести осіб, кожен з яких отримує по 10 фішок (монет, жетонів чи ще яких однакових предметів) для підрахунку рівня, а на початку гри кожен герой стає людиною 1-го рівня без класу. 
> 
> Підготовка та старт партії відбуваються так:
> 1. Розділіть усі карти на дві окремі колоди — дверей та скарбів — і ретельно перемішайте кожну з них, після чого роздайте кожному гравцеві по чотири карти з кожної колоди.
> 2. Огляньте отримані вісім карт, і якщо серед них є карти раси, класу чи манатки (карти на столі перед тобою, що вказують твої расу, клас або те, що несеш із собою), ви можете за бажанням викласти їх перед собою.
> 3. Визначте першого гравця кидком кубика чи іншим способом: киньте кубик або посперечайтеся щодо результату.

citations 7, sentences with a marker 4/5, lang_check ok, truncation ok, latency 13.2 s, coverage step {'steps_n': 1, 'repaired': True, 'missing_n': 2, 'inventory_n': 8, 'repair_calls': 1, 'missing_after': 0}


### Munchkin - Як ходити свій хід у грі Манчкін? (v14)

> Щоб зробити свій хід у грі Манчкін, виконуйте дії послідовно фаза за фазою, починаючи з найпершого гравця та рухаючись за часовою стрілкою. Перемагає той, хто першим досягне 10-го рівня. Хід складається з таких етапів:
> 
> На початку ходу ви можете зіграти карти, «вдягнути» чи «зняти» манатки (предмети екіпіровки), помінятися ними з іншими та продати їх за рівні. За правилами швидкої гри на початку можна додати нульову фазу та підслухати під дверима, витягнувши втемну одну карту дверей.
> 
> 1) Виламуй двері. Відкрийте верхню карту з колоди дверей. Якщо це потвора, вам доведеться з нею битися. Якщо це прокляття, воно спрацьовує негайно і скидається у відбій. Якщо витягнуто іншу карту, її можна забрати в руку або одразу зіграти.
> 
> Під час бою порівняйте свою бойову силу (рівень плюс модифікатори від манаток та інших карт) із бойовою силою потвори. Якщо ваша сила вища, ви вбиваєте потвору, отримуєте за це рівень і відповідну кількість скарбів. Якщо сила потвори така сама або більша, ви програєте бій і маєте тікати. Ви можете попросити будь-якого гравця про допомогу в бою, запропонувавши йому хабар або частину майбутніх скарбів, але інші гравці можуть втручатися у бій, підсилюючи потвору чи заважаючи вам. 
> 
> Якщо ви програли і не змогли перемогти навіть із помічником, треба накивати п’ятами, кинувши шестигранний кубик: якщо випало 5 і більше, ви успішно втекли і скидаєте потвору у відбій без жодних скарбів та рівнів. Якщо випало менше, потвора спіймає вас і зробить те, що написано на її карті (наприклад, позбавить манаток чи рівня або навіть вб'є).
> 
> 4) Роздача слонів. Наприкінці ходу перевірте кількість карт у своїй руці: якщо їх більше п’яти, зайві треба зіграти або віддати гравцеві з найнижчим рівнем (або скинути, якщо найнижчий рівень у вас). Після цього право ходу переходить до наступного гравця зліва.

citations 8, sentences with a marker 14/19, lang_check ok, truncation ok, latency 9.0 s, coverage step {'skipped': 'no_room', 'steps_n': 0, 'repaired': False, 'missing_n': 4, 'inventory_n': 18}


### Wingspan - Як почати гру? (v14)

> Щоб розпочати гру, спершу підготуйте загальні компоненти, а потім налаштуйтеся для кожного гравця.
> 
> Загальна підготовка:
> 1. Перемішайте карти птахів (bird cards) у колоду, викладіть її біля лотка для птахів (bird tray) та розмістіть на лотку 3 відкриті карти птахів.
> 2. Складіть усі жетони їжі та яєць у запас (supply).
> 3. Киньте кубики їжі в кормушку (birdfeeder dice tower).
> 4. Виберіть сторону планшета цілей (goal board) та покладіть його на стіл.
> 5. Перемішайте жетони цілей (goal tiles) і покладіть по одному випадковому жетону (робочою стороною догори) на чотири порожні місця планшета цілей, а решту поверніть у коробку.
> 6. Перемішайте бонусні карти (bonus cards) в колоду та покладіть на стіл.
> 
> Підготовка гравців:
> 1. Кожен гравець отримує планшет гравця (player mat), 8 жетонів дій (action cubes) одного кольору, 2 випадкові бонусні карти, 5 випадкових карт птахів та 5 жетонів їжі (food tokens) (по 1 кожного типу).
> 2. Залиште собі до 5 карт птахів, а решту скиньте; за кожну карту птаха, яку ви залишаєте, необхідно скинути 1 жетон їжі.
> 3. Виберіть 1 бонусну карту, а іншу скиньте.
> 4. Випадково оберіть першого гравця та передайте йому жетон першого гравця (first player token).

citations 2, sentences with a marker 7/13, lang_check ok, truncation ok, latency 6.8 s, coverage step {'steps_n': 9, 'repaired': False, 'missing_n': 0, 'inventory_n': 10}


### Catan - хто і в якому порядку розставляє перші поселення та дороги (v14)

> Щоб почати гру, після створення карти перейдіть до фази розстановки (set-up phase), яка складається з двох раундів розкладання перших поселень (settlements) та дорог (roads). Кожен гравець бере свій колір і отримує 5 поселень, 4 міста та 15 доріг.
> 
> У першому раунді кожен кидає обидва кубики, і гравець з найбільшим результатом стає початковим гравцем. 
> 1. Початковий гравець розміщує поселення на будь-якому вільному перетині (intersection), а потім ставить дорогу на прилеглу до нього путь.
> 2. Решта гравців роблять те саме за годинниковою стрілкою: кожен виставляє одне поселення й одну прилеглу дорогу, пам'ятаючи про правило відстані (Distance Rule), яке забороняє будувати поселення занадто близько одне до одного.
> 
> У другому раунді порядок змінюється: починає гравець, який ходив останнім у першому раунді.
> 3. Цей гравець будує своє друге поселення та прилеглу до нього дорогу (вона може не сполучатися з першим поселенням, але має приєднуватися саме до другого поселення).
> 4. Решта гравців продовжують будувати друге поселення та дорогу проти годинникової стрілки, тож гравець, який починав перший раунд, ставить своє друге поселення останнім.
> 5. Одразу після побудови другого поселення кожен гравець бере карти ресурсів (resource cards) з усіх сусідніх гексів місцевості (terrain hexes).
> 
> Гра розпочинається з того, що початковий гравець (який ставив друге поселення останнім) робить перший хід і кидає обидва кубики для виробництва ресурсів (resource production).

citations 3, sentences with a marker 8/10, lang_check ok, truncation ok, latency 18.2 s, coverage step {'steps_n': 9, 'rejected': 'unparsable', 'repaired': False, 'missing_n': 5, 'inventory_n': 9, 'repair_calls': 1}


## Before / after

Munchkin 'Як почати гру?' BEFORE (user screenshot, v13, text not saved): a numbered list retyping the rulebook, 'Грати можуть від трьох до шести осіб' as step 1, unexplained terms, no introduction, one citation per sentence. First v14 draft (before the final prompt tweak):

> Щоб розпочати гру, підготуйте все необхідне та створіть своїх перших персонажів. У грі можуть брати участь від трьох до шести осіб, і кожному знадобиться по 10 фішок (це можуть бути монети, жетони чи інші однакові предмети) для підрахунку рівнів. 
> 
> Підготовка та початок гри виглядають так:
> 
> 1. Розділіть усі карти на дві колоди — дверей та скарбів — і окремо перемішайте кожну з них.
> 2. Роздайте кожному гравцеві по чотири карти з кожної колоди.
> 3. Визначте, хто ходитиме першим: киньте кубик, посперечайтеся про результат, значення цього речення, і чи значення те, що тут нібито не вистачає одного слова.
> 4. Створіть персонажа: кожен починає гру людиною 1-го рівня без класу. Перегляньте вісім карт, отримані при роздачі. Якщо у тебе є карти раси чи класу, можеш за бажанням зіграти по одній кожного виду, виклавши їх перед собою. Якщо у тебе є манатки, також можеш їх зіграти (карти на столі перед тобою вказують твої расу, клас і манатки, що ти несеш з собою).

Wingspan 'Як почати гру?' BEFORE (v12, runs/2026-10-20_demo_final_v12_extra, qx_wingspan_start): groups 'Глобальна підготовка' / 'Підготовка гравців' with items 1-6 and А-Г, one item per rulebook step (the rulebook numbering copied). v14 keeps the grouping (a strict setup sequence) but opens with a framing sentence.

Catan BEFORE (v12, runs/2026-10-20_demo_langfix_d, qx_catan_start, a shorter wording of the question): 4 items 'Підготуйтеся до розстановки / Перший раунд / Другий раунд / Отримання ресурсів'.

## All 5 ids of final_v14_9

- qd_catan_02: citations 3, lang_check ok, truncation ok, latency 18.2 s, coverage {'steps_n': 9, 'rejected': 'unparsable', 'repaired': False, 'missing_n': 5, 'inventory_n': 9, 'repair_calls': 1}
- qd_dominion_01: citations 4, lang_check ok, truncation ok, latency 3.6 s, coverage {'steps_n': 0, 'repaired': False, 'missing_n': 0, 'inventory_n': 4}
- qd_pandemic_02: citations 8, lang_check ok, truncation ok, latency 16.0 s, coverage {'steps_n': 19, 'repaired': True, 'missing_n': 1, 'inventory_n': 18, 'repair_calls': 1, 'missing_after': 0}
- qd_wingspan_02: citations 10, lang_check ok, truncation ok, latency 10.3 s, coverage {'steps_n': 9, 'repaired': True, 'missing_n': 6, 'inventory_n': 9, 'repair_calls': 1, 'missing_after': 0}
- qd_arknova_01: citations 4, lang_check ok, truncation ok, latency 6.9 s, coverage {'steps_n': 0, 'repaired': False, 'missing_n': 0, 'inventory_n': 10}

Blind pairs: `annotations/final_v14_pairs.json` (v12 vs v14, random fixed order, seed 14); mapping only in `annotations/final_v14_key.json` (not committed).

## Known issues

- Munchkin's rulebook contains jokes; the first draft copied one verbatim ('посперечайтеся про результат, значення цього речення...'). The final answer drops that joke but still says 'киньте кубик або посперечайтеся щодо результату'.
- 'раси', 'класу' stay unexplained when the excerpts do not define them; 'манатки' is explained.
- Some rule sentences stay without a marker (similarity threshold): Wingspan 'Складіть усі жетони...', 'Виберіть 1 бонусну карту...', 'Випадково оберіть першого гравця...'; Munchkin turn 'Після цього право ходу...'. The citation exists in the list but is not attached to that sentence.
- Munchkin turn: the model copies the rulebook's own '1)' ... '4)' numbering and the heading 'Роздача слонів'; phases 2-3 are not named. Catan: the repair call was rejected as unparsable, 5 inventory items stay missing (the first answer stands).
- origterms outcome is not stored in the demo runner's results.jsonl, so it is not listed here (the answers contain no invented originals on reading).
