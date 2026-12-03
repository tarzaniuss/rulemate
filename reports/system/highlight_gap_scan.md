# Highlight gap scan

Script: `scripts/highlight_gap_scan.py` (no LLM, no DB). Source: verified citations of `runs/*/results.jsonl`, deduped by (document, page, quote). Share = quote words (normalized) whose PDF-word centre lies inside a returned rect. Flow replicates the API (cited page, then page+1/page-1 if kind none); the DB chunk-region level is NOT replicated.

Unique citations: 392; scanned: 371; skipped: {'missing_pdf': 21}

## Counts per class

| class | n | share |
|---|---|---|
| FULL | 344 | 93% |
| PARTIAL | 27 | 7% |
| TINY | 0 | 0% |

FULL >= 0.98, PARTIAL 0.6-0.98, TINY < 0.6.

## API kind x class

| kind | FULL | PARTIAL | TINY |
|---|---|---|---|
| exact | 344 | 20 | 0 |
| approx | 0 | 7 | 0 |
| none | 0 | 0 | 0 |

Kind `exact` but share < 0.98: 20 of 364; mean share of kind exact: 0.997
Pages corrected by API: 11
(a) cross-page quotes (words missing on shown page, found on adjacent page): 1
(b) citations with gaps (quote words on shown page not highlighted): 20
Citations with words absent from the shown page text altogether: 25

## Worst 15

| game | page (shown) | quote start | class | share | kind/cov | missing (first 3) | probable cause |
|---|---|---|---|---|---|---|---|
| carcassonne | 3(3) | After each scoring, return to your supply the meep | PARTIAL | 0.62 | approx/0.727 | each, that, scored | cross-page quote (continues on adjacent page) |
| ark-nova | 8(8) | If you have upgraded the Cards action, you can sna | PARTIAL | 0.86 | exact/0.974 | s, t, di | icon glyph / 1-letter |
| ark-nova | 8(8) | SNAPPING If you have upgraded the Cards action, yo | PARTIAL | 0.86 | exact/0.974 | s, t, di | icon glyph / 1-letter |
| pandemic-on-the-brink | 2(2) | • Mutation challenge: adds a 5 th (purple) disease | PARTIAL | 0.87 | approx/0.867 | 5, th | number |
| pandemic-on-the-brink | 2(2) | This expansion adds a 5 th player, 6 roles, 8 even | PARTIAL | 0.88 | approx/0.875 | 5, th | number |
| pandemic | 6(6) | To infect a city, place 1 disease cube matching it | PARTIAL | 0.91 | exact/0.98 | 4, be, as | number |
| dominion | 2(2) | Estate name value (6 victory points) card type (vi | PARTIAL | 0.92 | exact/1.0 | estate | quote words not in page text (paraphrase / OCR / ligature) |
| pandemic-on-the-brink | 2(2) | This expansion adds a 5 th player, 6 roles, 8 even | PARTIAL | 0.93 | approx/0.926 | 5, th | number |
| pandemic | 6(6) | If the city already has 3 cubes of this color, do  | PARTIAL | 0.93 | approx/0.966 | 4, th | number |
| pandemic-on-the-brink | 2(2) | 5-Player Game Pandemic can be played with 5 player | PARTIAL | 0.94 | approx/0.938 | 5, th | number |
| ark-nova | 4(4) | D Take 25 money from the supply and put it on the  | PARTIAL | 0.94 | exact/1.0 | otepad | quote words not in page text (paraphrase / OCR / ligature) |
| catan | 12(12) | Select a color and takes the pieces: • 5 settlemen | PARTIAL | 0.94 | exact/1.0 | select | quote words not in page text (paraphrase / OCR / ligature) |
| pandemic | 7(7) | When a disease outbreak occurs, move the outbreaks | PARTIAL | 0.95 | exact/0.994 | 4, th, rea | number |
| catan | 12(12) | Note: The starting player (the last to place his s | PARTIAL | 0.95 | exact/1.0 | generation | quote words not in page text (paraphrase / OCR / ligature) |
| dominion | 15(15) | You cannot use coins from Treasures or previous Ac | PARTIAL | 0.95 | exact/1.0 | may | quote words not in page text (paraphrase / OCR / ligature) |

## Causes ranked by frequency (per non-FULL citation, main cause)

| cause | citations |
|---|---|
| number | 13 |
| quote words not in page text (paraphrase / OCR / ligature) | 10 |
| icon glyph / 1-letter | 2 |
| heading / large or bold text | 1 |
| cross-page quote (continues on adjacent page) | 1 |

## Word-level causes (missing words present on the shown page, all citations)

| cause | words | citations affected |
|---|---|---|
| number | 19 | 14 |
| heading / large or bold text | 6 | 3 |
| outside rect y-range (continues beyond/before) | 5 | 3 |
| icon glyph / 1-letter | 2 | 2 |

Words absent from the page text altogether (not classified further): 54
