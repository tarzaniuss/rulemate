# Вибіркова перевірка розмітки (H7, частина 1)

Для кожного пункту постав ✅ (правильно) або ❌ і коротко напиши, що не так. ~15 хв.
**Виконано Вадимом 09.10.2026: 6/6 ✅** (дрібні зауваження — у коментарях нижче). Пункти вибрано випадково (seed 20261007, `scripts/make_spotcheck.py`). Частина 2 (типи блоків і зв'язки) — пізніше.

## 1. Розмітка сторінки `catan-seafarers_p8`

Відкрий картинку `annotations/parsing/png/catan-seafarers_p8.png` (рамки з номерами блоків).
Перевір: чи правильно знайдені заголовки та їхні рівні, чи врізки/підписи відокремлені від тексту.

Заголовки: 'SCENARIO 1: HEADING FOR NEW SHORES' (рівень 1); '2. Preparation' (рівень 2); '3. Additional Rules' (рівень 2); '1. Components' (рівень 2); 'Set-up Phase' (рівень 3); 'Pirate / Robber' (рівень 3)

Врізки/підписи: 

Оцінка: ✅  Коментар: правильно. Дрібне: рядок «Remember:» можна було б позначити як врізку (у розмітці врізок немає).

## 2. Розмітка сторінки `catan_p6`

Відкрий картинку `annotations/parsing/png/catan_p6.png` (рамки з номерами блоків).
Перевір: чи правильно знайдені заголовки та їхні рівні, чи врізки/підписи відокремлені від тексту.

Заголовки: 'Almanac' (рівень 1); 'B' (рівень 2); 'Build (Building)' (рівень 3); 'Coast' (рівень 3); 'Building Costs Cards' (рівень 3); 'C' (рівень 2)

Врізки/підписи: 'Illustration E'

Оцінка: ✅  Коментар: правильно. Дрібне: «Example:» / «Hint:» можна було б позначити як врізки.

## 3. Питання гравця з BoardGameGeek `bgg_wingspan_04` (cross_ref)

**Питання:** Can a bird power steal food that another player has cached on their birds?

**Еталонна відповідь:** No. Steal powers take food from another player's supply; a player's supply is the tokens next to the player mat, while food cached on a bird card stays on the card, cannot be spent and is not taken from a bird card, so it cannot be stolen.

**Докази:**
> «WHEN ACTIVATED: Steal 1 from another player’s supply and add it to your own supply.» — `wingspan-european-expansion`, с. 4
> «You cannot spend that food token; instead, it’s worth 1 VP at end of game.» — `wingspan`, с. 10
> «You must have the food in your personal supply; you cannot take it from a bird card.» — `wingspan-appendix`, с. 10
> «Gain a food token matching the icon on the die and place it next to your player mat. Your food tokens are public information.» — `wingspan`, с. 7

Джерело: https://boardgamegeek.com/thread/3634480

Перевір: чи відповідь правильна за правилами і чи цитата її підтверджує; чи тип питання правильний.

Оцінка: ✅  Коментар: 

## 4. Питання гравця з BoardGameGeek `bgg_carcassonne_05` (unanswerable)

**Питання:** On the river, what does the "no U-turn" rule actually mean?

**Еталонна відповідь:** The base rulebook only says the twelve River tiles are explained in the supplementary rules, which are not part of the provided documents, so the U-turn rule is not covered.

**Докази:**
> (доказів немає — питання без відповіді в правилах)

Джерело: https://boardgamegeek.com/thread/2823462

Перевір: чи відповідь правильна за правилами і чи цитата її підтверджує; чи тип питання правильний.

Оцінка: ✅  Коментар: 

## 5. Питання, складене агентом `ag_wingspan_07` (expansion)

**Питання:** I've got a Coal Tit and a Grey Heron in my aviary. Do they count for my Photographer bonus card? I don't see 'coal' or 'grey' in the colour list.

**Еталонна відповідь:** Yes. The European Expansion adds the words coal, grey and honey to the Photographer bonus, so both birds count (each bird counts only once even if its name has several colours).

**Докази:**
> «Count the birds you have played that have one of the following words in their name. Each bird counts just once, even if it has multiple colors in its name.» — `wingspan-appendix`, с. 4
> «Several bonus cards from the original game now include these terms from new birds:» — `wingspan-european-expansion`, с. 2
> «Photographer (birds with colors in their names): coal, grey, honey» — `wingspan-european-expansion`, с. 2

Перевір: чи відповідь правильна за правилами і чи цитата її підтверджує; чи тип питання правильний.

Оцінка: ✅  Коментар: 

## 6. Питання, складене агентом `ag_catan_05` (cross_ref)

**Питання:** I've already put all 5 of my settlements on the board and I want another one. Is that possible?

**Еталонна відповідь:** Not directly: you only have 5 settlement pieces. You must first upgrade one of your settlements to a city, which returns that settlement piece to your supply, and then you can build another settlement with it.

**Докази:**
> «You cannot build more pieces than what is available in your pool—a maximum of 5 settlements, 4 cities, and 15 roads.» — `catan`, с. 4
> «Note: If you have built all 5 of your settlements, you must upgrade 1 of your settlements to a city before you can build another settlement. You will then have the settlement in your supply, so you can build another settlement.» — `catan`, с. 12
> «When you upgrade a settlement to a city, put the settlement (house) piece back in your supply and replace it with a city piece (church).» — `catan`, с. 5

Перевір: чи відповідь правильна за правилами і чи цитата її підтверджує; чи тип питання правильний.

Оцінка: ✅  Коментар: відповідь і цитати правильні; тип cross_ref трохи натягнутий (по суті правило про ліміт фішок і заміну поселення на місто).
