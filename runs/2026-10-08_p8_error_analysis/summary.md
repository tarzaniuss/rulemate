# P8 error analysis: mineru vs pymupdf_layout (scope A, Recall@5)

Questions with evidence and results for both parsers: 67. Source: P8 results.jsonl (top-10 ids and evidence ranks, no re-search, no GPU); chunks rebuilt from blocks with the same `chunk_blocks`.

## Question classes

| class | n |
|---|---|
| both_hit | 52 |
| mineru_only | 12 |
| pymupdf_layout_only | 1 |
| neither_hit | 2 |

## Causes of miss, discordant questions only (the other parser hit)

| cause | pymupdf_layout missed | mineru missed |
|---|---|---|
| text_lost (текст втрачено) | 0 | 0 |
| split_or_order (цитата розірвана / порядок читання) | 0 | 0 |
| altered_text (інший текст цитати) | 0 | 0 |
| ranking (ранжування) | 12 | 1 |
| other (інше) | 0 | 0 |

## Causes of miss, all misses (including questions missed by both)

| cause | pymupdf_layout missed | mineru missed |
|---|---|---|
| text_lost (текст втрачено) | 0 | 0 |
| split_or_order (цитата розірвана / порядок читання) | 0 | 0 |
| altered_text (інший текст цитати) | 0 | 0 |
| ranking (ранжування) | 14 | 3 |
| other (інше) | 0 | 0 |

Cause order: text_lost (page cov < 0.2) > ranking (a chunk with cov >= 0.8 exists) > split_or_order (page cov >= 0.8, best chunk < 0.4) > altered_text (best chunk 0.4-0.8) > other. Causes (2) and (3) of the task are merged into `split_or_order`: with only block text and no reading-order ground truth we cannot reliably tell a quote cut by a chunk boundary from one scrambled by reading order. For a question with several evidence items the item closest to a hit is used.

## Ranking misses

n=17. Position of the hitting chunk: {'rank 7': 6, 'outside top-10': 7, 'rank 10': 2, 'rank 6': 1, 'rank 8': 1}. Hitting chunk longer than the top-1 chunk in 10 of 17 cases. Mean tokens: hitting chunk 270, top-1 231, top-5 mean 230.

## Examples (quote head <= 120 characters)

- `bgg_wingspan_04` (Wingspan, cross_ref), missed by pymupdf_layout, cause **ranking**: wingspan-european-expansion p.4, page cov 1.0, best chunk cov 1.0, rank 7, hit chunk 260 tok vs top-1 331 tok. Quote: "WHEN ACTIVATED: Steal 1 from another player’s supply and add it to your own supply."
- `bgg_carcassonne_01` (Carcassonne, cross_ref), missed by mineru, cause **ranking**: carcassonne p.3, page cov 1.0, best chunk cov 1.0, rank None, hit chunk 137 tok vs top-1 284 tok. Quote: "Starting with the first player, the current player does the following actions in the order listed below"
- `bgg_catan_06` (Catan, expansion), missed by pymupdf_layout, cause **ranking**: catan-seafarers p.6, page cov 1.0, best chunk cov 1.0, rank None, hit chunk 308 tok vs top-1 275 tok. Quote: "Players who are eligible for resources from a gold field hex may select ANY of the five resources (grain, lumber, ore, b"
- `bgg_dominion_05` (Dominion, expansion), missed by pymupdf_layout, cause **ranking**: dominion-intrigue p.7, page cov 1.0, best chunk cov 1.0, rank 6, hit chunk 275 tok vs top-1 301 tok. Quote: "Use 15 Provinces in the Supply for a 5-player game and 18 Provinces in the Supply for a 6-player game. All other Victory"
- `bgg_pandemic_01` (Pandemic, fact), missed by pymupdf_layout, cause **ranking**: pandemic p.8, page cov 1.0, best chunk cov 1.0, rank 7, hit chunk 323 tok vs top-1 119 tok. Quote: "You may Discover a Cure at any Research Station — the color of its city does not need to match the disease you are curin"
- `ag_carcassonne_02` (Carcassonne, fact), missed by pymupdf_layout, cause **ranking**: carcassonne p.6, page cov 1.0, best chunk cov 1.0, rank 10, hit chunk 328 tok vs top-1 151 tok. Quote: "Each incomplete monastery is worth 1 point plus 1 point per adjacent tile, just like during the game."
- `bgg_catan_02` (Catan, fact), missed by mineru, cause **ranking**: catan p.7, page cov 1.0, best chunk cov 1.0, rank 10, hit chunk 292 tok vs top-1 193 tok. Quote: "You can play the card at any time, even before you roll the dice."
- `ag_dominion_02` (Dominion, fact), missed by mineru, cause **ranking**: dominion p.7, page cov 1.0, best chunk cov 1.0, rank 7, hit chunk 283 tok vs top-1 297 tok. Quote: "He takes the purchased card from its Supply pile and places it face-up on his Discard pile. He my not use the ability of"

