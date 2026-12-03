# Term questions smoke (real Gemini)

Date: 2026-10-11. Script: scripts/term_questions_smoke.py. 'before' = plain dense retrieval of the same question (2500-token budget), 'after' = what the term mode actually sent to the model.

## Ark Nova: "що таке маркер привабливості"
### Q: що таке маркер привабливості
- mode: term; refusal: False; model: gemini-3.5-flash-lite; time: 1.4s (retrieval 1.307s, generation 0.016s); tokens: 3364+198
- fragments before: 8 (pages [4, 8, 10, 15, 17, 18, 19]); after: 9 (pages [2, 6, 10, 15, 16, 17, 18])
- search queries: ['що таке маркер привабливості', 'attraction marker', 'attraction marker meaning definition how it works', 'attraction token', 'attraction token meaning definition how it works', 'attraction cube', 'attraction cube meaning definition how it works']
- terms saved: [{'original': 'counter on the Appeal track', 'translation': 'лічильник привабливості'}]
- answer:

> Згідно з правилами гри Ark Nova, у наданих витягах немає чіткого визначення терміна «маркер привабливості», проте згадується лічильник привабливості (appeal track), на якому переміщується фішка чи лічильник (counter on the Appeal track) у міру зростання чи зменшення привабливості зоопарку.

- citations: p.17 (ok); p.15 (ok)

## Ark Nova: "коли гра закінчується" -> "що таке маркер привабливості"
### Q: коли гра закінчується
- mode: None; refusal: False; model: gemini-3.5-flash-lite; time: 0.3s (retrieval 0.262s, generation 0.011s); tokens: 3291+162
- fragments before: 10 (pages [2, 3, 5, 6, 17, 18, 19]); after: 10 (pages [2, 3, 5, 6, 17, 18, 19])
- search queries: None
- terms saved: [{'original': 'Appeal counter', 'translation': 'лічильник привабливості'}, {'original': 'Conservation counter', 'translation': 'лічильник природоохоронних балів'}]
- answer:

> Гра закінчується, коли лічильник привабливості (Appeal counter) і лічильник природоохоронних балів (Conservation counter) опиняються в одній зоні підрахунку або перетинають одне одного.

- citations: p.18 (ok)

### Q: що таке маркер привабливості
- mode: term; refusal: False; model: gemini-3.5-flash-lite; time: 10.0s (retrieval 1.76s, generation 8.258s); tokens: 3443+229
- fragments before: 8 (pages [4, 8, 10, 15, 17, 18, 19]); after: 8 (pages [4, 8, 10, 15, 17, 18])
- search queries: ['що таке маркер привабливості', 'counter on the Appeal track', 'counter on the Appeal track meaning definition how it works', 'Appeal counter', 'Appeal counter meaning definition how it works', 'attraction marker', 'attraction marker meaning definition how it works', 'attraction token', 'attraction token meaning definition how it works', 'attraction cube', 'attraction cube meaning definition how it works']
- terms saved: [{'original': 'counter on the Appeal track', 'translation': 'маркер привабливості'}]
- answer:

> У правилах немає формального визначення, але вони показують, що маркер привабливості (counter on the Appeal track) використовується для відстеження привабливості вашого зоопарку та визначає кількість грошей, яку ви отримуєте під час перерви.

- citations: p.4 (ok); p.17 (ok); p.18 (ok)

## Game of Thrones HBO: "що таке жетон влади"
### Q: що таке жетон влади
- mode: term; refusal: False; model: gemini-3.5-flash-lite; time: 1.1s (retrieval 1.02s, generation 0.023s); tokens: 4010+314
- fragments before: 13 (pages [2, 3, 5, 8, 9, 11, 12, 13, 14, 16]); after: 13 (pages [3, 6, 9, 10, 11, 12, 13, 14, 16])
- search queries: ['що таке жетон влади', 'power token', 'power token meaning definition how it works', 'power marker', 'power marker meaning definition how it works', 'power counter', 'power counter meaning definition how it works']
- terms saved: [{'original': 'power counters', 'translation': 'жетони влади'}, {'original': 'House banner', 'translation': 'прапор дому'}]
- answer:

> Згідно з правилами базової гри Game of Thrones, жетони влади (power counters) відстежують кількість влади, яку здобув кожен же гравець, причому кожен жетон дорівнює одній одиниці влади. Гравці зберігають здобуті жетони влади на своєму прапорі дому (House banner) або на персонажах у грі, а перемагає той, хто першим назбирає 15 жетонів влади.

- citations: p.3 (ok); p.3 (ok); p.11 (ok)

## Catan: "що таке розбійник"
### Q: що таке розбійник
- mode: term; refusal: False; model: gemini-3.5-flash-lite; time: 1.0s (retrieval 0.966s, generation 0.017s); tokens: 3644+278
- fragments before: 10 (pages [2, 3, 5, 7, 8, 11, 12, 15]); after: 10 (pages [2, 3, 5, 7, 8, 11, 12, 15])
- search queries: ['що таке розбійник', 'bandit', 'bandit meaning definition how it works', 'robber', 'robber meaning definition how it works', 'thug', 'thug meaning definition how it works']
- terms saved: [{'original': 'robber', 'translation': 'розбійник'}, {'original': 'desert', 'translation': 'пустеля'}, {'original': 'Knight', 'translation': 'лицар'}, {'original': 'terrain hex', 'translation': 'гекс місцевості'}]
- answer:

> Розбійник (robber) — це фігурка, яка на початку гри розміщується в пустелі (desert), а також переміщується під час гри після викидання «7» на кубиках або розігрування карти лицаря (knight card). Коли розбійник стоїть на гексах місцевості (terrain hex), він блокує їхнє виробництво ресурсів для сусідніх поселень і міст.

- citations: p.11 (ok); p.11 (ok); p.11 (ok)

## Wingspan: "що таке яйце-бонус"
### Q: що таке яйце-бонус
- mode: term; refusal: False; model: gemini-3.5-flash-lite; time: 1.2s (retrieval 1.144s, generation 0.012s); tokens: 4073+280
- fragments before: 11 (pages [1, 2, 3, 4, 5, 8, 9]); after: 10 (pages [1, 2, 3, 4, 5, 7, 8, 9])
- search queries: ['що таке яйце-бонус', 'egg bonus', 'egg bonus meaning definition how it works', 'egg token', 'egg token meaning definition how it works', 'egg marker', 'egg marker meaning definition how it works']
- terms saved: [{'original': 'food token', 'translation': 'жетон їжі'}]
- answer:

> Згідно з правилами бази (Wingspan), на планшеті гравця в рядукладення яєць (lay eggs) деякі комірки містять бонусне перетворення їжі на яйце (food-to-egg bonus conversion), яке дозволяє сплатити максимум 1 жетон їжі (food token), щоб покласти додаткове яйце. Крім того, в додатку (Wingspan Appendix) згадується бонус пов'язаний з яйцями (nest/egg-related bonuses), який дозволяє підраховувати птахів із певним типом гнізда або із закладеними яйцями.

- citations: p.8 (ok); p.5 (ok)
