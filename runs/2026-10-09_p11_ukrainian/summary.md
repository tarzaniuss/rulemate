# P11 (Ukrainian part): EN twin vs UA-direct vs UA-translated

**PILOT SAMPLE: n=10 question pairs.** CIs are very wide; no significance claims. Pipeline: structural chunks, bge-m3, hybrid RRF (30+30), bge-reranker-v2-m3 top-30, scope A, A0skip packing at 2500 est. tokens. Translation: `gemini-3.5-flash-lite` via router (experiment mode, no fallback), 1 request per question, max_completion_tokens 400. Recall@5 and MRR are over the reranked list; all-evidence recall over the whole packed context. UA variants are scored against the UA question's evidence, EN against the EN twin's evidence. CI = bootstrap 95% (2000, seed 0).

## Per variant

| variant | Recall@5 [CI] | all-evidence @2500 [CI] | MRR [CI] |
|---|---|---|---|
| EN | 1.000 [1.000, 1.000] | 0.700 [0.400, 1.000] | 0.770 [0.590, 0.950] |
| UA-direct | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.820 [0.640, 1.000] |
| UA-translated | 1.000 [1.000, 1.000] | 0.800 [0.500, 1.000] | 0.825 [0.650, 1.000] |

## Paired differences (first minus second)

| comparison | Recall@5 diff [CI] | all-evidence diff [CI] | MRR diff [CI] |
|---|---|---|---|
| UA-direct - EN | +0.000 [+0.000, +0.000] | +0.100 [+0.000, +0.300] | +0.050 [+0.000, +0.150] |
| UA-translated - EN | +0.000 [+0.000, +0.000] | +0.100 [+0.000, +0.300] | +0.055 [+0.000, +0.160] |
| UA-translated - UA-direct | +0.000 [+0.000, +0.000] | +0.000 [+0.000, +0.000] | +0.005 [+0.000, +0.015] |

## PILOT criterion (gap <= 10 pp Recall@5 for the better UA variant)

Recall@5: EN 1.000, UA-direct 1.000, UA-translated 1.000. Better UA variant: UA-direct; gap EN minus it = 0.0 pp. **Criterion MET.**

## Per question (evidence ranks: reranked list / packed context; '-' = not found)

| pair | variant | evid. | ranks reranked | ranks context | Recall@5 | MRR | all-evid |
|---|---|---|---|---|---|---|---|
| ag_wingspan_02_uk | EN | 1 | 1 | 1 | 1 | 1.000 | 1 |
| ag_wingspan_02_uk | UA-direct | 1 | 1 | 1 | 1 | 1.000 | 1 |
| ag_wingspan_02_uk | UA-translated | 1 | 1 | 1 | 1 | 1.000 | 1 |
| ag_wingspan_04_uk | EN | 2 | 5, 1 | 5, 1 | 1 | 1.000 | 1 |
| ag_wingspan_04_uk | UA-direct | 2 | 5, 1 | 5, 1 | 1 | 1.000 | 1 |
| ag_wingspan_04_uk | UA-translated | 2 | 5, 1 | 5, 1 | 1 | 1.000 | 1 |
| ag_carcassonne_04_uk | EN | 2 | 2, 4 | 2, 4 | 1 | 0.500 | 1 |
| ag_carcassonne_04_uk | UA-direct | 2 | 4, 2 | 4, 2 | 1 | 0.500 | 1 |
| ag_carcassonne_04_uk | UA-translated | 2 | 4, 2 | 4, 2 | 1 | 0.500 | 1 |
| ag_carcassonne_07_uk | EN | 3 | 6, 1, 1 | 6, 1, 1 | 1 | 1.000 | 1 |
| ag_carcassonne_07_uk | UA-direct | 3 | 11, 1, 1 | 11, 1, 1 | 1 | 1.000 | 1 |
| ag_carcassonne_07_uk | UA-translated | 3 | 9, 1, 1 | 9, 1, 1 | 1 | 1.000 | 1 |
| ag_catan_01_uk | EN | 1 | 2 | 2 | 1 | 0.500 | 1 |
| ag_catan_01_uk | UA-direct | 1 | 2 | 2 | 1 | 0.500 | 1 |
| ag_catan_01_uk | UA-translated | 1 | 2 | 2 | 1 | 0.500 | 1 |
| ag_catan_05_uk | EN | 3 | 5, 1, 16 | 5, 1, - | 1 | 1.000 | 0 |
| ag_catan_05_uk | UA-direct | 3 | 3, 1, 15 | 3, 1, 13 | 1 | 1.000 | 1 |
| ag_catan_05_uk | UA-translated | 3 | 4, 1, 13 | 4, 1, 12 | 1 | 1.000 | 1 |
| ag_dominion_03_uk | EN | 2 | 19, 1 | -, 1 | 1 | 1.000 | 0 |
| ag_dominion_03_uk | UA-direct | 2 | 16, 1 | -, 1 | 1 | 1.000 | 0 |
| ag_dominion_03_uk | UA-translated | 2 | 12, 1 | -, 1 | 1 | 1.000 | 0 |
| ag_dominion_07_uk | EN | 3 | 19, 6, 5 | -, 6, 5 | 1 | 0.200 | 0 |
| ag_dominion_07_uk | UA-direct | 3 | -, 19, 5 | -, -, 5 | 1 | 0.200 | 0 |
| ag_dominion_07_uk | UA-translated | 3 | -, 11, 4 | -, -, 4 | 1 | 0.250 | 0 |
| ag_pandemic_05_uk | EN | 2 | 2, 1 | 2, 1 | 1 | 1.000 | 1 |
| ag_pandemic_05_uk | UA-direct | 2 | 4, 1 | 4, 1 | 1 | 1.000 | 1 |
| ag_pandemic_05_uk | UA-translated | 2 | 2, 1 | 2, 1 | 1 | 1.000 | 1 |
| ag_pandemic_04_uk | EN | 2 | 3, 2 | 3, 2 | 1 | 0.500 | 1 |
| ag_pandemic_04_uk | UA-direct | 2 | 3, 1 | 3, 1 | 1 | 1.000 | 1 |
| ag_pandemic_04_uk | UA-translated | 2 | 4, 1 | 4, 1 | 1 | 1.000 | 1 |

## Translations

| pair | UA | translation |
|---|---|---|
| ag_wingspan_02_uk | Ми обидва закінчили гру з однаковою кількістю очок. Хто перемагає? | We both ended the game with the same number of points. Who wins? |
| ag_wingspan_04_uk | У мене є птах із зірчастим гніздом. Чи враховується він у цілі кінця раунду про птахів певного типу гнізда, чи лише для свого типу? | I have a bird with a star nest. Does it count for an end-of-round goal for birds with a specific nest type, or only for its own type? |
| ag_carcassonne_04_uk | Ніхто не добудував місто, але наприкінці гри в ньому стоїть мій лицар, і в місті 4 плитки та 2 герби. Скільки очок я отримаю? | Nobody completed the city, but at the end of the game my knight is in it, and the city has 4 tiles and 2 shields. How many points do I get? |
| ag_carcassonne_07_uk | Зазвичай міпл ставлять на щойно викладену плитку. А з плиткою «Чарівний портал» можна поставити міпла на стару плитку деінде на столі? | Usually, a meeple is placed on the just-placed tile. But with the "Magic Portal" tile, can you place a meeple on an old tile elsewhere on the board? |
| ag_catan_01_uk | Хтось викинув 7, а в мене 13 карт. Скільки треба повернути? | Someone rolled a 7, and I have 13 cards. How many do I need to return? |
| ag_catan_05_uk | Усі 5 моїх поселень уже стоять на полі, а мені треба ще одне. Це взагалі можливо? | All 5 of my settlements are already on the board, and I need another one. Is that even possible? |
| ag_dominion_03_uk | Я зіграв Mine, щоб перетворити Copper на Silver. Чи можу я витратити цей Silver цього ж ходу, чи він іде у скид, як усе інше? | I played Mine to turn a Copper into a Silver. Can I spend this Silver on the same turn, or does it go to the discard pile like everything else? |
| ag_dominion_07_uk | Я зіграв Merchant Ship цього ходу. Чи скидаю я її в кінці ходу разом з іншими зіграними картами, як зазвичай? | I played Merchant Ship this turn. Do I discard it at the end of the turn along with other played cards, as usual? |
| ag_pandemic_05_uk | Витягли карту Епідемії, нижня карта колоди інфекції — Каїр, де вже є 1 чорний кубик. Скільки кубиків кладемо і що далі? | An Epidemic card was drawn, and the bottom card of the infection deck is Cairo, which already has 1 black cube on it. How many cubes do we place and what happens next? |
| ag_pandemic_04_uk | Червону хворобу вже вилікувано, і в місті, де я стою, 3 червоні кубики. Скільки дій потрібно, щоб їх прибрати? | The red disease has already been cured, and there are 3 red cubes in the city where I am standing. How many actions does it take to remove them? |

## Answer correctness from existing P10 runs (no new generation)

Judge verdicts as recorded in P10 (generator runs: `runs/2026-10-09_p10_gemini/results.jsonl`, `runs/2026-10-09_p10_gptoss120b/results.jsonl`). 'no P10 answer' = that question is not in the P10 run.

| pair | gemini-3.5-flash-lite UA | gemini-3.5-flash-lite EN | gpt-oss-120b UA | gpt-oss-120b EN |
|---|---|---|---|---|
| ag_wingspan_02_uk | correct | correct | correct | correct |
| ag_wingspan_04_uk | correct | correct | correct | correct |
| ag_carcassonne_04_uk | correct | correct | correct | correct |
| ag_carcassonne_07_uk | correct | correct | correct | correct |
| ag_catan_01_uk | correct | correct | correct | correct |
| ag_catan_05_uk | correct | correct | correct | correct |
| ag_dominion_03_uk | correct | correct | correct | correct |
| ag_dominion_07_uk | correct | correct | correct | correct |
| ag_pandemic_05_uk | partial | partial | incorrect | correct |
| ag_pandemic_04_uk | correct | correct | correct | correct |

- gemini-3.5-flash-lite: pairs where both UA and EN have a P10 answer: 10; UA correct 9, EN correct 9; mean score (correct=1, partial=0.5) UA 0.95, EN 0.95.
- gpt-oss-120b: pairs where both UA and EN have a P10 answer: 10; UA correct 9, EN correct 10; mean score (correct=1, partial=0.5) UA 0.9, EN 1.0.

Runtime 6 s, device cuda. Table: reports/tables/p11_ukrainian.csv.
