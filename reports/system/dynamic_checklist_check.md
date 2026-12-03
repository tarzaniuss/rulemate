# Dynamic checklist (iteration 1): independent check

Sources: `runs/2026-10-11_dynamic_checklist/results.jsonl`, sample tables from `reports/system/dynamic_checklist.md`, criteria `experiments/dynamic_checklist.yaml` (not changed). Every quote and page checked against the PDF text layer (PyMuPDF, 1-based pages). One verifier; the line between "yes" and "partial" is subjective.

## 1. Sample of steps (61 steps: Catan 10, Dominion 8 = all, Pandemic 10, Carcassonne 7 = all, Wingspan 10, Scythe 10, UNO 6 = all)

| game | yes | partial | no | comments |
|---|---|---|---|---|
| Catan | 9 | 1 | 0 | partial: "round 1 of the set-up phase" (p.12) is valid only for the variable board; the checklist hard-codes the beginners' map (p.2-3), where 2 settlements + 2 roads are placed on marked spots and there is no set-up phase. Steps 1 and 9-12 contradict each other. |
| Dominion | 6 | 2 | 0 | partial: both Gardens steps (8 / 12 cards, p.14). Gardens is a Kingdom card; it is placed only if chosen (p.5). The checklist tells everyone to put Gardens in the Supply. |
| Pandemic | 10 | 0 | 0 | 3 difficulty steps (4/5/6 epidemic cards) are true (p.3: "4, 5 or 6 for Introductory, Standard, Heroic"), but the quotes "Use 5 Epidemic cards for a Standard game" etc. are NOT in the PDF (the text has "Use 4 Epidemic cards for your first game"). They passed the 80% check only because it counts words in a whole fragment. |
| Carcassonne | 7 | 0 | 0 | all verbatim, p.2 |
| Wingspan | 10 | 0 | 0 | all verbatim, p.2 |
| Scythe | 10 | 0 | 0 | all verbatim, p.6-8 |
| UNO Colors | 6 | 0 | 0 | the PDF is a machine translation; quote of step 2 is garbled ("бере найбільшу кількість угод"), the meaning of the step is right |

All 86 quotes (steps + options): 80 are a contiguous match on the cited page, 6 are not (3 synthetic Pandemic difficulty quotes, 3 compose several lines; content true). No fabricated facts found in the sample.

## 2. Options (6 returned)

| game / option | real? | values | note |
|---|---|---|---|
| Catan players 3/4 | yes (red position, p.3) | ok | |
| Dominion players 2 / 3_4 | yes | partial | p.4: Curse cards 10 / 20 / 30 for 2 / 3 / 4 players, so 3 and 4 differ; "3_4" loses that. The model took the weaker dependency (Gardens) |
| Pandemic difficulty | yes (p.3) | ok | |
| Pandemic players 2/3/4 | yes (table p.2: 4/3/2 cards) | ok | |
| Wingspan goal board side | yes (p.2, green = default, not marked) | ok | |
| Scythe players "1" / "5" | NO | wrong | quote is the cover "1-5 PLAYERS"; 1 and 5 are the ends of the range, not two cases. The only dependency (Factory cards = players + 1, p.6) is already a formula in a step. No step is bound to the option, and the render check shows A = B. |

## 3. Omitted dependencies (examples)

- Catan: beginners' map vs variable board (p.2-3, 12-13) is the main setup choice and is missing; the 5-6 player extension is out of scope.
- Dominion: Victory piles 12 / 8 (Estate, Duchy, Province) and Curses 10 / 20 / 30 by player count (p.4); choosing 10 Kingdom cards (p.5, recommended first-game set).
- Wingspan: 1 player = Automa setup (`wingspan-automa`, p.2: green side, Automa cubes and cards; "you always go first") while the checklist says "randomly choose the first player".
- Pandemic, Scythe, Carcassonne, UNO: nothing important missed (Carcassonne river tiles are in supplementary rules).

## 4. Criteria

| criterion | threshold | result | verdict |
|---|---|---|---|
| a. steps | >= 85% | 58 / 61 = 95% (strict: partial counts as no). If the 3 synthetic Pandemic quotes are also counted as no: 55 / 61 = 90% | met |
| b. options real | >= 80% | 5 / 6 = 83% (Scythe not real). Borderline: n = 6, one more bad option gives 67%; if "values correct" is required (Dominion partial) it is 4 / 6 = 67% | met, fragile |
| c. simple games | none superfluous | Carcassonne and UNO: options empty | met |
| d. applies_when | all depend | 11 / 11 conditional steps (Catan 1, Dominion 2, Pandemic 6, Wingspan 2) depend on the value of their option | met formally; the 2 Dominion steps lack the real condition "Gardens in the kingdom" |
| e. tokens | <= 150 000 | 36 178 | met |

## 5. Recommendation

By the pre-registered letter all five criteria are met, so the idea is not dropped. But the product would show 2 wrong Dominion steps, a pointless Scythe switch and a contradictory Catan flow; and b rests on 6 options. Recommended: one more iteration (the last allowed), without weakening criteria; fix: (1) drop an option if no step is bound to it or if its values are range ends ("1-5"); (2) require a contiguous quote on the page (not 80% words of a fragment), at least for option and conditional steps; (3) prompt: prefer dependencies stated in the setup section (Dominion Curses/Victory by players) over card-specific entries; (4) Catan: a single flow (beginners' map vs variable board as an option, with matching steps); (5) solo mode for Wingspan. Then re-check b on a larger set of games (n of options >= 10).
