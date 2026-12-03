# Glossary v4 (prototype, outside the product)

Date 2026-10-21. Config and criteria (fixed before the run): `experiments\glossary_v4.yaml`. Script: `scripts/glossary_v4.py`. Only the BASE document of each game is used.

Generic filter: tau = 0.257 (generic iff the term occurs in >= tau of the other games' rulebooks); chosen as the accuracy-maximising cut on 27 labelled rows, accuracy 1.000, equally good interval [0.257, 0.257].
Support threshold = 0.612 (95th percentile of 20 negative pairs; negative median 0.465; positive pairs median 0.674, 5th percentile 0.610).

## Stage counts

| game | chunks | raw candidates | after generic+nested filters | with passage | LLM items | first-pass failures | accepted |
|---|---|---|---|---|---|---|---|
| Wingspan | 25 | 333 | 147 | 147 | 6 | 2 | 4 |

## Drop reasons (all reasons per dropped item, after the repair retry)

| game | reasons |
|---|---|
| Wingspan | {"llm_declined_not_game_term": 2} |

Candidate-stage drops (no LLM):

- Wingspan: {'contains_game_title': 2, 'generic': 152, 'nested_in_longer_candidate': 32}; no passage containing the term: 0

## Sources of candidates

| game | raw by source | after filters by source | accepted (any source) |
|---|---|---|---|
| Wingspan | {'emphasis': 17, 'capitalised': 6, 'ngram': 327} | {'capitalised': 4, 'emphasis': 9, 'ngram': 146} | {'ngram': 4, 'capitalised': 1} |

## LLM usage

Real (non-cached) calls: 13 (cap 120).

| stage | calls | prompt tokens | completion tokens | mean latency s |
|---|---|---|---|---|
| gen | 12 real / 12 total | 41798 | 18031 | 32.4 |
| repair | 1 real / 1 total | 1103 | 138 | 0.7 |

## Judge sample (other family, automatic) and criteria

| game | accepted | judged | correct | partial | incorrect | generic | language errors |
|---|---|---|---|---|---|---|---|
| Wingspan | 4 | None | 0 | 0 | 0 | 0 | None |

## Wingspan: accepted terms (4)

| term | ukrainian name | definition | quote | page | support | source |
|---|---|---|---|---|---|---|
| action cube | кубик дії | Це ігровий елемент, який гравці розміщують на полі цілей, щоб позначити свої набрані очки. | To indicate the points you score from that goal, each player must place an action cube on the goal board (even if you score 0 points). | 11 | 0.7024 | ngram |
| Appendix | додаток | Це частина правил гри, де можна знайти детальну інформацію про кожну ціль. | For details on each goal, see appendix. | 11 | 0.6737 | capitalised,ngram |
| food tokens | жетони їжі | Це ресурси, які гравці використовують для розігрування карток птахів. | Food is primarily used to play bird cards. | 7 | 0.7224 | ngram |
| habitat | середовище існування | Це три ігрові зони на планшеті гравця, куди викладаються картки птахів: ліс, луки та водно-болотні угіддя. | The three habitats are: forest, grassland, wetland | 6 | 0.6243 | ngram |

### Wingspan: dropped items

| term | reasons | definition (if any) |
|---|---|---|
| bird | llm_declined_not_game_term |  |
| bird cards | llm_declined_not_game_term |  |


## Статус: зупинено рішенням (2026-10-21)

Прототип зупинено на етапі першої гри (Wingspan). Підсумок цієї неповної спроби: із 147 кандидатів прийнято 4 терміни (ціль >= 12), серед них щонайменше одне неправильне пояснення («action cube»: модель взяла не той уривок) і один не-термін («Appendix»); справжні терміни («bird», «bird cards») модель відхилила як «не термін гри». Незалежної оцінки й інших ігор не отримано.

Причина (зауваження Вадима): у правилах настільних ігор терміни здебільшого **не визначаються окремо**, а лише вживаються в тексті. Автоматичного джерела «термін -> визначення» для більшості ігор немає, тому будь-який кешований глосарій змушений домислювати пояснення (це підтверджують спроби v1-v3 і ця v4). Рішення: окремий глосарій не робимо (DECISIONS 30 лишається в силі); пояснення термінів у відповідях будуємо на вимогу з уривків, де термін вживається, з перевіркою змісту (`support`) для кожного пояснення.
