# Фінальний прогін v10: до і після (36 питань)

Усі числа зчитано скриптом з файлів прогонів (`annotations/final_v10_metrics.json`, який побудовано з `results.jsonl`). Нічого не введено вручну.

**Після:** `runs/2026-10-20_demo_final_v10/` (`python scripts/system_demo_run.py --label final_v10 --model gemini-3.5-flash-lite`), 36/36, помилок 0. Модель: gemini-3.5-flash-lite (36 з 36, fallback 0). 6 відповідей взято з кешу `runs/2026-10-19_demo_cov_on` (той самий промпт app-answer-v10+cov1 і той самий контекст), у них затримка 0 с.

**Базова версія («до»):** для 27 з 36 питань немає жодного прогону з моделлю gemini-3.5-flash-lite на всіх 36. Беремо для кожного питання останній gemini-3.5-flash-lite прогін, який його містить: спершу `runs/2026-10-19_demo_after_cap16k` (промпт app-answer-v9), потім `runs/2026-10-19_demo_cmp_flash` (app-answer-v8). Покрито 9 питань. Для 27 питань «до» немає. `runs/2026-10-18_two_stage_ab` (gpt-oss-120b, 20 питань) не використано, бо інша модель.

## Підсумки

| набір | n | затримка сумарно, с | середня, с | токени (разом) | середня довжина, симв. | цитати | частка перевірених | відмови | факти в контексті моделі | крок покриття: виправлено / викликів | з кешу | модель |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| після, усі 36 | 36 | 837.2 | 23.3 | 435345 (403508 + 31837) | 430 | 96 | 1.00 | 2 | 97/100 | 6 / 7 | 6 | gemini-3.5-flash-lite |
| після, 9 спільних з «до» | 9 | 114.5 | 12.7 | 170545 (149666 + 20879) | 991 | 41 | 1.00 | 0 | 35/35 | 5 / 6 | 6 | gemini-3.5-flash-lite |
| до, 9 спільних | 9 | 40.5 | 4.5 | 73935 (67282 + 6653) | 648 | 29 | 1.00 | 0 | 35/35 | 0 / 0 | 0 | gemini-3.5-flash-lite |

Факти еталону: «факти в контексті моделі» = сума n_in_model / сума n_facts за питаннями з еталонними фактами (поле `coverage` у прогоні). Кеш: 6 відповідей після взято з runs/2026-10-19_demo_cov_on (у журналі цього прогону 0,0 с). У таблицях затримка і токени таких рядків — збережені значення з оригінального прогону, тому суми включають їх; це не нові виклики моделі.

## По питаннях

| id | гра | затримка до / після, с | токени до / після | довжина до / після, симв. | цитати до / після | факти до / після | відмова до / після | крок покриття до / після | модель до / після | джерело «до» |
|---|---|---|---|---|---|---|---|---|---|---|---|
| qd_catan_01 | Catan | — / 16.8 | — / 10794 | — / 90 | — / 0 | — / - | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_catan_02 | Catan | 7.9 / 16.8 (з кешу, збережена затримка оригіналу) | 10148 / 26040 | 515 / 1768 | 4 / 13 | 4/4 / 4/4 | ні / ні | ні / так | gemini-3.5-flash-lite / gemini-3.5-flash-lite | 2026-10-19_demo_after_cap16k |
| qd_catan_03 | Catan | — / 13.8 | — / 10252 | — / 274 | — / 2 | — / 2/2 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_catan_04 | Catan | — / 23.5 | — / 10225 | — / 220 | — / 1 | — / 3/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_catan_05 | Catan | — / 28.5 | — / 10615 | — / 312 | — / 1 | — / 3/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_catan_06 | Catan | — / 12.6 | — / 8489 | — / 86 | — / 2 | — / 2/2 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_dominion_01 | Dominion | 7.9 / 15.5 | 4910 / 10698 | 667 / 450 | 4 / 3 | 4/4 / 4/4 | ні / ні | ні / ні | gemini-3.5-flash-lite / gemini-3.5-flash-lite | 2026-10-19_demo_cmp_flash |
| qd_dominion_02 | Dominion | 2.1 / 5.7 (з кешу, збережена затримка оригіналу) | 9901 / 21870 | 370 / 669 | 1 / 2 | 4/4 / 4/4 | ні / ні | ні / так | gemini-3.5-flash-lite / gemini-3.5-flash-lite | 2026-10-19_demo_after_cap16k |
| qd_dominion_03 | Dominion | — / 13.3 | — / 10121 | — / 232 | — / 2 | — / 3/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_dominion_04 | Dominion | — / 11.9 | — / 10054 | — / 43 | — / 1 | — / 2/2 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_dominion_05 | Dominion | — / 99.2 | — / 10483 | — / 200 | — / 2 | — / 3/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_dominion_06 | Dominion | — / 18.0 | — / 11781 | — / 326 | — / 2 | — / 4/4 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_pandemic_01 | Pandemic | — / 16.5 | — / 7394 | — / 83 | — / 0 | — / - | — / так | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_pandemic_02 | Pandemic | 5.2 / 18.1 (з кешу, збережена затримка оригіналу) | 8858 / 22892 | 1520 / 1613 | 5 / 6 | 4/4 / 4/4 | ні / ні | ні / ні | gemini-3.5-flash-lite / gemini-3.5-flash-lite | 2026-10-19_demo_after_cap16k |
| qd_pandemic_03 | Pandemic | 4.6 / 21.4 | 4883 / 8658 | 846 / 992 | 3 / 2 | 4/4 / 4/4 | ні / ні | ні / ні | gemini-3.5-flash-lite / gemini-3.5-flash-lite | 2026-10-19_demo_cmp_flash |
| qd_pandemic_04 | Pandemic | — / 12.3 | — / 7039 | — / 128 | — / 2 | — / 3/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_pandemic_05 | Pandemic | — / 25.2 | — / 17086 | — / 724 | — / 10 | — / 3/3 | — / ні | — / так | — / gemini-3.5-flash-lite | немає «до» |
| qd_pandemic_06 | Pandemic | — / 17.6 | — / 11091 | — / 177 | — / 2 | — / 3/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_carcassonne_01 | Carcassonne | — / 14.2 | — / 5644 | — / 175 | — / 2 | — / 3/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_carcassonne_02 | Carcassonne | — / 25.9 | — / 7476 | — / 1092 | — / 9 | — / 4/4 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_carcassonne_03 | Carcassonne | — / 51.7 | — / 5739 | — / 134 | — / 1 | — / - | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_carcassonne_04 | Carcassonne | — / 23.0 | — / 5375 | — / 288 | — / 1 | — / 2/2 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_carcassonne_05 | Carcassonne | — / 15.8 | — / 5505 | — / 252 | — / 2 | — / 2/2 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_carcassonne_06 | Carcassonne | — / 53.8 | — / 7975 | — / 101 | — / 1 | — / 0/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_wingspan_01 | Wingspan | — / 18.6 | — / 10888 | — / 120 | — / 2 | — / 3/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_wingspan_02 | Wingspan | 2.5 / 10.0 (з кешу, збережена затримка оригіналу) | 9917 / 23786 | 412 / 1448 | 3 / 2 | 4/4 / 4/4 | ні / ні | ні / так | gemini-3.5-flash-lite / gemini-3.5-flash-lite | 2026-10-19_demo_after_cap16k |
| qd_wingspan_03 | Wingspan | — / 19.0 | — / 12049 | — / 223 | — / 2 | — / 3/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_wingspan_04 | Wingspan | — / 16.8 | — / 11692 | — / 130 | — / 1 | — / 2/2 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_wingspan_05 | Wingspan | — / 21.0 | — / 11983 | — / 267 | — / 1 | — / 3/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_wingspan_06 | Wingspan | — / 63.0 | — / 11767 | — / 203 | — / 2 | — / 3/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_arknova_01 | Ark Nova | 3.4 / 3.4 (з кешу, збережена затримка оригіналу) | 10935 / 22110 | 673 / 293 | 3 / 2 | 4/4 / 4/4 | ні / ні | ні / так | gemini-3.5-flash-lite / gemini-3.5-flash-lite | 2026-10-19_demo_after_cap16k |
| qd_arknova_02 | Ark Nova | 3.5 / 8.0 (з кешу, збережена затримка оригіналу) | 10090 / 22883 | 438 / 1335 | 3 / 7 | 4/4 / 4/4 | ні / ні | ні / так | gemini-3.5-flash-lite / gemini-3.5-flash-lite | 2026-10-19_demo_after_cap16k |
| qd_arknova_03 | Ark Nova | — / 62.1 | — / 11171 | — / 358 | — / 2 | — / 3/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_arknova_04 | Ark Nova | — / 10.2 | — / 11369 | — / 224 | — / 2 | — / 3/3 | — / ні | — / ні | — / gemini-3.5-flash-lite | немає «до» |
| qd_arknova_05 | Ark Nova | 3.4 / 15.6 | 4293 / 11608 | 387 / 352 | 3 / 4 | 3/3 / 3/3 | ні / ні | ні / ні | gemini-3.5-flash-lite / gemini-3.5-flash-lite | 2026-10-19_demo_cmp_flash |
| qd_arknova_06 | Ark Nova | — / 18.6 | — / 10743 | — / 84 | — / 0 | — / - | — / так | — / ні | — / gemini-3.5-flash-lite | немає «до» |

Примітки: «—» — немає даних; «-» — у питанні немає еталонних фактів (n_facts=0) або не розраховано. Відмова «да» / «ні» у колонці «до» — з того самого прогону.

## Ідентифікатор сліпого аркуша

Сліпий аркуш: `annotations/final_v10_review.md` (9 питань, відповіді A/B у випадковому порядку). Ключ: `annotations/final_v10_review_key.json`. Обидва в .gitignore, в репозиторій не йдуть.

Відсутні «до» (27 питань): qd_catan_01, qd_catan_03, qd_catan_04, qd_catan_05, qd_catan_06, qd_dominion_03, qd_dominion_04, qd_dominion_05, qd_dominion_06, qd_pandemic_01, qd_pandemic_04, qd_pandemic_05, qd_pandemic_06, qd_carcassonne_01, qd_carcassonne_02, qd_carcassonne_03, qd_carcassonne_04, qd_carcassonne_05, qd_carcassonne_06, qd_wingspan_01, qd_wingspan_03, qd_wingspan_04, qd_wingspan_05, qd_wingspan_06, qd_arknova_03, qd_arknova_04, qd_arknova_06
