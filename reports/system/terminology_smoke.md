# Terminology smoke (prompt app-answer-v2), real LLM, 11.10.2026

Script: ad-hoc (service.ask on the live DB, gemini-3.5-flash-lite). Prompt tokens 3315-3769 + completion cap 1600 (<= 6000).

| Game | Question | Answer (as is) | Original in parentheses | Consistent |
|---|---|---|---|---|
| Game of Thrones HBO | що таке жетон влади | Згідно з правилами базової гри Game of Thrones, жетон влади (power counter) показує, скільки влади набрав кожен гравець, причому кожен жетон дорівнює одній одиниці влади. | yes | yes ("одиниця влади" = unit of power, not the component) |
| Game of Thrones HBO | скільки очок влади потрібно для перемоги | Для перемоги потрібно набрати 15 жетонів влади (power counter). | yes | yes (same "жетон влади") |
| Catan | що таке розбійник? | Згідно з базовою грою Catan, розбійник (robber) — це фігурка, яка на початку гри розташовується в пустелі та перешкоджає виробництву ресурсів на тому гексагоні (terrain hex), на який його пересувають. Пересунути розбійника можна лише тоді, коли випадає число «7» або коли гравець розігрує карту розвитку (development card) лицаря (Knight). У розширенні Catan Seafarers розбійник діє спільно з піратом (pirate) у відповідних сценаріях. | yes (robber, terrain hex, development card, pirate; Knight kept as card name) | yes |

Quotes stayed verbatim in English. Minor: answer 2 says "15 жетонів влади" although 15 is power points (a model imprecision, not a terminology inconsistency). Only 3 questions; no overview/checklist/quiz real run.
